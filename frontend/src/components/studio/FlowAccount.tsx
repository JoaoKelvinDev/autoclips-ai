import { useEffect, useState } from 'react'
import { ApiError, apiGet, apiPost } from '../../services/api'
import type { FlowStatus } from '../../types/studio'

/** Conta do Google Flow: a pessoa entra na janela do próprio Google; o app só vê se está conectada e os créditos. */
export function FlowAccount({ working = false }: { working?: boolean }) {
  const [flow, setFlow] = useState<FlowStatus | null>(null)
  const [error, setError] = useState<string | null>(null)
  const waiting = !!flow?.busy

  useEffect(() => {
    const read = () => apiGet<FlowStatus>('/studio/flow').then(setFlow).catch(() => undefined)
    void read()
    if (!waiting) return
    const t = window.setInterval(read, 2500)
    return () => window.clearInterval(t)
  }, [waiting, working])

  if (!flow) return null
  const connect = () => {
    setError(null)
    apiPost<FlowStatus>('/studio/flow/connect', {})
      .then(setFlow)
      .catch((err: unknown) => setError(err instanceof ApiError ? err.message : 'Não foi possível abrir o Flow.'))
  }
  const problem = error ?? flow.error
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-slate-800 bg-slate-950/40 px-3 py-2 text-xs">
      <span className="font-medium text-slate-200">Google Flow</span>
      {!flow.available ? (
        <span className="text-amber-300">precisa do Microsoft Edge instalado neste computador.</span>
      ) : waiting ? (
        <span aria-live="polite" className="text-slate-400">
          {!flow.signing_in ? 'o robô está trabalhando na janela do Flow.' : 'janela aberta: entre na sua conta do Google nela. Ela fecha sozinha.'}
        </span>
      ) : (
        <>
          <span className={flow.connected ? 'text-emerald-300' : 'text-amber-300'}>
            {flow.connected ? 'conectado' : 'não conectado'}
            {flow.connected && flow.credits !== null && ` · ${flow.credits} créditos`}
          </span>
          <button type="button" disabled={working} onClick={connect} className="text-slate-300 underline hover:text-white disabled:opacity-50">
            {flow.connected ? 'Atualizar créditos' : 'Conectar o Google Flow'}
          </button>
        </>
      )}
      {problem && !waiting && (
        <p role="alert" className="basis-full text-rose-300">
          {problem}
        </p>
      )}
    </div>
  )
}
