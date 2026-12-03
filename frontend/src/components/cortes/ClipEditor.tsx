import { useEffect, useState } from 'react'
import type { RefObject } from 'react'
import { ApiError, apiGet, request } from '../../services/api'
import type { ClipView } from '../../types/projects'

interface Block {
  start: number
  end: number
  text: string
}

const REVIEW_FIELDS: [string, string][] = [
  ['useful', 'Útil / interessante'],
  ['standalone', 'Faz sentido sozinho'],
  ['complete', 'Ideia completa'],
  ['caption_quality', 'Legenda correta'],
  ['framing_quality', 'Enquadramento bom'],
]

function fmt(t: number): string {
  const m = Math.floor(t / 60)
  const s = t - m * 60
  return `${m}:${s.toFixed(1).padStart(4, '0')}`
}

interface Props {
  clip: ClipView
  videoRef: RefObject<HTMLVideoElement | null>
  onSaved: () => void
}

export function ClipEditor({ clip, videoRef, onSaved }: Props) {
  const [start, setStart] = useState(clip.start_seconds)
  const [end, setEnd] = useState(clip.end_seconds)
  const [title, setTitle] = useState(clip.suggested_title)
  const [blocks, setBlocks] = useState<Block[] | null>(null)
  const [review, setReview] = useState<Record<string, boolean | null>>(
    Object.fromEntries(REVIEW_FIELDS.map(([k]) => [k, (clip.review?.[k] as boolean | null | undefined) ?? null])),
  )
  const [note, setNote] = useState(String(clip.review?.note ?? ''))
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)

  useEffect(() => {
    const ctrl = new AbortController()
    apiGet<{ blocks: Block[] }>(`/clips/${clip.id}/captions`, ctrl.signal)
      .then((r) => setBlocks(r.blocks))
      .catch(() => setBlocks([]))
    return () => ctrl.abort()
  }, [clip.id, clip.rendered_at, clip.end_seconds, clip.start_seconds, clip.captions_edited])

  const run = async (fn: () => Promise<unknown>, ok: string) => {
    setBusy(true)
    setMsg(null)
    try {
      await fn()
      setMsg({ ok: true, text: ok })
      onSaved()
    } catch (err) {
      setMsg({ ok: false, text: err instanceof ApiError ? err.message : 'Não foi possível salvar.' })
    } finally {
      setBusy(false)
    }
  }

  const here = () => videoRef.current?.currentTime ?? null
  const preview = () => {
    const v = videoRef.current
    if (!v) return
    v.currentTime = start
    const stop = () => {
      if (v.currentTime >= end) {
        v.pause()
        v.removeEventListener('timeupdate', stop)
      }
    }
    v.addEventListener('timeupdate', stop)
    v.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
    void v.play().catch(() => v.removeEventListener('timeupdate', stop))
  }

  const nudge = (which: 'start' | 'end', delta: number) =>
    which === 'start' ? setStart((s) => Math.max(0, +(s + delta).toFixed(2))) : setEnd((e) => +(e + delta).toFixed(2))

  const input =
    'w-24 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-sm tabular-nums text-slate-100'
  const small = 'rounded-md bg-slate-800 px-2 py-1 text-xs hover:bg-slate-700'

  return (
    <div className="mt-4 space-y-5 rounded-xl border border-slate-700 bg-slate-950/60 p-4 text-sm">
      <section>
        <p className="font-medium text-slate-200">Início e fim</p>
        <p className="text-xs text-slate-500">
          Os limites se encaixam automaticamente nas palavras (nunca cortam uma palavra no meio).
        </p>
        <div className="mt-3 grid gap-3 sm:grid-cols-2">
          {(
            [
              ['start', 'Início', start, setStart],
              ['end', 'Fim', end, setEnd],
            ] as const
          ).map(([key, label, value, set]) => (
            <div key={key}>
              <label className="text-xs text-slate-400">
                {label} ({fmt(value)})
                <div className="mt-1 flex flex-wrap items-center gap-1">
                  <button type="button" className={small} onClick={() => nudge(key, -0.5)}>
                    −0,5s
                  </button>
                  <input
                    type="number"
                    step={0.1}
                    min={0}
                    value={value}
                    onChange={(e) => set(Number(e.target.value))}
                    className={input}
                  />
                  <button type="button" className={small} onClick={() => nudge(key, 0.5)}>
                    +0,5s
                  </button>
                  <button
                    type="button"
                    className={small}
                    onClick={() => {
                      const t = here()
                      if (t !== null) set(+t.toFixed(2))
                    }}
                  >
                    Usar posição do player
                  </button>
                </div>
              </label>
            </div>
          ))}
        </div>
        <label className="mt-3 block text-xs text-slate-400">
          Título
          <input
            value={title}
            maxLength={200}
            onChange={(e) => setTitle(e.target.value)}
            className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100"
          />
        </label>
        <div className="mt-3 flex flex-wrap gap-2">
          <button type="button" className={small} onClick={preview}>
            ▶ Ouvir novo trecho
          </button>
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              void run(
                () =>
                  request(`/clips/${clip.id}`, {
                    method: 'PATCH',
                    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
                    body: JSON.stringify({ start_seconds: start, end_seconds: end, suggested_title: title }),
                  }),
                'Limites e título salvos.',
              )
            }
            className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-500 disabled:opacity-50"
          >
            Salvar início, fim e título
          </button>
        </div>
      </section>

      <section>
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <p className="font-medium text-slate-200">Legenda</p>
          {clip.captions_edited && (
            <button
              type="button"
              disabled={busy}
              className="text-xs text-slate-400 hover:text-white"
              onClick={() => {
                if (window.confirm('Descartar suas correções e voltar ao texto da transcrição?')) {
                  void run(
                    () => request(`/clips/${clip.id}/captions`, { method: 'DELETE', headers: { Accept: 'application/json' } }),
                    'Correções descartadas.',
                  )
                }
              }}
            >
              Desfazer correções
            </button>
          )}
        </div>
        <p className="text-xs text-slate-500">
          Corrija palavras e pontuação. Apagar o texto de um bloco deixa aquele trecho sem legenda.
        </p>
        {!blocks && <p className="mt-2 text-xs text-slate-400">Carregando…</p>}
        {blocks && (
          <ol className="mt-2 max-h-72 space-y-1.5 overflow-y-auto pr-1">
            {blocks.map((b, i) => (
              <li key={`${b.start}-${i}`} className="flex items-center gap-2">
                <span className="w-24 shrink-0 font-mono text-[11px] text-slate-500 tabular-nums">
                  {fmt(b.start)}–{fmt(b.end)}
                </span>
                <input
                  value={b.text}
                  maxLength={300}
                  onChange={(e) => setBlocks(blocks.map((x, j) => (j === i ? { ...x, text: e.target.value } : x)))}
                  className="min-w-0 flex-1 rounded-md border border-slate-800 bg-slate-900 px-2 py-1 text-sm text-slate-100"
                />
              </li>
            ))}
          </ol>
        )}
        <button
          type="button"
          disabled={busy || !blocks}
          onClick={() =>
            void run(
              () =>
                request(`/clips/${clip.id}/captions`, {
                  method: 'PUT',
                  headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
                  body: JSON.stringify({ blocks }),
                }),
              'Legenda salva. Gere o vídeo de novo para aplicar.',
            )
          }
          className="mt-2 rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-500 disabled:opacity-50"
        >
          Salvar legenda
        </button>
      </section>

      <section>
        <p className="font-medium text-slate-200">Avaliação (ajuda a calibrar a seleção)</p>
        <div className="mt-2 flex flex-wrap gap-2">
          {REVIEW_FIELDS.map(([key, label]) => {
            const v = review[key]
            return (
              <button
                key={key}
                type="button"
                onClick={() => setReview({ ...review, [key]: v === true ? false : v === false ? null : true })}
                className={`rounded-full border px-3 py-1 text-xs ${
                  v === true
                    ? 'border-emerald-500/50 bg-emerald-500/10 text-emerald-300'
                    : v === false
                      ? 'border-rose-500/50 bg-rose-500/10 text-rose-300'
                      : 'border-slate-700 text-slate-400'
                }`}
                title="Clique para alternar: sim → não → sem resposta"
              >
                {v === true ? '✓' : v === false ? '✗' : '·'} {label}
              </button>
            )
          })}
        </div>
        <input
          value={note}
          maxLength={500}
          onChange={(e) => setNote(e.target.value)}
          placeholder="Observação (opcional)"
          className="mt-2 w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100"
        />
        <button
          type="button"
          disabled={busy}
          onClick={() =>
            void run(
              () =>
                request(`/clips/${clip.id}/review`, {
                  method: 'PUT',
                  headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
                  body: JSON.stringify({ ...review, note }),
                }),
              'Avaliação salva.',
            )
          }
          className="mt-2 rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium hover:bg-slate-700 disabled:opacity-50"
        >
          Salvar avaliação
        </button>
      </section>

      <section className="flex items-center justify-between border-t border-slate-800 pt-3">
        <button
          type="button"
          disabled={busy}
          onClick={() => {
            if (window.confirm('Excluir este corte e os arquivos gerados dele?')) {
              void run(
                () => request(`/clips/${clip.id}`, { method: 'DELETE', headers: { Accept: 'application/json' } }),
                'Corte excluído.',
              )
            }
          }}
          className="text-xs text-slate-400 hover:text-rose-300"
        >
          Excluir corte
        </button>
        {msg && (
          <p role={msg.ok ? 'status' : 'alert'} className={`text-xs ${msg.ok ? 'text-emerald-300' : 'text-rose-300'}`}>
            {msg.text}
          </p>
        )}
      </section>
    </div>
  )
}
