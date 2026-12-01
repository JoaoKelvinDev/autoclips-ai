"""Modelos ORM. Importar aqui todo modelo novo para o Alembic enxergá-lo no metadata."""

from app.models.trends import TrendingVideo, TrendMetricSnapshot, TrendQuery, TrendSource

__all__ = ["TrendSource", "TrendQuery", "TrendingVideo", "TrendMetricSnapshot"]
