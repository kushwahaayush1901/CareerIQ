"""Master API Router for CareerIQ v1."""

from fastapi import APIRouter
from backend.app.api.v1 import health, rag

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(rag.router)
