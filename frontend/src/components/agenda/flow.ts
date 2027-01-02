import type { ReadyVideo, ScheduledPost } from '../../types/publishing'

/** O caminho de um vídeo na Agenda: pronto → com você → programado → postado. */
export const STAGES = ['prontos', 'fazer', 'programados', 'postados'] as const
export type Stage = (typeof STAGES)[number]

export interface VideoRef {
  key: string
  kind: 'clip' | 'studio'
  id: string
  projectId: string
  title: string
  duration: number | null
  videoUrl: string
}

/** Uma linha da lista: um vídeo e os posts dele que pertencem àquele grupo. */
export interface Entry {
  id: string
  group: string
  when: string | null
  video: VideoRef
  posts: ScheduledPost[]
}

export const videoId = (p: ScheduledPost) => (p.kind === 'studio' ? p.animation_id : p.clip_id) ?? ''
export const videoKey = (p: ScheduledPost) => `${p.kind}:${videoId(p)}`
export const thumbUrl = (v: VideoRef) => `/api/v1/publishing/videos/${v.kind}/${v.id}/thumb`

const fromPost = (p: ScheduledPost): VideoRef => ({
  key: videoKey(p),
  kind: p.kind,
  id: videoId(p),
  projectId: p.project_id,
  title: p.clip_title,
  duration: p.duration_seconds,
  videoUrl: p.video_url,
})

const fromReady = (v: ReadyVideo): VideoRef => ({
  key: `${v.kind}:${v.id}`,
  kind: v.kind,
  id: v.id,
  projectId: v.project_id,
  title: v.title,
  duration: v.duration_seconds,
  videoUrl: v.video_url,
})

const TASKS = ['Resolver erro', 'Aprovar', 'Publicar agora', 'Terminar no app do TikTok', 'Confirmar se você publicou'] as const

function task(p: ScheduledPost): (typeof TASKS)[number] | null {
  if (p.status === 'failed') return 'Resolver erro'
  if (p.status === 'pending') return 'Aprovar'
  if (p.status === 'due') return 'Publicar agora'
  if (p.status === 'sent' && p.mode !== 'direct') return 'Terminar no app do TikTok'
  if (p.status === 'phone') return 'Confirmar se você publicou'
  return null
}

export function stageOf(p: ScheduledPost): Stage | null {
  if (p.status === 'cancelled') return null
  if (p.status === 'published') return 'postados'
  return task(p) ? 'fazer' : 'programados'
}

const DAY = new Intl.DateTimeFormat('pt-BR', { weekday: 'long', day: '2-digit', month: '2-digit' })
const pad = (n: number) => String(n).padStart(2, '0')
const isoDay = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`

/** "2027-01-02T16:00" → "Hoje", "Amanhã" ou "Segunda-feira, 04/01" */
export function dayLabel(local: string): string {
  const day = local.slice(0, 10)
  const now = new Date()
  if (day === isoDay(now)) return 'Hoje'
  if (day === isoDay(new Date(now.getFullYear(), now.getMonth(), now.getDate() + 1))) return 'Amanhã'
  const text = DAY.format(new Date(`${day}T12:00`))
  return text[0].toUpperCase() + text.slice(1)
}
export const hour = (local: string) => local.slice(11, 16)

function collect(posts: ScheduledPost[], group: (p: ScheduledPost) => string, split: (p: ScheduledPost) => string): Entry[] {
  const out = new Map<string, Entry>()
  for (const p of posts) {
    const id = `${group(p)}|${split(p)}|${videoKey(p)}`
    const entry = out.get(id)
    if (entry) entry.posts.push(p)
    else out.set(id, { id, group: group(p), when: p.local_time, video: fromPost(p), posts: [p] })
  }
  return [...out.values()]
}

export function buildFlow(posts: ScheduledPost[], videos: ReadyVideo[]): Record<Stage, Entry[]> {
  const live = posts.filter((p) => p.status !== 'cancelled').sort((a, b) => a.scheduled_at.localeCompare(b.scheduled_at))
  const used = new Set(live.map(videoKey))
  const of = (stage: Stage) => live.filter((p) => stageOf(p) === stage)
  return {
    prontos: videos
      .map(fromReady)
      .filter((v) => !used.has(v.key))
      .map((video) => ({ id: `pronto|${video.key}`, group: '', when: null, video, posts: [] })),
    fazer: collect(of('fazer'), (p) => task(p) ?? '', () => '').sort(
      (a, b) => TASKS.indexOf(a.group as (typeof TASKS)[number]) - TASKS.indexOf(b.group as (typeof TASKS)[number]),
    ),
    programados: collect(of('programados'), (p) => dayLabel(p.local_time), (p) => p.local_time),
    postados: collect(of('postados').reverse(), () => '', () => ''),
  }
}

/** Nome do perfil onde o post sai de verdade: no Buffer, uma conta do app pode publicar por outro perfil. */
export function profileName(p: ScheduledPost): string {
  const fromUrl = p.platform === 'tiktok' ? p.post_url?.match(/\/@([^/]+)\//)?.[1] : undefined
  const name =
    fromUrl ?? (p.platform === 'tiktok' && p.status !== 'published' ? (p.buffer_channel ?? p.account_name) : p.account_name)
  const account = p.account_name ?? p.platform_label
  return name && name.toLowerCase() !== account.toLowerCase() ? name : account
}
export const profileOf = (p: ScheduledPost) => `${p.platform}:${profileName(p).toLowerCase()}`

/** Posts que repetiriam o mesmo vídeo num perfil onde ele já saiu ou já vai sair antes. */
export function findRepeats(posts: ScheduledPost[]): Map<string, ScheduledPost> {
  const first = new Map<string, ScheduledPost>()
  const out = new Map<string, ScheduledPost>()
  const rank = (p: ScheduledPost) => (p.status === 'published' ? 0 : 1)
  const live = posts
    .filter((p) => p.status !== 'cancelled')
    .sort((a, b) => rank(a) - rank(b) || a.scheduled_at.localeCompare(b.scheduled_at))
  for (const p of live) {
    const key = `${videoKey(p)}|${profileOf(p)}`
    const seen = first.get(key)
    if (!seen) first.set(key, p)
    else if (p.status !== 'published') out.set(p.id, seen)
  }
  return out
}

/** "em 1 h 36 min" */
export function until(iso: string, now: number): string {
  const min = Math.round((new Date(iso).getTime() - now) / 60_000)
  if (min <= 0) return 'agora'
  if (min < 60) return `em ${min} min`
  const h = Math.floor(min / 60)
  if (h < 24) return min % 60 ? `em ${h} h ${min % 60} min` : `em ${h} h`
  const d = Math.floor(h / 24)
  return h % 24 ? `em ${d} d ${h % 24} h` : `em ${d} d`
}
