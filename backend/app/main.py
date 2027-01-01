from threading import BoundedSemaphore, Lock

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from app.api.analysis import router as analysis_router
from app.api.evaluation import router as evaluation_router
from app.api.scoring import router as scoring_router
from app.api.videos import router as videos_router
from app.core.config import BACKEND_DIR, Settings
from app.core.deployment import Demo, production_settings

STATIC = BACKEND_DIR / "static"


def create_app(settings: Settings) -> FastAPI:
    demo = None
    if settings.app_env == "production":
        settings = production_settings(settings)
        demo = Demo(settings)
    app = FastAPI(
        lifespan=demo.lifespan if demo else None,
        title=settings.app_name,
        description="REST API for CourtLab, a computer vision-based tennis forehand analysis platform.",
        version="0.1.0",
        debug=settings.debug,
    )
    if demo:
        app.add_middleware(demo.middleware)
        if (STATIC / "index.html").is_file():
            app.mount("/assets", StaticFiles(directory=STATIC / "assets"), name="assets")

            @app.get("/favicon.png", include_in_schema=False)
            def favicon():
                return FileResponse(STATIC / "favicon.png")

    app.state.settings = settings
    app.state.pose_slots = BoundedSemaphore(settings.max_concurrent_pose_analyses)
    app.state.analysis_lock = Lock()
    app.state.analysis_jobs = set()
    app.include_router(analysis_router, prefix="/api/v1")
    app.state.scoring_lock = Lock()
    app.state.scoring_jobs = set()
    app.include_router(scoring_router, prefix="/api/v1")
    app.state.evaluation_lock = Lock()
    app.state.evaluation_jobs = set()
    app.include_router(evaluation_router, prefix="/api/v1")
    app.state.phase_lock = Lock()
    app.state.phase_jobs = set()
    app.state.overlay_lock = Lock()
    app.state.overlay_jobs = set()
    app.include_router(videos_router, prefix="/api/v1")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
        expose_headers=["X-Overlay-Source", "Content-Range", "Accept-Ranges"],
    )

    @app.get("/", summary="Get API information")
    def root():
        """Return a welcome message, the API version and the Swagger documentation path."""
        if demo and (STATIC / "index.html").is_file():
            return FileResponse(STATIC / "index.html")
        return {
            "message": f"Welcome to {app.title}",
            "version": app.version,
            "docs": app.docs_url,
        }

    @app.get("/health", summary="Check API availability")
    def health():
        """Confirm that the API can respond to requests without checking external services."""
        return {"status": "healthy", "service": app.title, "version": app.version}

    return app


app = create_app(Settings())
