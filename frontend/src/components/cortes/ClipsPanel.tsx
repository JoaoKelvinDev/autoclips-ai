import { useEffect, useRef, useState } from 'react'
import type { RefObject } from 'react'
import { Link } from 'react-router-dom'
import { ApiError, apiGet, apiPost } from '../../services/api'
import { ClipEditor } from './ClipEditor'
import { CoverEditor, CoverProjectSettings } from './CoverEditor'
import type { ClipList, ClipView, CoverSettings, RenderSettings, SelectionSettings } from '../../types/projects'
import type { PostList, ScheduledPost } from '../../types/publishing'
import { PhonePublish } from '../PhonePublish'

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

const RENDER_BADGE: Record<string, { text: string; cls: string }> = {
  pending: { text: 'Vídeo não gerado', cls: 'text-slate-500' },
  queued: { text: 'Na fila para gerar', cls: 'text-sky-300' },
  rendering: { text: 'Gerando vídeo…', cls: 'text-sky-300' },
  rendered: { text: 'Vídeo pronto', cls: 'text-emerald-300' },
  failed: { text: 'Falhou ao gerar', cls: 'text-rose-300' },
  outdated: { text: 'Editado — gere de novo para aplicar', cls: 'text-amber-300' },
}

function ClipCard({
  clip,
  labels,
  onPlay,
  playing,
  onRender,
  renderDisabled,
  videoRef,
  onChanged,
  post,
  onSchedule,
  coverSettings,
}: {
  clip: ClipView
  labels: Record<string, string>
  onPlay: (c: ClipView) => void
  playing: boolean
  onRender: (c: ClipView) => void
  renderDisabled: boolean
  videoRef: RefObject<HTMLVideoElement | null>
  onChanged: () => void
  post?: ScheduledPost
  onSchedule: (c: ClipView) => void
  coverSettings?: CoverSettings
}) {
  const [editing, setEditing] = useState(false)
  const badge = RENDER_BADGE[clip.render_status] ?? RENDER_BADGE.pending
  const base = `/api/v1/clips/${clip.id}`
  const version = clip.rendered_at ? `?v=${encodeURIComponent(clip.rendered_at)}` : ''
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
        {clip.origin === 'manual' && (
          <span className="rounded-full border border-slate-600 px-2 py-0.5 text-slate-300">manual</span>
        )}
        {clip.captions_edited && (
          <span className="rounded-full border border-slate-600 px-2 py-0.5 text-slate-300">legenda corrigida</span>
        )}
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

      {clip.has_video && (
        <div className="mt-4 flex flex-col gap-3 sm:flex-row">
          <video
            key={clip.rendered_at ?? ''}
            controls
            preload="metadata"
            src={`${base}/video${version}`}
            className="max-h-[26rem] w-full rounded-lg bg-black sm:w-56"
          />
          <div className="min-w-0 flex-1 space-y-2 text-xs">
            <p className="font-medium text-slate-300">Pronto para postar</p>
            <ul className="space-y-1">
              {clip.platforms.map((p) => (
                <li key={p.platform} className={p.ok ? 'text-emerald-300' : 'text-amber-300'}>
                  {p.ok ? '✓' : '⚠'} {p.label}
                  {p.notes.length > 0 && <span className="text-slate-400"> — {p.notes.join('; ')}</span>}
                </li>
              ))}
            </ul>
            <p className="text-slate-500">
              Sugestão de legenda para o post: <span className="text-slate-300">{clip.suggested_title}</span>
            </p>
            <div className="flex flex-wrap gap-2 pt-1">
              <a
                href={`${base}/download`}
                className="rounded-lg bg-rose-600 px-3 py-1.5 font-semibold text-white hover:bg-rose-500"
              >
                Baixar MP4
              </a>
              <a href={`${base}/download?kind=srt`} className="rounded-lg bg-slate-800 px-3 py-1.5 font-medium hover:bg-slate-700">
                Legenda SRT
              </a>
            </div>
            <div className="pt-2">
              <PhonePublish kind="clip" id={clip.id} />
            </div>
          </div>
        </div>
      )}
      <CoverEditor clip={clip} settings={coverSettings} disabled={renderDisabled} onChanged={onChanged} />
      {clip.render_status === 'failed' && clip.render_error && (
        <p role="alert" className="mt-3 text-xs text-rose-300">
          {clip.render_error}
        </p>
      )}

      <div className="mt-4 flex flex-wrap items-center gap-2">
        <button
          type="button"
          onClick={() => onPlay(clip)}
          className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium hover:bg-slate-700 focus-visible:outline-2 focus-visible:outline-rose-400"
        >
          {playing ? '■ Tocando…' : '▶ Assistir no original'}
        </button>
        <button
          type="button"
          disabled={renderDisabled}
          onClick={() => onRender(clip)}
          className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium hover:bg-slate-700 disabled:opacity-50"
        >
          {clip.has_video ? 'Gerar de novo' : 'Gerar só este'}
        </button>
        <button
          type="button"
          disabled={renderDisabled}
          onClick={() => setEditing((e) => !e)}
          aria-expanded={editing}
          className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium hover:bg-slate-700 disabled:opacity-50"
        >
          {editing ? 'Fechar edição' : '✎ Editar'}
        </button>
        {clip.has_video &&
          (post ? (
            <Link
              to="/agenda"
              className="rounded-lg border border-amber-400/40 bg-amber-500/10 px-3 py-1.5 text-xs font-medium text-amber-200 hover:bg-amber-500/20"
              title="Ver na agenda"
            >
              ♪ TikTok: {post.local_label}
            </Link>
          ) : (
            <button
              type="button"
              disabled={renderDisabled}
              onClick={() => onSchedule(clip)}
              className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium hover:bg-slate-700 disabled:opacity-50"
            >
              ♪ Agendar no TikTok
            </button>
          ))}
        <span className={`text-xs ${badge.cls}`}>{badge.text}</span>
      </div>
      {editing && <ClipEditor clip={clip} videoRef={videoRef} onSaved={onChanged} />}
    </article>
  )
}

