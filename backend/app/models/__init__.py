"""Modelos ORM. Importar aqui todo modelo novo para o Alembic enxergá-lo no metadata."""

from app.models.clips import Clip
from app.models.news import NewsArticle, NewsCluster, NewsCoverageSnapshot, NewsRefreshRun, NewsSource
from app.models.projects import MediaAsset, ProcessingJob, Project
from app.models.transcripts import Transcript
from app.models.trends import TrendingVideo, TrendMetricSnapshot, TrendQuery, TrendSource

__all__ = [
    "TrendSource",
    "TrendQuery",
    "TrendingVideo",
    "TrendMetricSnapshot",
    "NewsSource",
    "NewsArticle",
    "NewsCluster",
    "NewsCoverageSnapshot",
    "NewsRefreshRun",
    "Project",
    "MediaAsset",
    "ProcessingJob",
    "Transcript",
    "Clip",
]
