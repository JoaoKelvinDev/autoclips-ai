export type PostStatus = 'scheduled' | 'due' | 'publishing' | 'sent' | 'published' | 'failed' | 'cancelled'

export interface ScheduledPost {
  id: string
  clip_id: string
  project_id: string
  project_title: string
  clip_title: string
  clip_rank: number | null
  duration_seconds: number | null
  platform: string
  scheduled_at: string
  local_time: string // AAAA-MM-DDTHH:MM no fuso do usuário
  local_label: string
  caption: string
  hashtags: string[]
  full_caption: string
  status: PostStatus
  status_label: string
  mode: string
  attempts: number
  last_error: string | null
  due_at: string | null
  done_at: string | null
  video_url: string
  download_url: string
}

export interface PostList {
  items: ScheduledPost[]
  due_count: number
  connected: boolean
  next_slots: string[]
}

export interface PublishingSettings {
  timezone: string
  windows: Record<string, string[]>
  max_per_day: number
  min_gap_minutes: number
  default_hashtags: string[]
  weekdays: string[]
}

export interface TikTokAccount {
  configured: boolean
  connected: boolean
  display_name: string | null
  avatar_url: string | null
  connected_at: string | null
  scopes: string[]
  missing_scopes: string[]
  mode: string
  redirect_uri: string
  last_error: string | null
}
