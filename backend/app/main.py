import os
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from . import agent
from .auth import SECRET, router as auth_router
from .db import Base, engine
from .routers import tasks, weather


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)  # fine for learning; switch to Alembic later
    yield


app = FastAPI(
    title="AI To-Do API",
    version="1.0.0",
    description="Tasks CRUD, Google OIDC login, Open-Meteo weather and an LLM tool-calling agent.",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)
app.add_middleware(
    SessionMiddleware,
    secret_key=SECRET,
    https_only=os.getenv("PUBLIC_URL", "").startswith("https"),
    same_site="lax",
)

api = APIRouter(prefix="/api")
for r in (auth_router, tasks.router, weather.router, agent.router):
    api.include_router(r)
app.include_router(api)


@app.get("/healthz", include_in_schema=False)
def health():
    return {"ok": True}


# Built React app, copied into ./static by the Dockerfile. Must be mounted last.
if os.path.isdir("static"):
    app.mount("/", StaticFiles(directory="static", html=True), name="static")
