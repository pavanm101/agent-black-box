from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.staticfiles import StaticFiles

from agent import AgentService, ModelProposer, RuleProposer
from config import Settings, load_settings
from events import EventStore
from flags import FlagsmithFlagBackend, LocalFlagBackend
from schemas import ChatRequest, ChatResponse, StateResponse

ROOT = Path(__file__).resolve().parent.parent
EFFECT_FRONTEND_DIR = ROOT / "frontend-effect" / "dist"
LEGACY_FRONTEND_DIR = ROOT / "frontend"
FRONTEND_DIR = EFFECT_FRONTEND_DIR if EFFECT_FRONTEND_DIR.exists() else LEGACY_FRONTEND_DIR


def create_app(
    settings: Settings | None = None,
    store: EventStore | None = None,
    flags: LocalFlagBackend | None = None,
    proposer=None,
) -> FastAPI:
    settings = settings or load_settings()
    store = store or EventStore(settings.database_path)
    if flags is None:
        if settings.use_flagsmith:
            flags = FlagsmithFlagBackend(
                api_url=settings.flagsmith_api_url,
                server_key=settings.flagsmith_server_key,
                admin_token=settings.flagsmith_admin_token,
                environment_key=settings.flagsmith_environment_key,
                write_feature_id=settings.flagsmith_write_feature_id,
                beta_segment_id=settings.flagsmith_beta_segment_id,
            )
        else:
            flags = LocalFlagBackend()
    if proposer is None:
        proposer = ModelProposer(settings) if settings.use_model_proposer else RuleProposer()

    service = AgentService(store=store, flags=flags, proposer=proposer)
    app = FastAPI(title="Agent Black Box", version="1.0.0")
    app.state.service = service
    app.state.settings = settings
    app.state.flag_backend = flags

    @app.get("/api/health")
    def health() -> dict:
        return {"status": "ok"}

    @app.post("/api/chat", response_model=ChatResponse)
    def chat(body: ChatRequest) -> ChatResponse:
        try:
            result = service.chat(body.session_id, body.user_id, body.message)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return ChatResponse(**result)

    @app.get("/api/state", response_model=StateResponse)
    def state(
        session_id: str = Query(min_length=1, max_length=80),
        user_id: str = Query(pattern="^(beta-user|free-user)$"),
    ) -> StateResponse:
        return StateResponse(**service.state(session_id, user_id))

    @app.post("/api/reset")
    def reset() -> dict:
        service.reset()
        return {"status": "reset"}

    @app.get("/api/config")
    def config(request: Request) -> dict:
        settings: Settings = request.app.state.settings
        backend = request.app.state.flag_backend
        return {
            "demo_mode": settings.demo_mode,
            "model_proposer": settings.use_model_proposer,
            "flag_backend": "flagsmith-self-hosted"
            if isinstance(backend, FlagsmithFlagBackend)
            else "local-demo",
        }

    if FRONTEND_DIR.exists():
        app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")

    return app


app = create_app()
