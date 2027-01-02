import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, apiDelete, apiPost, apiSend } from '../../services/api'
import type { ScheduledPost } from '../../types/publishing'

const btn = 'rounded-lg px-3 py-1.5 text-xs font-medium disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-rose-400'
const input = 'mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100'

const STATUS_CLS: Record<string, string> = {
  pending: 'bg-rose-500/15 text-rose-200 border-rose-400/50',
  scheduled: 'bg-sky-500/15 text-sky-300 border-sky-500/30',
  publishing: 'bg-violet-500/15 text-violet-300 border-violet-500/30',
  queued: 'bg-emerald-500/15 text-emerald-200 border-emerald-500/40',
  published: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  failed: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
  cancelled: 'bg-slate-700/40 text-slate-400 border-slate-600',
}

/** Um Short na Agenda: aprovar, editar, publicar agora ou tirar. */
export function YouTubeCard({ post, onChanged }: { post: ScheduledPost; onChanged: () => void }) {
  const [editing, setEditing] = useState(false)
  const [title, setTitle] = useState(post.youtube_title ?? '')
  const [caption, setCaption] = useState(post.caption)
  const [tags, setTags] = useState(post.hashtags.join(' '))
  const [when, setWhen] = useState(post.local_time)
  const [ai, setAi] = useState(Boolean(post.post_options.ai_generated))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const pending = post.status === 'pending'
  const queued = post.status === 'queued'
  const open = ['scheduled', 'failed', 'queued'].includes(post.status)
  const channel = post.account_name ?? 'seu canal'

  const run = async (fn: () => Promise<unknown>) => {
    setBusy(true)
    setError(null)
    try {
      await fn()
      setEditing(false)
      onChanged()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível salvar.')
    } finally {
      setBusy(false)
    }
  }
  const path = `/publishing/posts/${post.id}`
  const save = () =>
    run(() =>
      apiSend('PATCH', path, {
        title,
        caption,
        hashtags: tags.split(/[\s,]+/).filter(Boolean),
        options: { ai_generated: ai },
        scheduled_at: when !== post.local_time || post.status === 'failed' ? when : undefined,
      }),
    )

  return (
    <article
      className={`flex gap-4 rounded-xl border p-4 ${pending ? 'border-rose-400/50 bg-rose-500/5' : 'border-slate-800 bg-slate-900/40'}`}
    >
      <video
        src={post.video_url}
        controls
        preload="metadata"
        className="h-48 shrink-0 rounded-lg bg-black object-cover"
        style={{ width: '6.75rem' }}
      />
      <div className="min-w-0 flex-1 space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className={`rounded-full border px-2 py-0.5 text-xs font-medium ${STATUS_CLS[post.status] ?? ''}`}>
            {post.status_label}
          </span>
          <span className="text-sm font-semibold text-slate-100">{post.local_label}</span>
          <span className="text-xs font-medium text-red-300">
            {post.platform_label}
            {post.account_name && <span className="text-slate-300"> · {post.account_name}</span>}
          </span>
        </div>
        <p className="truncate text-xs text-slate-400">
          <Link to={`/studio/${post.animation_id}`} className="hover:text-slate-200 hover:underline">
            {post.project_title}
          </Link>
          {post.duration_seconds ? ` · ${Math.round(post.duration_seconds)} s` : ''}
        </p>

        {editing ? (
          <div className="space-y-2 text-xs text-slate-400">
            <label className="block">
              Título ({title.length}/100)
              <input value={title} maxLength={100} onChange={(e) => setTitle(e.target.value)} className={input} />
            </label>
            <label className="block">
              Descrição
              <textarea value={caption} rows={3} maxLength={2000} onChange={(e) => setCaption(e.target.value)} className={input} />
            </label>
            <label className="block">
              Hashtags (separe por espaço)
              <input value={tags} onChange={(e) => setTags(e.target.value)} className={input} />
            </label>
            <label className="block">
              Data e hora
              <input
                type="datetime-local"
                value={when}
                onChange={(e) => setWhen(e.target.value)}
                className="mt-1 block rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100"
              />
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={ai} onChange={(e) => setAi(e.target.checked)} className="accent-rose-600" />
              Avisar que foi feito com IA (o YouTube exige em vídeos realistas)
            </label>
            <div className="flex gap-2">
              <button type="button" disabled={busy || !title.trim()} onClick={() => void save()} className={`${btn} bg-rose-600 text-white hover:bg-rose-500`}>
                {busy ? 'Salvando…' : 'Salvar'}
              </button>
              <button type="button" onClick={() => setEditing(false)} className={`${btn} bg-slate-800 hover:bg-slate-700`}>
                Desistir
              </button>
            </div>
          </div>
        ) : (
          <>
            <p className="text-sm font-semibold text-slate-100">{post.youtube_title}</p>
            <p className="text-sm whitespace-pre-wrap text-slate-300">{post.full_caption}</p>
          </>
        )}

        {!editing && pending && (
          <p className="text-xs text-emerald-200">
            Ao aprovar, este vídeo sai <b>público</b> em <b>{channel}</b> no horário acima
            {post.post_options.ai_generated ? ', com o aviso “feito com IA”' : ''}.
          </p>
        )}
        {!editing && post.status === 'scheduled' && !post.last_error && (
          <p className="text-xs text-slate-400">Aprovado. O envio ao canal começa em até 30 segundos; deixe o AutoClips aberto.</p>
        )}
        {!editing && queued && (
          <p className="text-xs text-slate-400">Já está no canal, privado. O YouTube publica no horário, mesmo com o PC desligado.</p>
        )}
        {post.status === 'published' && post.post_url && (
          <a href={post.post_url} target="_blank" rel="noreferrer" className="text-xs text-emerald-300 underline">
            Ver o vídeo no YouTube
          </a>
        )}
        {post.last_error && (
          <p className={`text-xs ${post.status === 'failed' ? 'text-rose-300' : 'text-amber-300'}`}>{post.last_error}</p>
        )}
        {error && (
          <p role="alert" className="text-xs text-rose-300">
            {error}
          </p>
        )}

        {!editing && (
          <div className="flex flex-wrap gap-2 pt-1">
            {pending && (
              <>
                <button type="button" disabled={busy} onClick={() => void run(() => apiPost(`${path}/approve`, {}))} className={`${btn} bg-emerald-600 text-white hover:bg-emerald-500`}>
                  ✓ Aprovar
                </button>
                <button type="button" disabled={busy} onClick={() => void run(() => apiPost(`${path}/reject`, {}))} className={`${btn} bg-slate-800 text-rose-300 hover:bg-slate-700`}>
                  ✕ Recusar
                </button>
              </>
            )}
            {(pending || open) && (
              <button type="button" onClick={() => setEditing(true)} className={`${btn} bg-slate-800 hover:bg-slate-700`}>
                ✎ Editar
              </button>
            )}
            {open && (
              <>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    if (window.confirm(`Publicar agora, público, em ${channel}?`)) void run(() => apiPost(`${path}/send`, {}))
                  }}
                  className={`${btn} bg-slate-800 hover:bg-slate-700`}
                >
                  ↑ Publicar agora
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => {
                    if (!queued || window.confirm('Tirar da agenda? O vídeo, ainda privado, será apagado do canal. O original continua no Studio.'))
                      void run(() => apiPost(`${path}/cancel`, {}))
                  }}
                  className={`${btn} bg-slate-800 text-rose-300 hover:bg-slate-700`}
                >
                  Tirar da agenda
                </button>
              </>
            )}
            {['published', 'cancelled'].includes(post.status) && (
              <button type="button" disabled={busy} onClick={() => void run(() => apiDelete(path))} className={`${btn} bg-slate-800 text-slate-400 hover:bg-slate-700`}>
                Apagar do histórico
              </button>
            )}
          </div>
        )}
      </div>
    </article>
  )
}
