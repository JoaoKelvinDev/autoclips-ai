// Contratos do Motor de Cortes (espelham backend/app/schemas/projects.py).

export type ProjectStatus =
  | 'awaiting_confirmation'
  | 'awaiting_upload'
  | 'ingesting'
  | 'ready'
  | 'transcribing'
  | 'transcribed'
  | 'analyzing'
  | 'clips_ready'
  | 'rendering'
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
  transcript: TranscriptSummary | null
  latest_job: JobView | null
  clip_count: number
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

export interface TranscriptSummary {
  id: string
  language: string
  word_count: number
  segment_count: number
  model_name: string
  created_at: string
}

export interface TranscriptWord {
  start: number
  end: number
  word: string
  probability: number | null
}

export interface TranscriptSegment {
  id: number
  start: number
  end: number
  text: string
  avg_logprob: number | null
  no_speech_prob: number | null
  words: TranscriptWord[]
}

export interface TranscriptView {
  id: string
  project_id: string
  language: string
  language_probability: number | null
  full_text: string
  word_count: number
  audio_duration_seconds: number | null
  provider: string
  model_name: string
  params: Record<string, unknown>
  segments: TranscriptSegment[]
  created_at: string
}

export interface ClipView {
  id: string
  project_id: string
  rank: number
  start_seconds: number
  end_seconds: number
  duration_seconds: number
  score: number
  signals: Record<string, number>
  weights: Record<string, number>
  positives: string[]
  warnings: string[]
  selection_reason: string
  suggested_title: string
  transcript_text: string
  words: TranscriptWord[]
  intent: string
  provider: string
  render_status: string
  render_error: string | null
  rendered_at: string | null
  render_settings: RenderSettings | null
  has_video: boolean
  platforms: { platform: string; label: string; ok: boolean; notes: string[] }[]
  origin: string
  captions_edited: boolean
  review: Record<string, unknown> | null
  cover: ClipCover | null
  created_at: string
}

export interface ClipCover {
  text: string
  style: string
  style_label: string
  custom_text: boolean
  custom_style: boolean
  frame_time: number | null
  in_video: boolean
  url: string | null
}

export interface CoverSettings {
  enabled: boolean
  style: string
  detected: { style: string; source: string; reason?: string; model?: string } | null
  detected_label: string | null
  styles: { value: string; label: string }[]
}

export interface RenderSettings {
  aspect_ratio: string
  framing: string
  caption_style: string
  normalize_audio: boolean
}

interface Option {
  value: string
  label: string
}

export interface SelectionSettings {
  intent: string
  clip_count: number
  min_seconds: number
  ideal_seconds: number
  max_seconds: number
  order: string
  auto_render?: boolean
}

export interface ClipList {
  items: ClipView[]
  settings: SelectionSettings
  notes: string[]
  provider: string | null
  generated_at: string | null
  intents: { value: string; label: string }[]
  signal_labels: Record<string, string>
  render_settings: RenderSettings
  render_options: { aspect_ratios: Option[]; framings: Option[]; caption_styles: Option[] }
  cover_settings?: CoverSettings
}
