import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, apiGet, apiPost } from '../../services/api'
import type { BufferView, PostList, ScheduledPost, YouTubeView } from '../../types/publishing'

const ACTIVE = ['pending', 'scheduled', 'due', 'publishing', 'queued', 'phone']

/** Publicação do vídeo do Studio no TikTok: mesma agenda dos cortes (entra sozinho quando fica pronto). */
export function StudioPublishBox({ animationId, renderedAt }: { animationId: string; renderedAt: string | null }) {
  const [posts, setPosts] = useState<ScheduledPost[] | null>(null)
  const [connected, setConnected] = useState(false)
  const [busy, setBusy] = useState(false)
  const [youtubeOn, setYoutubeOn] = useState(false)
  const [others, setOthers] = useState<BufferView['own_accounts']>([])

  useEffect(() => {
    apiGet<BufferView>('/publishing/buffer')
      .then((v) => setOthers(v.own_accounts))
      .catch(() => undefined)
    apiGet<YouTubeView>('/publishing/youtube')
      .then((v) => setYoutubeOn(v.connected))
      .catch(() => undefined)
  }, [])
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)

  const load = useCallback(() => {
    apiGet<PostList>(`/publishing/posts?project_id=${animationId}&include_done=true`)
      .then((r) => {
        setPosts(r.items)
        setConnected(r.connected)
      })
      .catch(() => setPosts([]))
  }, [animationId])

  // o agendamento automático acontece logo depois do render: recarrega quando sai um vídeo novo
  useEffect(() => {
    load()
    const again = window.setTimeout(load, 4000) // o post automático é gravado logo depois do “Pronto”
    return () => window.clearTimeout(again)
  }, [load, renderedAt])

  const schedule = async (accountId?: string, youtube = false) => {
    setBusy(true)
    setMsg(null)
    try {
      const p = await (youtube
        ? apiPost<ScheduledPost>(`/publishing/youtube/animations/${animationId}`, {})
        : apiPost<ScheduledPost>(`/publishing/animations/${animationId}`, { account_id: accountId }))
      setMsg({ ok: true, text:
          p.status === 'pending'
            ? `Na agenda para ${p.local_label}. Abra a Agenda e aprove para publicar.`
            : `Agendado no TikTok: ${p.local_label}.`,
      })
      load()
    } catch (err) {
      setMsg({ ok: false, text: err instanceof ApiError ? err.message : 'Não foi possível agendar.' })
    } finally {
      setBusy(false)
    }
  }

  if (posts === null) return null
  const mine = posts.filter((p) => p.platform !== 'youtube')
  const active = mine.filter((p) => ACTIVE.includes(p.status))
  const last = mine[mine.length - 1]
  const youtube = posts.filter((p) => p.platform === 'youtube' && p.status !== 'cancelled').at(-1)
  return (
    <div className="max-w-xs space-y-1 rounded-lg border border-slate-800 p-2 text-xs text-slate-400">
      <p className="font-medium text-slate-200">TikTok</p>
      {active.map((p) => (
        <p key={p.id}>
          <span className="text-emerald-300">● {p.status_label}</span> · {p.local_label}
          {p.account_name ? ` · ${p.account_name}` : ''}
        </p>
      ))}
      {!active.length && last && (
        <p>
          Último: {last.status_label} · {last.local_label}
          {last.post_url && (
            <>
              {' '}
              ·{' '}
              <a href={last.post_url} target="_blank" rel="noreferrer" className="underline hover:text-slate-200">
                ver post
              </a>
            </>
          )}
        </p>
      )}
      {!mine.length && (
        <p>
          {connected
            ? 'Ainda não está na agenda.'
            : 'Conecte o TikTok na Agenda para os vídeos entrarem sozinhos no próximo horário bom.'}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2 pt-1">
        {!active.length && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void schedule()}
            className="rounded-md bg-rose-600 px-2 py-1 font-semibold text-white hover:bg-rose-500 disabled:opacity-50"
          >
            ♪ Agendar no TikTok
          </button>
        )}
        {others
          .filter((a) => !active.some((p) => p.account_id === a.id))
          .map((a) => (
            <button
              key={a.id}
              type="button"
              disabled={busy}
              onClick={() => void schedule(a.id)}
              className="rounded-md bg-slate-800 px-2 py-1 text-slate-200 hover:bg-slate-700 disabled:opacity-50"
            >
              + Agendar em {a.name}
            </button>
          ))}
        <Link to="/agenda" className="underline hover:text-slate-200">
          Ver agenda
        </Link>
      </div>
      {(youtubeOn || youtube) && (
        <div className="space-y-1 border-t border-slate-800 pt-2">
          <p className="font-medium text-slate-200">YouTube Shorts</p>
          {youtube ? (
            <p>
              <span className={youtube.status === 'failed' ? 'text-rose-300' : 'text-emerald-300'}>● {youtube.status_label}</span> ·{' '}
              {youtube.local_label}
              {youtube.status === 'published' && youtube.post_url && (
                <>
                  {' · '}
                  <a href={youtube.post_url} target="_blank" rel="noreferrer" className="underline hover:text-slate-200">
                    ver vídeo
                  </a>
                </>
              )}
            </p>
          ) : (
            <button
              type="button"
              disabled={busy}
              onClick={() => void schedule(undefined, true)}
              className="rounded-md bg-red-600 px-2 py-1 font-semibold text-white hover:bg-red-500 disabled:opacity-50"
            >
              ▶ Agendar no YouTube
            </button>
          )}
        </div>
      )}
      {msg && (
        <p role={msg.ok ? 'status' : 'alert'} className={msg.ok ? 'text-emerald-300' : 'text-rose-300'}>
          {msg.text}
        </p>
      )}
    </div>
  )
}
