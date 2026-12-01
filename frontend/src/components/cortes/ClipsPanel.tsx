import { useEffect, useRef, useState } from 'react'
import type { RefObject } from 'react'
import { ApiError, apiGet, apiPost } from '../../services/api'
import type { ClipList, ClipView, SelectionSettings } from '../../types/projects'

function clock(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds))
  const m = Math.floor(s / 60)
  return `${m}:${String(s % 60).padStart(2, '0')}`
}

interface Props {
  projectId: string
  // Muda quando uma nova seleção termina (força recarregar a lista).
  version: string
  busy: boolean
  videoRef: RefObject<HTMLVideoElement | null>
  onStarted: () => void
}

function ClipCard({
  clip,
  labels,
  onPlay,
  playing,
}: {
  clip: ClipView
  labels: Record<string, string>
  onPlay: (c: ClipView) => void
  playing: boolean
}) {
  return (
    <article className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className="rounded-md bg-rose-600 px-2 py-0.5 font-bold text-white">#{clip.rank}</span>
        <span className="font-medium text-slate-200 tabular-nums" title="Score interno relativo a este vídeo">
          {clip.score.toFixed(0)}/100
        </span>
        <span className="text-slate-400 tabular-nums">
          {clock(clip.start_seconds)}–{clock(clip.end_seconds)} · {Math.round(clip.duration_seconds)}s
        </span>
        {clip.provider === 'gemini' && (
          <span className="rounded-full border border-violet-500/40 bg-violet-500/10 px-2 py-0.5 text-violet-300">
            reavaliado por IA
          </span>
        )}
      </div>
      <h4 className="mt-2 font-semibold leading-snug text-slate-100">{clip.suggested_title}</h4>
      <p className="mt-1 text-sm text-slate-400">{clip.selection_reason}</p>

      {(clip.positives.length > 0 || clip.warnings.length > 0) && (
        <ul className="mt-3 space-y-1 text-xs">
          {clip.positives.slice(0, 4).map((p) => (
            <li key={p} className="text-emerald-300/90">
              ✓ {p}
            </li>
          ))}
          {clip.warnings.map((w) => (
            <li key={w} className="text-amber-300/90">
              ⚠ {w}
            </li>
          ))}
        </ul>
      )}

      <details className="mt-3 text-sm">
        <summary className="cursor-pointer text-xs text-slate-400 hover:text-white">Ver fala do trecho e pontuação</summary>
        <p className="mt-2 leading-relaxed text-slate-300">{clip.transcript_text}</p>
        <dl className="mt-3 space-y-1.5">
          {Object.entries(clip.signals).map(([key, value]) => (
            <div key={key} className="grid grid-cols-[10rem_1fr_3rem] items-center gap-2 text-xs">
              <dt className="truncate text-slate-400">{labels[key] ?? key}</dt>
              <dd className="h-1.5 overflow-hidden rounded-full bg-slate-800">
                <div className="h-full bg-rose-500" style={{ width: `${Math.round(value * 100)}%` }} />
              </dd>
              <dd className="text-right text-slate-500 tabular-nums">
                {clip.weights[key] ? `${Math.round(clip.weights[key] * 100)}%` : '—'}
              </dd>
            </div>
          ))}
        </dl>
        <p className="mt-2 text-[11px] text-slate-500">Barra = força do sinal; número = peso no score.</p>
      </details>

      <div className="mt-4 flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => onPlay(clip)}
          className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium hover:bg-slate-700 focus-visible:outline-2 focus-visible:outline-rose-400"
        >
          {playing ? '■ Tocando…' : '▶ Assistir trecho'}
        </button>
        <span className="self-center text-xs text-slate-500">Vídeo vertical com legenda: Fase 4</span>
      </div>
    </article>
  )
}

