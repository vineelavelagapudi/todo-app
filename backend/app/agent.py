import os
import time
from collections import defaultdict

import httpx
from anthropic import Anthropic, AnthropicError
from google import genai
from google.genai import types
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .auth import current_user, make_token
from .models import User

router = APIRouter(prefix="/agent", tags=["agent"])

PROVIDER = os.getenv("AGENT_PROVIDER", "anthropic")  # anthropic | gemini
MODEL = os.getenv("AGENT_MODEL", "claude-sonnet-5-5")  # Anthropic model
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
# Flash-Lite defaults to MINIMAL thinking, which can end multi-step tool use early.
GEMINI_THINKING = os.getenv("GEMINI_THINKING_LEVEL", "MEDIUM").upper()  # LOW | MEDIUM | HIGH
# The agent calls our own REST API (same auth + validation as the UI).
SELF = os.getenv("INTERNAL_API_URL", f"http://127.0.0.1:{os.getenv('PORT', '8000')}/api")

SYSTEM = (
    "You manage the user's to-do list using the provided tools. "
    "Call list_tasks first to find ids before update_task or delete_task. Be brief."
)

TOOLS = [
    {"name": "list_tasks", "description": "List the user's tasks, optionally filtered by status.",
     "input_schema": {"type": "object", "properties": {"status": {"type": "string", "enum": ["todo", "doing", "done"]}}}},
    {"name": "create_task", "description": "Create a task.",
     "input_schema": {"type": "object", "properties": {
         "title": {"type": "string"}, "description": {"type": "string"},
         "due_date": {"type": "string", "description": "YYYY-MM-DD"}}, "required": ["title"]}},
    {"name": "update_task", "description": "Update a task by id (title, description, status, due_date).",
     "input_schema": {"type": "object", "properties": {
         "task_id": {"type": "integer"}, "title": {"type": "string"}, "description": {"type": "string"},
         "status": {"type": "string", "enum": ["todo", "doing", "done"]},
         "due_date": {"type": "string", "description": "YYYY-MM-DD"}}, "required": ["task_id"]}},
    {"name": "delete_task", "description": "Delete a task by id.",
     "input_schema": {"type": "object", "properties": {"task_id": {"type": "integer"}}, "required": ["task_id"]}},
]


def run_tool(name: str, args: dict, headers: dict) -> str:
    args = dict(args)
    if "task_id" in args:
        args["task_id"] = int(args["task_id"])  # Gemini returns numbers as floats (5.0)
    with httpx.Client(base_url=SELF, headers=headers, timeout=10) as c:
        if name == "list_tasks":
            r = c.get("/tasks", params=args)
        elif name == "create_task":
            r = c.post("/tasks", json=args)
        elif name == "update_task":
            tid = args.pop("task_id")
            r = c.put(f"/tasks/{tid}", json=args)
        elif name == "delete_task":
            r = c.delete(f"/tasks/{args['task_id']}")
        else:
            return f"Unknown tool {name}"
    return r.text or f"HTTP {r.status_code}"  # errors go back to the model so it can recover


def chat_gemini(message: str, headers: dict) -> dict:
    client = genai.Client()  # reads GEMINI_API_KEY (or GOOGLE_API_KEY)
    cfg = types.GenerateContentConfig(
        system_instruction=SYSTEM,
        tools=[types.Tool(function_declarations=[
            types.FunctionDeclaration(
                name=t["name"], description=t["description"],
                parameters_json_schema=t["input_schema"],  # same JSON schemas as the Anthropic tools
            ) for t in TOOLS
        ])],
        # we run the loop ourselves so the REST calls and auth stay explicit
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel(GEMINI_THINKING)),
    )
    contents = [types.Content(role="user", parts=[types.Part(text=message)])]
    for _ in range(6):  # hard cap on loop iterations
        resp = client.models.generate_content(model=GEMINI_MODEL, contents=contents, config=cfg)
        calls = resp.function_calls or []
        if not calls:
            return {"reply": resp.text or ""}
        contents.append(resp.candidates[0].content)  # keep the model turn exactly as returned
        parts = [
            types.Part.from_function_response(
                name=c.name, response={"result": run_tool(c.name, dict(c.args or {}), headers)})
            for c in calls
        ]
        contents.append(types.Content(role="user", parts=parts))
    return {"reply": "Stopped after too many steps."}


# Naive in-memory rate limit (per process). The agent calls a paid API, so guard it.
_hits: dict[int, list[float]] = defaultdict(list)


def _rate_limit(uid: int, limit: int = 10, window: int = 60):
    now = time.time()
    _hits[uid] = [t for t in _hits[uid] if now - t < window]
    if len(_hits[uid]) >= limit:
        raise HTTPException(429, "Too many agent requests, slow down")
    _hits[uid].append(now)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


@router.post("/chat")
def chat(body: ChatIn, user: User = Depends(current_user)):
    key = "GEMINI_API_KEY" if PROVIDER == "gemini" else "ANTHROPIC_API_KEY"
    if not (os.getenv(key) or (PROVIDER == "gemini" and os.getenv("GOOGLE_API_KEY"))):
        raise HTTPException(503, f"{key} is not set")
    _rate_limit(user.id)
    headers = {"Authorization": f"Bearer {make_token(user.id, 120)}"}
    if PROVIDER == "gemini":
        try:
            return chat_gemini(body.message, headers)
        except Exception as e:  # google.genai.errors.APIError etc.
            raise HTTPException(502, f"LLM error: {e}")
    client = Anthropic()
    messages = [{"role": "user", "content": body.message}]
    try:
        for _ in range(6):  # hard cap on loop iterations
            resp = client.messages.create(model=MODEL, max_tokens=1000, tools=TOOLS, messages=messages, system=SYSTEM)
            messages.append({"role": "assistant", "content": resp.content})
            if resp.stop_reason != "tool_use":
                return {"reply": "".join(b.text for b in resp.content if b.type == "text")}
            results = [
                {"type": "tool_result", "tool_use_id": b.id, "content": run_tool(b.name, b.input, headers)}
                for b in resp.content if b.type == "tool_use"
            ]
            messages.append({"role": "user", "content": results})
    except AnthropicError as e:
        raise HTTPException(502, f"LLM error: {e}")
    return {"reply": "Stopped after too many steps."}
