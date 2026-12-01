// Contratos do Radar de Tendências (espelham backend/app/schemas/trends.py).
// Métricas ausentes chegam como null e nunca devem ser exibidas como zero.

export interface Option {
  value: string
  label: string
}

export type SourceStatus = 'active' | 'needs_credentials' | 'quota_exceeded' | 'restricted' | 'disabled' | 'error'

export interface SourceView {
  platform: string
  provider_name: string
  status: SourceStatus
  automatic: boolean
  message: string
  last_sync_at: string | null
  last_error_code: string | null
  external_url: string | null
  quota: {
    units_used_today: number
    daily_limit: number
    resets_at: string
    is_local_estimate: boolean
  } | null
}

export interface SourcesResponse {
  sources: SourceView[]
  youtube_capabilities: {
    supports_period_on_chart: boolean
    supports_period_on_search: boolean
    supports_language_on_search: boolean
    metrics: string[]
    notes: string[]
  }
  platforms: Option[]
  regions: Option[]
  niches: Option[]
  periods: Option[]
  languages: Option[]
  sorts: Option[]
  default_region: string
}

export type QueryStatus = 'never' | 'running' | 'ok' | 'error' | 'interrupted' | 'source_unavailable'

export interface QueryView {
  id: string | null
  status: QueryStatus
  mode: 'chart' | 'search'
  fetched_at: string | null
  is_stale: boolean
  cache_ttl_minutes: number
  next_refresh_allowed_at: string | null
  error_code: string | null
  error_message: string | null
  estimated_quota_cost: number
  last_quota_cost: number | null
  filters_applied: Record<string, unknown>
  notes: string[]
}

export interface VideoCardData {
  id: string
  platform: string
  platform_video_id: string
  canonical_url: string
  title: string
  creator_name: string | null
  thumbnail_url: string | null
  published_at: string | null
  duration_seconds: number | null
  discovery_origin: string | null
  source_rank: number | null
  metrics: { views: number | null; likes: number | null; comments: number | null; shares: number | null }
  live_now: boolean
  views_per_hour: number | null
  relative_growth: number | null
  engagement_rate: number | null
  trend_score: number | null
  score_explanation: string | null
  signals_used: string[]
  badge: string
  score_notes: string[]
  snapshot_count: number
  first_seen_at: string
  last_metrics_at: string | null
}

export interface VideosResponse {
  query: QueryView
  items: VideoCardData[]
  total: number
  page: number
  page_size: number
}

export interface TrendFilters {
  platform: string
  region: string
  niche: string
  q: string
  period: string
  language: string
  sort: string
  page: number
}

// Vídeo encaminhado do Radar ao Motor de Cortes.
export interface ClipSourceHandoff {
  sourceUrl: string
  title: string
  platform: string
  creatorName: string | null
  thumbnailUrl: string | null
  trendVideoId: string
}