export function ClipsPanel({ projectId, version, busy, videoRef, onStarted }: Props) {
  const [data, setData] = useState<ClipList | null>(null)
  const [form, setForm] = useState<SelectionSettings | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)
  const [playing, setPlaying] = useState<string | null>(null)
  const stopRef = useRef<(() => void) | null>(null)

  useEffect(() => {
    const ctrl = new AbortController()
    apiGet<ClipList>(`/projects/${projectId}/clips`, ctrl.signal)
      .then((res) => {
        setData(res)
        setForm(res.settings)
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(err instanceof ApiError ? err.message : 'Não foi possível carregar os cortes.')
      })
    return () => ctrl.abort()
  }, [projectId, version])

  useEffect(() => () => stopRef.current?.(), [])

  const play = (clip: ClipView) => {
    const video = videoRef.current
    if (!video) return
    stopRef.current?.()
    if (playing === clip.id) {
      video.pause()
      setPlaying(null)
      return
    }
    const onTime = () => {
      if (video.currentTime >= clip.end_seconds) {
        video.pause()
        stop()
      }
    }
    const stop = () => {
      video.removeEventListener('timeupdate', onTime)
      setPlaying(null)
      stopRef.current = null
    }
    video.addEventListener('timeupdate', onTime)
    stopRef.current = stop
    video.currentTime = clip.start_seconds
    setPlaying(clip.id)
    video.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
    void video.play().catch(() => stop())
  }

  const rerun = async () => {
    if (!form) return
    setSending(true)
    setError(null)
    try {
      await apiPost(`/projects/${projectId}/select`, form)
      onStarted()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível escolher os trechos.')
    } finally {
      setSending(false)
    }
  }

  const num = (key: keyof SelectionSettings, min: number, max: number) => (
    <input
      type="number"
      min={min}
      max={max}
      value={form ? Number(form[key]) : ''}
      onChange={(e) => form && setForm({ ...form, [key]: Number(e.target.value) })}
      className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm tabular-nums"
    />
  )

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-semibold">Melhores trechos</h2>
        {data?.provider && (
          <span className="text-xs text-slate-500">
            {data.provider === 'gemini' ? 'Seleção local + IA (Gemini)' : 'Seleção local (heurística, gratuita)'}
          </span>
        )}
      </div>

      {form && data && (
        <div className="grid grid-cols-2 gap-3 rounded-xl border border-slate-800 bg-slate-900/40 p-4 text-xs text-slate-400 sm:grid-cols-3 lg:grid-cols-6">
          <label className="col-span-2 sm:col-span-1 lg:col-span-2">
            Tipo de corte
            <select
              value={form.intent}
              onChange={(e) => setForm({ ...form, intent: e.target.value })}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100"
            >
              {data.intents.map((i) => (
                <option key={i.value} value={i.value}>
                  {i.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Quantidade{num('clip_count', 1, 20)}
          </label>
          <label>
            Mínimo (s){num('min_seconds', 10, 90)}
          </label>
          <label>
            Ideal (s){num('ideal_seconds', 15, 120)}
          </label>
          <label>
            Máximo (s){num('max_seconds', 20, 180)}
          </label>
          <label className="col-span-2 sm:col-span-1">
            Ordem
            <select
              value={form.order}
              onChange={(e) => setForm({ ...form, order: e.target.value })}
              className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100"
            >
              <option value="potential">Maior potencial</option>
              <option value="chronological">Ordem do vídeo</option>
            </select>
          </label>
          <div className="col-span-2 flex items-end sm:col-span-2 lg:col-span-5">
            <button
              type="button"
              disabled={busy || sending}
              onClick={() => void rerun()}
              className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-semibold text-white hover:bg-rose-500 disabled:opacity-50"
            >
              {data.items.length ? 'Escolher de novo' : 'Escolher trechos'}
            </button>
          </div>
        </div>
      )}

      {error && (
        <p role="alert" className="text-sm text-rose-300">
          {error}
        </p>
      )}
      {data?.notes.map((n) => (
        <p key={n} className="text-xs text-amber-300/90">
          ⓘ {n}
        </p>
      ))}
      {data && data.items.length === 0 && !busy && (
        <p className="text-sm text-slate-400">Nenhum trecho sugerido ainda.</p>
      )}
      <div className="grid gap-3 lg:grid-cols-2">
        {data?.items.map((c) => (
          <ClipCard key={c.id} clip={c} labels={data.signal_labels} onPlay={play} playing={playing === c.id} />
        ))}
      </div>
      <p className="text-xs text-slate-500">
        O score é um ranking interno deste vídeo (não é chance de viralizar). A seleção usa só a fala transcrita.
      </p>
    </section>
  )
}
