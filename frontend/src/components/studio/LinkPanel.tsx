import { useState } from 'react'
import type { LinkState } from '../../types/studio'

const MODES = { retell: 'Recontar o vídeo', inspired: 'História inspirada' } as const

function fmtDuration(s: number | null): string {
  if (!s) return ''
  const m = Math.floor(s / 60)
  return m ? `${m} min ${Math.round(s % 60)} s` : `${Math.round(s)} s`
}

/** Link de vídeo → história (Fase H-2): progresso da análise, origem e "refazer" com outro modo. */
export function LinkPanel({
  link,
  hasStory,
  busy,
  onStart,
  onCancel,
}: {
  link: LinkState
  hasStory: boolean
  busy: boolean
  onStart: (mode: 'retell' | 'inspired') => void
  onCancel: () => void
}) {
  const [mode, setMode] = useState<'retell' | 'inspired'>(link.mode)
  const active = link.status === 'queued' || link.status === 'running'
  const origin = [link.source_title, link.source_channel].filter(Boolean).join(' · ')

  return (
    <section className="rounded-xl border border-slate-800 bg-slate-900/40 p-4" aria-labelledby="link-title">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id="link-title" className="font-medium">
          Vídeo de origem
        </h2>
        <span className="text-xs text-slate-400">{MODES[link.mode]}</span>
      </div>
      <p className="mt-1 truncate text-sm text-slate-300" title={link.url ?? ''}>
        {origin || link.url}
        {link.source_duration ? <span className="text-slate-500"> · {fmtDuration(link.source_duration)}</span> : null}
      </p>

      {active ? (
        <div aria-live="polite" className="mt-3 space-y-2">
          <div className="h-2 overflow-hidden rounded-full bg-slate-800">
            <div className="h-full bg-rose-500 transition-all" style={{ width: `${Math.max(3, link.progress)}%` }} />
          </div>
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>
              {link.message ?? 'Processando'} · {link.progress.toFixed(0)}%
            </span>
            <button type="button" onClick={onCancel} disabled={busy} className="text-rose-300 hover:underline">
              Cancelar
            </button>
          </div>
        </div>
      ) : (
        <>
          {link.status === 'failed' && (
            <p role="alert" className="mt-3 text-sm text-rose-300">
              Não deu certo: {link.error ?? 'erro desconhecido.'}
            </p>
          )}
          {link.status === 'cancelled' && <p className="mt-3 text-sm text-amber-300">Análise cancelada.</p>}
          {link.summary && (
            <details className="mt-3 text-sm text-slate-300">
              <summary className="cursor-pointer text-slate-400">O que a IA entendeu do vídeo</summary>
              <p className="mt-2">{link.summary}</p>
            </details>
          )}
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <select
              value={mode}
              onChange={(e) => setMode(e.target.value as 'retell' | 'inspired')}
              aria-label="Como usar o vídeo"
              className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm"
            >
              <option value="retell">{MODES.retell}</option>
              <option value="inspired">{MODES.inspired}</option>
            </select>
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                if (!hasStory || window.confirm('Escrever a história de novo? As falas atuais serão trocadas.')) onStart(mode)
              }}
              className="rounded-lg bg-rose-600 px-3 py-1.5 text-sm font-semibold hover:bg-rose-500 disabled:opacity-50"
            >
              {hasStory || link.status !== 'idle' ? 'Analisar de novo' : 'Analisar o vídeo'}
            </button>
          </div>
        </>
      )}
    </section>
  )
}
