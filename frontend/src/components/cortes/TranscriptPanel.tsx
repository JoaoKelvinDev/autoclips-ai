import { useEffect, useMemo, useRef, useState } from 'react'
import type { RefObject } from 'react'
import { formatTime } from '../../lib/format'
import { ApiError, apiGet } from '../../services/api'
import type { TranscriptView } from '../../types/projects'

const LANG: Record<string, string> = { pt: 'Português', en: 'Inglês', es: 'Espanhol', fr: 'Francês', it: 'Italiano', de: 'Alemão' }

function clock(seconds: number): string {
  const s = Math.floor(seconds)
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = s % 60
  const pad = (n: number) => String(n).padStart(2, '0')
  return h > 0 ? `${h}:${pad(m)}:${pad(sec)}` : `${m}:${pad(sec)}`
}

interface Props {
  projectId: string
  transcriptId: string
  videoRef: RefObject<HTMLVideoElement | null>
}

export function TranscriptPanel({ projectId, transcriptId, videoRef }: Props) {
  const [data, setData] = useState<TranscriptView | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [now, setNow] = useState(0)
  const [follow, setFollow] = useState(true)
  const activeRef = useRef<HTMLLIElement | null>(null)

  useEffect(() => {
    const ctrl = new AbortController()
    apiGet<TranscriptView>(`/projects/${projectId}/transcript`, ctrl.signal)
      .then(setData)
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(err instanceof ApiError ? err.message : 'Não foi possível carregar a transcrição.')
      })
    return () => ctrl.abort()
  }, [projectId, transcriptId])

  // Acompanha o tempo do player para destacar o trecho e a palavra atuais.
  useEffect(() => {
    const video = videoRef.current
    if (!video) return
    const onTime = () => setNow(video.currentTime)
    video.addEventListener('timeupdate', onTime)
    return () => video.removeEventListener('timeupdate', onTime)
  }, [videoRef, data])

  const activeId = useMemo(() => {
    if (!data) return null
    const seg = data.segments.find((s) => now >= s.start && now < s.end + 0.15)
    return seg ? seg.id : null
  }, [data, now])

  useEffect(() => {
    if (follow && activeRef.current) activeRef.current.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [activeId, follow])

  const seek = (t: number) => {
    const video = videoRef.current
    if (!video) return
    video.currentTime = t
    void video.play().catch(() => undefined)
  }

  if (error) return <p role="alert" className="text-sm text-rose-300">{error}</p>
  if (!data) return <p className="text-sm text-slate-400">Carregando transcrição…</p>

  const base = `/api/v1/projects/${projectId}/transcript/export`

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/40">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 p-4">
        <div>
          <p className="font-medium">Transcrição</p>
          <p className="text-xs text-slate-500">
            {LANG[data.language] ?? data.language}
            {data.language_probability != null && ` (${Math.round(data.language_probability * 100)}% de confiança)`} ·{' '}
            {data.word_count.toLocaleString('pt-BR')} palavras · modelo {data.model_name} ·{' '}
            {String(data.params.device ?? '')} · {formatTime(data.created_at)}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <label className="flex items-center gap-1 text-slate-400">
            <input type="checkbox" checked={follow} onChange={(e) => setFollow(e.target.checked)} className="accent-rose-500" />
            Acompanhar o vídeo
          </label>
          {(['srt', 'vtt', 'txt'] as const).map((f) => (
            <a
              key={f}
              href={`${base}?format=${f}`}
              download
              className="rounded-md bg-slate-800 px-2 py-1 font-medium uppercase hover:bg-slate-700"
            >
              {f}
            </a>
          ))}
        </div>
      </div>
      {data.segments.length === 0 ? (
        <p className="p-4 text-sm text-slate-400">Nenhuma fala foi detectada no áudio.</p>
      ) : (
        <ol className="max-h-[28rem] space-y-1 overflow-y-auto p-2">
          {data.segments.map((seg) => {
            const active = seg.id === activeId
            return (
              <li
                key={seg.id}
                ref={active ? activeRef : undefined}
                className={`flex gap-3 rounded-lg px-2 py-1.5 ${active ? 'bg-slate-800' : ''}`}
              >
                <button
                  type="button"
                  onClick={() => seek(seg.start)}
                  className="shrink-0 pt-0.5 font-mono text-xs text-rose-300 tabular-nums hover:text-rose-200"
                  title="Ir para este trecho"
                >
                  {clock(seg.start)}
                </button>
                <p className="text-sm leading-relaxed text-slate-200">
                  {seg.words.length > 0
                    ? seg.words.map((w, i) => {
                        const on = active && now >= w.start && now < w.end + 0.05
                        const low = w.probability != null && w.probability < 0.5
                        return (
                          <span
                            key={i}
                            onClick={() => seek(w.start)}
                            className={`cursor-pointer rounded ${on ? 'bg-amber-400 text-slate-950' : ''} ${
                              low && !on ? 'underline decoration-amber-500/60 decoration-dotted' : ''
                            }`}
                            title={low ? 'Palavra com baixa confiança' : undefined}
                          >
                            {w.word}
                          </span>
                        )
                      })
                    : seg.text}
                </p>
              </li>
            )
          })}
        </ol>
      )}
    </div>
  )
}