export function ClipsPanel({ projectId, version, busy, videoRef, onStarted }: Props) {
  const [data, setData] = useState<ClipList | null>(null)
  const [form, setForm] = useState<SelectionSettings | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)
  const [playing, setPlaying] = useState<string | null>(null)
  const [render, setRender] = useState<RenderSettings | null>(null)
  const [localKey, setLocalKey] = useState(0)
  const [manual, setManual] = useState({ start: '', end: '', title: '' })
  const stopRef = useRef<(() => void) | null>(null)
  const [posts, setPosts] = useState<Record<string, ScheduledPost>>({})
  const [scheduleMsg, setScheduleMsg] = useState<string | null>(null)

  useEffect(() => {
    const ctrl = new AbortController()
    apiGet<PostList>(`/publishing/posts?project_id=${projectId}`, ctrl.signal)
      .then((res) =>
        setPosts(
          Object.fromEntries(
            res.items.filter((p) => ['pending', 'scheduled', 'due', 'publishing', 'queued'].includes(p.status)).map((p) => [p.clip_id, p]),
          ),
        ),
      )
      .catch(() => undefined)
    return () => ctrl.abort()
  }, [projectId, version, localKey])

  const schedule = async (clipIds: string[] | null) => {
    setSending(true)
    setError(null)
    setScheduleMsg(null)
    try {
      if (clipIds && clipIds.length === 1) {
        const p = await apiPost<ScheduledPost>('/publishing/posts', { clip_id: clipIds[0] })
        setScheduleMsg(
          p.status === 'pending'
            ? `Na agenda para ${p.local_label}. Abra a Agenda e aprove para publicar.`
            : `Agendado no TikTok: ${p.local_label}.`,
        )
      } else {
        const list = await apiPost<ScheduledPost[]>(`/publishing/projects/${projectId}`, { clip_ids: clipIds })
        setScheduleMsg(
          `${list.length} corte(s) na agenda do TikTok${list.length ? `, a partir de ${list[0].local_label}` : ''}.${
            list.some((p) => p.status === 'pending') ? ' Abra a Agenda e aprove para publicar.' : ''
          }`,
        )
      }
      setLocalKey((k) => k + 1)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível agendar.')
    } finally {
      setSending(false)
    }
  }

  useEffect(() => {
    const ctrl = new AbortController()
    apiGet<ClipList>(`/projects/${projectId}/clips`, ctrl.signal)
      .then((res) => {
        setData(res)
        setForm(res.settings)
        setRender(res.render_settings)
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(err instanceof ApiError ? err.message : 'Não foi possível carregar os cortes.')
      })
    return () => ctrl.abort()
  }, [projectId, version, localKey])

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

  const createManual = async () => {
    setSending(true)
    setError(null)
    try {
      await apiPost(`/projects/${projectId}/clips`, {
        start_seconds: Number(manual.start),
        end_seconds: Number(manual.end),
        suggested_title: manual.title || null,
      })
      setManual({ start: '', end: '', title: '' })
      setLocalKey((k) => k + 1)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível criar o corte.')
    } finally {
      setSending(false)
    }
  }

  const rerun = async () => {
    if (!form) return
    const touched = data?.items.some((c) => c.origin === 'manual' || c.captions_edited) ?? false
    if (
      touched &&
      !window.confirm('Escolher de novo substitui todos os cortes, inclusive os manuais e as legendas corrigidas. Continuar?')
    )
      return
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

  const startRender = async (clipIds: string[] | null) => {
    if (!render) return
    setSending(true)
    setError(null)
    try {
      if (clipIds && clipIds.length === 1) await apiPost(`/clips/${clipIds[0]}/render`, render)
      else await apiPost(`/projects/${projectId}/render`, { ...render, clip_ids: clipIds })
      onStarted()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível gerar os vídeos.')
    } finally {
      setSending(false)
    }
  }

  const renderSelect = (key: keyof RenderSettings, options: { value: string; label: string }[], label: string) => (
    <label>
      {label}
      <select
        value={render ? String(render[key]) : ''}
        onChange={(e) => render && setRender({ ...render, [key]: e.target.value })}
        className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100"
      >
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </label>
  )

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
            Mínimo (s){num('min_seconds', 10, 45)}
          </label>
          <label>
            Ideal (s){num('ideal_seconds', 10, 45)}
          </label>
          <label>
            Máximo (s){num('max_seconds', 20, 45)}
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
          <label className="col-span-2 flex items-center gap-2 text-sm text-slate-300 sm:col-span-3 lg:col-span-6">
            <input
              type="checkbox"
              checked={form.auto_render ?? true}
              onChange={(e) => setForm({ ...form, auto_render: e.target.checked })}
              className="h-4 w-4 accent-rose-600"
            />
            Já gerar os vídeos legendados, prontos para postar (cortes de 30 a 45 s)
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

      {render && data && data.items.length > 0 && (
        <div className="space-y-3 rounded-xl border border-rose-500/30 bg-rose-500/5 p-4">
          <div>
            <p className="font-medium text-slate-100">Gerar vídeos prontos para postar</p>
            <p className="text-xs text-slate-400">
              MP4 vertical com legenda gravada, volume ajustado e área segura para os botões do TikTok, Reels e
              Shorts. Roda no seu computador (cerca de metade da duração do corte).
            </p>
          </div>
          <div className="grid grid-cols-1 gap-3 text-xs text-slate-400 sm:grid-cols-3">
            {renderSelect('caption_style', data.render_options.caption_styles, 'Legenda')}
            {renderSelect('framing', data.render_options.framings, 'Enquadramento')}
            {renderSelect('aspect_ratio', data.render_options.aspect_ratios, 'Proporção')}
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={render.normalize_audio}
              onChange={(e) => setRender({ ...render, normalize_audio: e.target.checked })}
              className="accent-rose-500"
            />
            Ajustar o volume para o padrão das redes sociais
          </label>
          {data.cover_settings && (
            <CoverProjectSettings
              settings={data.cover_settings}
              projectId={projectId}
              disabled={busy || sending}
              onChanged={() => setLocalKey((k) => k + 1)}
            />
          )}
          <button
            type="button"
            disabled={busy || sending}
            onClick={() => void startRender(null)}
            className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-semibold text-white hover:bg-rose-500 disabled:opacity-50"
          >
            Gerar vídeos de todos os cortes ({data.items.length})
          </button>
          {data.items.some((c) => c.has_video && !posts[c.id]) && (
            <button
              type="button"
              disabled={busy || sending}
              onClick={() => void schedule(null)}
              className="ml-2 rounded-lg bg-slate-100 px-4 py-2 text-sm font-semibold text-slate-900 hover:bg-white disabled:opacity-50"
            >
              ♪ Agendar todos no TikTok
            </button>
          )}
          {scheduleMsg && (
            <p className="text-xs text-emerald-300">
              {scheduleMsg}{' '}
              <Link to="/agenda" className="underline hover:text-emerald-200">
                Ver agenda
              </Link>
            </p>
          )}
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
          <ClipCard
            key={c.id}
            clip={c}
            labels={data.signal_labels}
            onPlay={play}
            playing={playing === c.id}
            onRender={(clip) => void startRender([clip.id])}
            renderDisabled={busy || sending}
            videoRef={videoRef}
            onChanged={() => setLocalKey((k) => k + 1)}
            post={posts[c.id]}
            onSchedule={(clip) => void schedule([clip.id])}
            coverSettings={data.cover_settings}
          />
        ))}
      </div>
      {data && (
        <details className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 text-sm">
          <summary className="cursor-pointer font-medium text-slate-300">+ Criar corte manual</summary>
          <p className="mt-2 text-xs text-slate-500">
            Escolha o trecho em segundos (ou toque o vídeo e use a posição do player). Os limites se encaixam nas
            palavras automaticamente.
          </p>
          <div className="mt-3 flex flex-wrap items-end gap-2 text-xs text-slate-400">
            {(['start', 'end'] as const).map((k) => (
              <label key={k}>
                {k === 'start' ? 'Início (s)' : 'Fim (s)'}
                <div className="mt-1 flex gap-1">
                  <input
                    type="number"
                    step={0.1}
                    min={0}
                    value={manual[k]}
                    onChange={(e) => setManual({ ...manual, [k]: e.target.value })}
                    className="w-24 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-sm text-slate-100"
                  />
                  <button
                    type="button"
                    onClick={() => {
                      const t = videoRef.current?.currentTime
                      if (t !== undefined) setManual({ ...manual, [k]: t.toFixed(1) })
                    }}
                    className="rounded-md bg-slate-800 px-2 py-1 hover:bg-slate-700"
                  >
                    Player
                  </button>
                </div>
              </label>
            ))}
            <label className="min-w-48 flex-1">
              Título (opcional)
              <input
                value={manual.title}
                maxLength={200}
                onChange={(e) => setManual({ ...manual, title: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-sm text-slate-100"
              />
            </label>
            <button
              type="button"
              disabled={busy || sending || !manual.start || !manual.end}
              onClick={() => void createManual()}
              className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-500 disabled:opacity-50"
            >
              Criar corte
            </button>
          </div>
        </details>
      )}

      <p className="text-xs text-slate-500">
        O score é um ranking interno deste vídeo (não é chance de viralizar). A seleção usa só a fala transcrita.
      </p>
    </section>
  )
}
