"""MCP server exposing the To-Do REST API as tools (stdio transport).

Get a token: log in to the app, click "Get API token" (or POST /api/auth/token),
then set TODO_API_TOKEN. Tokens last 24h.
"""
import os

import httpx
from mcp.server.fastmcp import FastMCP

API = os.getenv("TODO_API_URL", "http://localhost:8000/api")
TOKEN = os.environ["TODO_API_TOKEN"]
mcp = FastMCP("todo")


def _c() -> httpx.Client:
    return httpx.Client(base_url=API, headers={"Authorization": f"Bearer {TOKEN}"}, timeout=10)


@mcp.tool()
def list_tasks(status: str | None = None) -> list[dict]:
    """List tasks, optionally filtered by status (todo|doing|done)."""
    with _c() as c:
        r = c.get("/tasks", params={"status": status} if status else None)
        r.raise_for_status()
        return r.json()


@mcp.tool()
def create_task(title: str, description: str | None = None, due_date: str | None = None) -> dict:
    """Create a new task. due_date is YYYY-MM-DD."""
    with _c() as c:
        r = c.post("/tasks", json={"title": title, "description": description, "due_date": due_date})
        r.raise_for_status()
        return r.json()


@mcp.tool()
def update_task(task_id: int, status: str | None = None, title: str | None = None) -> dict:
    """Update a task's status (todo|doing|done) and/or title."""
    body = {k: v for k, v in {"status": status, "title": title}.items() if v is not None}
    with _c() as c:
        r = c.put(f"/tasks/{task_id}", json=body)
        r.raise_for_status()
        return r.json()


@mcp.tool()
def delete_task(task_id: int) -> str:
    """Delete a task by id."""
    with _c() as c:
        r = c.delete(f"/tasks/{task_id}")
        return "deleted" if r.status_code == 204 else f"failed: HTTP {r.status_code}"


if __name__ == "__main__":
    mcp.run()
