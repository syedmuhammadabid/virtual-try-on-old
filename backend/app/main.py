"""FastAPI application factory."""

from fastapi import FastAPI

from app.api.routes import install_error_handlers, router
from app.core.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the API. Pass settings in tests so jobs stay out of the repo storage directory."""
    app = FastAPI(title="Virtual Try-On", version="0.1.0")
    app.state.settings = settings or get_settings()
    app.include_router(router)
    install_error_handlers(app)
    return app


app = create_app()
