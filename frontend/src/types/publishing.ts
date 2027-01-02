export type PostStatus = 'queued' | 'pending' | 'scheduled' | 'due' | 'publishing' | 'sent' | 'published' | 'failed' | 'cancelled' | 'phone'

export interface ScheduledPost {
  id: string
  account_id: string | null
  account_name: string | null
  account_missing: boolean
  account_kind: 'tiktok' | 'kwai' | 'youtube'
  platform_label: string
  /** Kwai: título de até 30 caracteres e legenda + hashtags até 1000 */
  kwai_title: string | null
  kwai_text: string | null
  /** YouTube: título do Short (a legenda vira a descrição) */
  youtube_title: string | null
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
  /** por onde o post sai hoje (null: à mão, ou modo não liberado) */
  send_via: 'buffer' | 'direct' | 'draft' | null
  /** perfil do TikTok no Buffer que publica por esta conta */
  buffer_channel: string | null
  attempts: number
  last_error: string | null
  due_at: string | null
  done_at: string | null
  video_url: string
  cover_url: string | null
  download_url: string
}

export type Delivery = 'auto' | 'buffer' | 'draft' | 'direct'
export type PrivacyLevel = 'PUBLIC_TO_EVERYONE' | 'MUTUAL_FOLLOW_FRIENDS' | 'FOLLOWER_OF_CREATOR' | 'SELF_ONLY'

export interface PostOptions {
  privacy_level?: PrivacyLevel
  allow_comment?: boolean
  allow_duet?: boolean
  allow_stitch?: boolean
  brand_content?: boolean
  brand_organic?: boolean
  ai_generated?: boolean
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
  due_kwai: number
  pending_count: number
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
  /** Contas em que o automático agenda; vazio = só a conta padrão. */
  auto_accounts: string[]
  require_approval: boolean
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

export interface BufferView {
  configured: boolean
  connected: boolean
  enabled: boolean
  active: boolean
  organization: string | null
  limit: number
  channels: { id: string; name: string; display_name: string; disconnected: boolean; locked: boolean; paused: boolean }[]
  accounts: { id: string; name: string; channel_id: string | null }[]
  /** Canais sem login do TikTok no AutoClips: publicam só pelo Buffer. */
  own_accounts: { id: string; name: string }[]
  checked_at: string | null
  last_error: string | null
}

export interface KwaiProfile {
  id: string
  name: string
}

export interface KwaiConfig {
  profiles: KwaiProfile[]
  /** todo post novo do TikTok ganha o mesmo post no Kwai */
  mirror: boolean
}

/** Vídeo já gerado (Studio ou corte), agendado ou não. */
export interface ReadyVideo {
  kind: 'clip' | 'studio'
  id: string
  project_id: string
  title: string
  duration_seconds: number | null
  rendered_at: string | null
  video_url: string
}

export interface YouTubeSettings {
  windows: Record<string, string[]>
  max_per_day: number
}

export interface YouTubeView {
  configured: boolean
  connected: boolean
  channel: { id: string; title: string | null; handle: string | null; avatar_url: string | null } | null
  connected_at: string | null
  last_error: string | null
  /** Último vídeo de teste enviado (não listado). */
  test: {
    video_id: string
    url: string
    title: string
    sent_at: string
    privacy: string | null
    upload_status: string | null
    problem: string | null
  } | null
}
