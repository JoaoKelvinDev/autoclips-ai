export type PostStatus = 'scheduled' | 'due' | 'publishing' | 'sent' | 'published' | 'failed' | 'cancelled'

export interface ScheduledPost {
  id: string
  account_id: string | null
  account_name: string | null
  account_missing: boolean
  kind: 'clip' | 'studio'
  clip_id: string | null
  animation_id: string | null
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
  delivery: Delivery
  delivery_label: string
  post_options: PostOptions
  post_url: string | null
  attempts: number
  last_error: string | null
  due_at: string | null
  done_at: string | null
  video_url: string
  cover_url: string | null
  download_url: string
}

export type Delivery = 'auto' | 'draft' | 'direct'
export type PrivacyLevel = 'PUBLIC_TO_EVERYONE' | 'MUTUAL_FOLLOW_FRIENDS' | 'FOLLOWER_OF_CREATOR' | 'SELF_ONLY'

export interface PostOptions {
  privacy_level?: PrivacyLevel
  allow_comment?: boolean
  allow_duet?: boolean
  allow_stitch?: boolean
  brand_content?: boolean
  brand_organic?: boolean
}

export interface PostDefaults {
  delivery: Delivery
  privacy_level: PrivacyLevel
  allow_comment: boolean
  allow_duet: boolean
  allow_stitch: boolean
}

export interface TikTokCreator {
  nickname: string | null
  username: string | null
  avatar_url: string | null
  privacy_options: PrivacyLevel[]
  privacy_labels: Record<string, string>
  comment_disabled: boolean
  duet_disabled: boolean
  stitch_disabled: boolean
  max_duration_seconds: number | null
  audited: boolean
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
  post_defaults: PostDefaults
  auto_schedule: { clips: boolean; studio: boolean }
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
  audited: boolean
  redirect_uri: string
  last_error: string | null
  id: string | null
  accounts: TikTokAccountSummary[]
}

export interface TikTokAccountSummary {
  id: string
  display_name: string | null
  avatar_url: string | null
  connected_at: string | null
  is_default: boolean
  mode: string
  missing_scopes: string[]
  last_error: string | null
}
