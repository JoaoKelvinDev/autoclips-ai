// Contratos do Radar de Notícias (espelham backend/app/schemas/news.py).

export interface KeyClaim {
  claim: string
  source_reference_ids: string[]
  confidence_label: 'corroborated' | 'single_source' | 'conflicting' | 'unverified'
}

export interface NewsSummary {
  summary: string
  key_claims: KeyClaim[]
  known_unknowns: string[]
  method: string
  generated_at: string | null
  last_verified_at: string | null
}

export type NewsSourceStatus = 'active' | 'needs_credentials' | 'restricted' | 'disabled' | 'error' | 'rate_limited'

export interface NewsSourceView {
  key: string
  provider_name: string
  source_kind: string
  publisher_name: string | null
  status: NewsSourceStatus
  last_sync_at: string | null
  last_error_code: string | null
  last_error_message: string | null
  blocked_until: string | null
  terms_checked_at: string | null
}

export interface RunView {
  id: string | null
  status: 'never' | 'running' | 'ok' | 'partial' | 'error' | 'interrupted'
  started_at: string | null
  finished_at: string | null
  articles_seen: number
  articles_new: number
  errors: Record<string, { code: string; message: string }>
  is_stale: boolean
  cache_ttl_minutes: number
}

export interface ArticleView {
  id: string
  title: string
  publisher_name: string
  publisher_domain: string | null
  canonical_url: string
  published_at: string | null
  discovered_at: string
  excerpt: string | null
  author_name: string | null
  collected_via: string
  is_republication: boolean
}

export interface ClusterCard {
  id: string
  canonical_topic: string
  summary: NewsSummary | null
  verification_status: string
  first_seen_at: string
  last_seen_at: string
  article_count: number
  independent_article_count: number
  republication_count: number
  publisher_count: number
  publishers: string[]
  recent_3h: number
  previous_3h: number
  coverage_score: number
  coverage_label: string
  coverage_explanation: string
  signals_used: string[]
  snapshot_count: number
  articles: ArticleView[]
}

export interface NewsListResponse {
  run: RunView
  last_success_at: string | null
  sources: NewsSourceView[]
  items: ClusterCard[]
  total: number
  page: number
  page_size: number
}

export interface ClusterDetail {
  id: string
  canonical_topic: string
  summary: NewsSummary | null
  verification_status: string
  first_seen_at: string
  last_seen_at: string
  publisher_count: number
  independent_article_count: number
  republication_count: number
  articles: ArticleView[]
  snapshots: { captured_at: string; article_count: number | null; distinct_publisher_count: number | null }[]
}

// Assunto encaminhado do Radar ao Studio IA (rascunho; nada é gerado automaticamente).
export interface StudioHandoff {
  clusterId: string
  topic: string
  summary: NewsSummary | null
  sources: { title: string; publisher: string; url: string; publishedAt: string | null }[]
  capturedAt: string
}
