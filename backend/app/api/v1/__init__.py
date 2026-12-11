from fastapi import APIRouter

from app.api.v1 import animations, health, news, projects, publishing, share, trends

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
# news antes de trends: "/trends/news" não pode ser capturado por rotas genéricas de trends.
api_router.include_router(animations.router)
api_router.include_router(news.router)
api_router.include_router(trends.router)
api_router.include_router(projects.router)
api_router.include_router(publishing.router)
api_router.include_router(share.router)
