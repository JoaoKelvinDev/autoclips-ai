import { useEffect, useState } from 'react'
import { ApiError, apiGet } from '../services/api'
import type { ReadyResponse } from '../types/health'

const LABELS: Record<string, string> = {
  database: 'Banco de dados',
  storage: 'Armazenamento local',
  job_queue: 'Fila de jobs',
  ffmpeg: 'FFmpeg',
  ffprobe: 'ffprobe',
}

const STATUS_STYLE = {
  ok: { text: 'Operacional', cls: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30' },
  degraded: { text: 'Degradado', cls: 'bg-amber-500/15 text-amber-300 border-amber-500/30' },
  error: { text: 'Com falha', cls: 'bg-rose-500/15 text-rose-300 border-rose-500/30' },
} as const

export function StatusPage() {
  const [data, setData] = useState<ReadyResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [checkedAt, setCheckedAt] = useState<Date | null>(null)

  const [reloadKey, setReloadKey] = useState(0)

  useEffect(() => {
    const ctrl = new AbortController()
    apiGet<ReadyResponse>('/health/ready', ctrl.signal)
      .then((res) => {
        setData(res)
        setError(null)
        setCheckedAt(new Date())
        setLoading(false)
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setData(null)
        setError(err instanceof ApiError ? err.message : 'Erro inesperado.')
        setLoading(false)
      })
    return () => ctrl.abort()
  }, [reloadKey])

  const refresh = () => {
    setLoading(true)
    setReloadKey((k) => k + 1)
  }

  return (
    <section className="max-w-3xl">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Status do sistema</h1>
          <p className="mt-1 text-sm text-slate-400">
            Verificação real da API, banco, armazenamento, fila e dependências nativas.
          </p>
        </div>
        <button
          type="button"
          onClick={refresh}
          disabled={loading}
          className="rounded-lg bg-slate-800 px-4 py-2 text-sm font-medium hover:bg-slate-700 disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-rose-400"
        >
          {loading ? 'Verificando…' : 'Verificar novamente'}
        </button>
      </div>

      {error && (
        <div role="alert" className="mt-6 rounded-xl border border-rose-500/30 bg-rose-500/5 p-4 text-sm text-rose-200">
          {error}
        </div>
      )}

      {data && (
        <div className="mt-6 space-y-4">
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <span className={`rounded-full border px-3 py-1 font-medium ${STATUS_STYLE[data.status].cls}`}>
              {STATUS_STYLE[data.status].text}
            </span>
            <span className="text-slate-400">Ambiente: {data.environment}</span>
            <span className="text-slate-400">Banco: {data.database}</span>
            <span className="text-slate-400">Fila: {data.job_backend}</span>
            <span className="text-slate-400">
              Geração paga: {data.paid_generation_enabled ? 'habilitada' : 'desligada (modo gratuito)'}
            </span>
          </div>
          <ul className="divide-y divide-slate-800 overflow-hidden rounded-xl border border-slate-800">
            {data.checks.map((c) => (
              <li key={c.name} className="flex items-center justify-between gap-4 bg-slate-900/40 px-4 py-3">
                <div>
                  <p className="font-medium">
                    {LABELS[c.name] ?? c.name}
                    {!c.required && <span className="ml-2 text-xs text-slate-500">(necessário para vídeos)</span>}
                  </p>
                  <p className="text-sm text-slate-400">{c.detail}</p>
                </div>
                <span
                  className={`shrink-0 text-sm font-medium ${c.ok ? 'text-emerald-300' : 'text-rose-300'}`}
                  aria-label={c.ok ? 'ok' : 'falha'}
                >
                  {c.ok ? '● ok' : '● falha'}
                </span>
              </li>
            ))}
          </ul>
          {checkedAt && (
            <p className="text-xs text-slate-500">Última verificação: {checkedAt.toLocaleTimeString('pt-BR')}</p>
          )}
        </div>
      )}
    </section>
  )
}
