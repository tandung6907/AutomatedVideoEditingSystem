"""Modular FastAPI routers package."""

from routers.admin import router as admin_router
from routers.auth import router as auth_router
from routers.jobs import router as jobs_router
from routers.pages import router as pages_router
from routers.profiles import router as profiles_router
from routers.studio import router as studio_router
from routers.workspace import router as workspace_router

__all__ = [
    "admin_router",
    "auth_router",
    "jobs_router",
    "pages_router",
    "profiles_router",
    "studio_router",
    "workspace_router",
]
