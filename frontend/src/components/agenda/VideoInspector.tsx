import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, apiPost } from '../../services/api'
import type { KwaiProfile, ScheduledPost, TikTokAccountSummary, TikTokCreator } from '../../types/publishing'
import { PhonePublish } from '../PhonePublish'
import { dayLabel, hour, profileName, thumbUrl, type VideoRef } from './flow'
import { PostCard } from './PostCard'
import { btn, Icon, PlatformIcon, tone } from './ui'
import { YouTubeCard } from './YouTubeCard'

export interface FreeProfile {
  key: string
  platform: 'tiktok' | 'kwai' | 'youtube'
  id: string
  name: string
}

const ON_PHONE = ['pending', 'scheduled', 'due', 'failed', 'queued', 'phone']

/** Tudo de um vídeo: prévia, QR do celular, onde ele já está e onde ainda dá para postar. */
export function VideoInspector({
  video,
  posts,
  selectedId,
  repeats,
  free,
  connected,
  creatorOf,
  accounts,
  kwaiProfiles,
  onSelect,
  onChanged,
  onScheduled,
}: {
  video: VideoRef
  posts: ScheduledPost[]
  selectedId: string | null
  repeats: Map<string, ScheduledPost>
  free: FreeProfile[]
  connected: boolean
  creatorOf: (p: ScheduledPost) => TikTokCreator | null
  accounts: TikTokAccountSummary[]
  kwaiProfiles: KwaiProfile[]
  onSelect: (id: string | null) => void
  onChanged: () => void
  onScheduled: (p: ScheduledPost) => void
}) {
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const post = posts.find((p) => p.id === selectedId) ?? null

  const schedule = async (to: FreeProfile) => {
    setBusy(to.key)
    setError(null)
    try {
      const created =
        to.platform === 'youtube'
          ? await apiPost<ScheduledPost>(`/publishing/youtube/animations/${video.id}`, {})
          : to.platform === 'kwai'
            ? await apiPost<ScheduledPost>(`/publishing/kwai/videos/${video.kind}/${video.id}`, { profile_id: to.id })
            : video.kind === 'studio'
              ? await apiPost<ScheduledPost>(`/publishing/animations/${video.id}`, { account_id: to.id })
              : await apiPost<ScheduledPost>('/publishing/posts', { clip_id: video.id, account_id: to.id })
      onScheduled(created)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível agendar.')
    } finally {
      setBusy(null)
    }
  }

  const twins = post?.platform === 'tiktok' ? posts.filter((p) => p.id !== post.id && p.status === 'pending' && p.platform !== 'youtube') : []
  const note = twins.length
    ? `Aprovar ou recusar vale também para ${twins.map((p) => `${p.platform_label} ${profileName(p)}`).join(', ')}.`
    : null

  return (
    <div className="panel-in space-y-5 rounded-2xl border border-slate-700 bg-slate-900 p-5">
      <div>
        <h2 className="text-lg leading-snug font-semibold text-balance text-slate-50">{video.title}</h2>
        <p className="mt-0.5 text-xs text-slate-400">
          {video.duration ? `${Math.round(video.duration)} s · ` : ''}
          <Link
            to={video.kind === 'studio' ? `/studio/${video.id}` : `/cortes/${video.projectId}`}
            className="underline underline-offset-2 hover:text-slate-200"
          >
            abrir no {video.kind === 'studio' ? 'Studio' : 'Motor de Cortes'}
          </Link>
        </p>
      </div>

      <div className="flex flex-wrap items-start gap-4">
        <video src={video.videoUrl} poster={thumbUrl(video)} controls preload="none" className="aspect-[9/16] w-32 rounded-lg bg-black object-cover" />
        <div className="min-w-0 flex-1 basis-40">
          {post?.platform === 'youtube' ? (
            <p className="text-xs text-slate-400">
              Este post não precisa do celular: aprovado, o YouTube publica sozinho. Escolha um perfil do TikTok ou do Kwai
              abaixo para ver o QR code.
            </p>
          ) : (
            <PhonePublish
              kind={video.kind}
              id={video.id}
              dest={post && ON_PHONE.includes(post.status) ? post.account_id : null}
              destLabel={post && ON_PHONE.includes(post.status) ? `${post.platform_label} ${profileName(post)}` : undefined}
            />
          )}
        </div>
      </div>

      {posts.length > 0 && (
        <section>
          <h3 className="mb-2 text-sm font-medium text-slate-200">Onde este vídeo está</h3>
          <ul className="divide-y divide-slate-800 border-y border-slate-800">
            {posts.map((p) => {
              const open = p.id === post?.id
              const repeated = repeats.get(p.id)
              return (
                <li key={p.id}>
                  <button
                    type="button"
                    aria-expanded={open}
                    onClick={() => onSelect(open ? null : p.id)}
                    className="flex w-full items-center gap-2.5 py-2.5 text-left text-sm focus-visible:outline-2 focus-visible:outline-cyan-300"
                  >
                    <PlatformIcon platform={p.platform} />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-slate-100">{profileName(p)}</span>
                      <span className={`block text-xs ${tone(p)}`}>
                        {p.status_label}
                        <span className="text-slate-400 tabular-nums">
                          {' · '}
                          {dayLabel(p.local_time)}, {hour(p.local_time)}
                        </span>
                      </span>
                    </span>
                    {repeated && (
                      <span className="inline-flex items-center gap-1 rounded-md bg-amber-400/15 px-1.5 py-0.5 text-xs text-amber-200">
                        <Icon name="warning" className="h-3.5 w-3.5" />
                        repetido
                      </span>
                    )}
                    <Icon name="chevron" className={`h-4 w-4 text-slate-500 transition-transform ${open ? 'rotate-90' : ''}`} />
                  </button>
                  {open && (
                    <div className="space-y-3 pb-4">
                      {repeated && (
                        <p className="rounded-lg bg-amber-400/10 px-3 py-2 text-xs text-amber-100">
                          Este mesmo vídeo {repeated.status === 'published' ? 'já saiu' : 'já está marcado'} nesse perfil em{' '}
                          {repeated.local_label.toLowerCase()}. Para não postar duas vezes,{' '}
                          {p.status === 'pending' ? 'recuse este' : 'tire este da agenda'}.
                        </p>
                      )}
                      {p.platform === 'youtube' ? (
                        <YouTubeCard key={`${p.id}-${p.status}-${p.local_time}`} post={p} onChanged={onChanged} />
                      ) : (
                        <PostCard
                          key={`${p.id}-${p.status}-${p.local_time}-${p.account_id}`}
                          post={p}
                          onChanged={onChanged}
                          connected={connected && !p.account_missing}
                          creator={creatorOf(p)}
                          accounts={accounts}
                          kwaiProfiles={kwaiProfiles}
                          note={note}
                        />
                      )}
                    </div>
                  )}
                </li>
              )
            })}
          </ul>
        </section>
      )}

      {free.length > 0 && (
        <section>
          <h3 className="text-sm font-medium text-slate-200">{posts.length ? 'Ainda não está em' : 'Agendar em'}</h3>
          <p className="mt-0.5 mb-2 text-xs text-slate-400">Entra no próximo horário livre do perfil. Dá para mudar depois.</p>
          <div className="flex flex-wrap gap-2">
            {free.map((f) => (
              <button
                key={f.key}
                type="button"
                disabled={busy !== null}
                onClick={() => void schedule(f)}
                className={`${btn} inline-flex items-center gap-1.5 bg-slate-800 text-slate-100 hover:bg-slate-700`}
              >
                <PlatformIcon platform={f.platform} />
                {busy === f.key ? 'Agendando…' : f.name}
                <Icon name="plus" className="h-3.5 w-3.5 text-slate-400" />
              </button>
            ))}
          </div>
        </section>
      )}
      {error && (
        <p role="alert" className="text-xs text-rose-300">
          {error}
        </p>
      )}
    </div>
  )
}
