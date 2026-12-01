// Contratos do Motor de Cortes (espelham backend/app/schemas/projects.py).

export type ProjectStatus =
  | 'awaiting_confirmation'
  | 'awaiting_upload'
  | 'ingesting'
  | 'ready'
  | 'failed'
  | 'cancelled'

export interface JobView {
  id: string
  project_id: string
  job_type: string
  status: string
  current_stage: string | null
  stage_label: string | null
  progress: number | null
  cancel_requested: boolean
  error_code: string | null
  error_message: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
}

export interface MediaView {
  size_bytes: number
  duration_seconds: number | null
  mime_type: string
  checksum_sha256: string | null
  width?: number | null
  height?: number | null
  fps?: number | null
  video_codec?: string | null
  audio_codec?: string | null
  has_audio?: boolean | null
  container?: string | null
  rotation?: number | null
  bit_rate?: number | null
}

export interface ProjectView {
  id: string
  title: string
  status: ProjectStatus
  origin: string
  source_type: 'upload' | 'url'
  source_url: string | null
  source_adapter: string | null
  source_filename: string | null
  rights_confirmed: boolean
  rights_confirmed_at: string | null
  trending_video_id: string | null
  created_at: string
  updated_at: string
  settings: Record<string, unknown>
  media: MediaView | null
  has_thumbnail: boolean
  has_source_video: boolean
  latest_job: JobView | null
}

export interface ProjectList {
  items: ProjectView[]
  total: number
  page: number
  page_size: number
}

export interface SourceCapabilities {
  upload: boolean
  direct_url: boolean
  platform_links: boolean
  platform_links_domains: string[]
  max_upload_size_mb: number
  max_duration_minutes: number
  allowed_formats: string[]
}

export interface SourceValidation {
  supported: boolean
  adapter: string | null
  title?: string | null
  duration_seconds?: number | null
  size_bytes?: number | null
  notes?: string[]
  error_code: string | null
  message: string | null
}
