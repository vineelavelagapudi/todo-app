from types import SimpleNamespace as NS

from app import agent
from google.genai import types


class FakeModels:
    """First call: model asks for create_task (float-free args). Second call: final text."""
    def __init__(self):
        self.calls = 0

    def generate_content(self, model, contents, config):
        self.calls += 1
        assert model == "gemini-3.5-flash-lite"
        assert config.thinking_config.thinking_level == types.ThinkingLevel.MEDIUM
        if self.calls == 1:
            content = types.Content(role="model", parts=[types.Part.from_function_call(
                name="create_task", args={"title": "buy milk"})])
            return NS(function_calls=[NS(name="create_task", args={"title": "buy milk"})],
                      candidates=[NS(content=content)], text=None)
        last = contents[-1]
        assert last.role == "user" and last.parts[0].function_response.name == "create_task"
        return NS(function_calls=None, candidates=[], text="Added buy milk.")


def test_gemini_tool_loop(monkeypatch):
    fake = FakeModels()
    monkeypatch.setattr(agent.genai, "Client", lambda *a, **k: NS(models=fake))
    seen = []
    monkeypatch.setattr(agent, "run_tool", lambda n, a, h: seen.append((n, a)) or '{"id":1}')
    out = agent.chat_gemini("add buy milk", {"Authorization": "Bearer x"})
    assert out == {"reply": "Added buy milk."}
    assert seen == [("create_task", {"title": "buy milk"})]


def test_run_tool_coerces_float_ids(monkeypatch):
    sent = {}

    class C:
        def __init__(self, **k): pass
        def __enter__(self): return self
        def __exit__(self, *a): pass
        def delete(self, url): sent["url"] = url; return NS(text="", status_code=204)

    monkeypatch.setattr(agent.httpx, "Client", C)
    agent.run_tool("delete_task", {"task_id": 5.0}, {})
    assert sent["url"] == "/tasks/5"
