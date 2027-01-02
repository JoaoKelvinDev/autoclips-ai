import { useEffect, useState } from 'react'
import { ApiError, apiGet, apiPost, apiSend } from '../../services/api'
import type { BufferView } from '../../types/publishing'

const btn = 'rounded-lg px-3 py-1.5 text-xs font-medium disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-rose-400'
const link = 'underline hover:text-slate-200'

/** Buffer: publica no TikTok, no horário, os vídeos que você aprovou (mesmo com o PC desligado). */
export function BufferPanel({ onChanged }: { onChanged: (v: BufferView) => void }) {
  const [view, setView] = useState<BufferView | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    apiGet<BufferView>('/publishing/buffer')
      .then((res) => {
        setView(res)
        onChanged(res)
      })
      .catch(() => undefined)
  }, [onChanged])

  const act = async (fn: () => Promise<BufferView>) => {
    setBusy(true)
    setError(null)
    try {
      const res = await fn()
      setView(res)
      onChanged(res)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível falar com o Buffer.')
    } finally {
      setBusy(false)
    }
  }
  // trocar o canal muda o perfil onde a conta publica: confirma, para não misturar as contas sem querer
  const pickChannel = (accountId: string, name: string, channelId: string) => {
    const to = view?.channels.find((c) => c.id === channelId)
    const same = (x: string) => x.toLowerCase().replace(/[^a-z0-9]/g, '')
    const own = view?.channels.find((c) => same(c.name) === same(name))
    if (to && own && own.id !== to.id) {
      const ok = window.confirm(
        `Os vídeos de ${name} vão passar a sair no perfil ${to.name}, e não em ${own.name}. Quer mesmo trocar?`,
      )
      if (!ok) return
    }
    void save({
      channel_map: Object.fromEntries(
        (view?.accounts ?? []).map((x) => [x.id, x.id === accountId ? channelId : (x.channel_id ?? '')]),
      ),
    })
  }
  const check = () => act(() => apiPost<BufferView>('/publishing/buffer/check', {}))
  const save = (body: object) => act(() => apiSend<BufferView>('PUT', '/publishing/buffer', body))

  if (!view) return null
  const alert = error ?? view.last_error
  const problem = alert && (
    <p role="alert" className="text-xs text-rose-300">
      {alert}
    </p>
  )

  if (!view.connected) {
    return (
      <details open={Boolean(alert)} className="rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-3 text-xs text-slate-400">
        <summary className="cursor-pointer text-sm font-medium text-slate-100">
          Publicar sozinho no TikTok pelo Buffer (grátis)
        </summary>
        <div className="mt-3 space-y-3">
          <ol className="list-decimal space-y-1 pl-5">
            <li>
              Crie uma conta grátis em{' '}
              <a href="https://buffer.com" target="_blank" rel="noreferrer" className={link}>
                buffer.com
              </a>{' '}
              e conecte o seu TikTok por lá.
            </li>
            <li>
              Em{' '}
              <a href="https://publish.buffer.com/settings/api" target="_blank" rel="noreferrer" className={link}>
                Settings → API
              </a>
              , crie uma chave com permissão para posts e arquivos (assets), leitura e escrita.
            </li>
            <li>
              Cole a chave no arquivo <b>.env</b> do projeto, na linha{' '}
              <code className="rounded bg-slate-950 px-1 text-slate-200">BUFFER_API_KEY=</code>, salve e clique abaixo.
            </li>
          </ol>
          <button type="button" disabled={busy} onClick={() => void check()} className={`${btn} bg-rose-600 text-white hover:bg-rose-500`}>
            {busy ? 'Verificando…' : 'Verificar conexão'}
          </button>
          {problem}
        </div>
      </details>
    )
  }

  const missing = view.accounts.filter((a) => !a.channel_id)
  // só pergunta qual canal usar quando existe dúvida
  const choose = view.channels.length > 1 || view.accounts.length > 1
  return (
    <div
      className={`space-y-2 rounded-xl border px-4 py-3 text-sm ${
        view.active ? 'border-emerald-500/30 bg-emerald-500/5' : 'border-slate-800 bg-slate-900/60'
      }`}
    >
      <div className="flex flex-wrap items-center gap-3">
        <span className={view.active ? 'text-emerald-300' : 'text-slate-300'}>
          ● Buffer {view.active ? 'conectado' : view.enabled ? 'sem canal do TikTok' : 'desligado'}
        </span>
        <span className="w-full text-xs text-slate-400 sm:w-auto sm:min-w-0 sm:flex-1">
          {view.active
            ? 'O vídeo que você aprova sai público no horário, mesmo com o PC desligado.'
            : view.enabled
              ? 'Conecte o seu TikTok no site do Buffer e verifique de novo.'
              : 'Os vídeos seguem pela conexão direta com o TikTok. O que já está no Buffer continua agendado lá.'}
        </span>
        <button type="button" disabled={busy} onClick={() => void check()} className={`${btn} bg-slate-800 text-slate-300 hover:bg-slate-700`}>
          {busy ? 'Verificando…' : 'Verificar de novo'}
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => void save({ enabled: !view.enabled })}
          className={`${btn} bg-slate-800 text-slate-300 hover:bg-slate-700`}
        >
          {view.enabled ? 'Desligar' : 'Ligar'}
        </button>
      </div>
      {view.channels
        .filter((c) => c.disconnected || c.locked || c.paused)
        .map((c) => (
          <p key={c.id} className="text-xs text-amber-300">
            {c.name}:{' '}
            {c.disconnected
              ? 'desconectado no Buffer; conecte de novo por lá.'
              : c.locked
                ? 'bloqueado pelo limite do plano do Buffer.'
                : 'fila pausada no Buffer; retome por lá.'}
          </p>
        ))}
      {view.enabled && view.channels.length > 0 && (choose || missing.length > 0) && (
        <div className="grid gap-2 sm:grid-cols-2">
          {view.accounts.map((a) => (
            <label key={a.id} className="text-xs text-slate-400">
              {a.name} publica pelo canal
              <select
                value={a.channel_id ?? ''}
                disabled={busy}
                onChange={(e) => pickChannel(a.id, a.name, e.target.value)}
                className="mt-1 block w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100"
              >
                <option value="">Escolha o canal…</option>
                {view.channels.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
          ))}
        </div>
      )}
      {view.enabled && view.own_accounts.length > 0 && (
        <p className="text-xs text-slate-400">
          Só pelo Buffer: <b className="font-medium text-slate-300">{view.own_accounts.map((a) => a.name).join(', ')}</b>. Cada
          perfil tem a própria fila e os próprios horários.
        </p>
      )}
      {view.active && !choose && (
        <p className="text-[11px] text-slate-500">
          Perfil: <b className="font-medium text-slate-300">{view.channels[0]?.name}</b> · até {view.limit} vídeos na fila do
          Buffer; os outros esperam aqui.
        </p>
      )}
      {problem}
    </div>
  )
}

/** Marcações que o TikTok pede e o Buffer aceita. */
export function BufferOptions({
  options,
  onChange,
}: {
  options: { ai_generated?: boolean; brand_organic?: boolean; brand_content?: boolean }
  onChange: (patch: { ai_generated?: boolean; brand_organic?: boolean; brand_content?: boolean }) => void
}) {
  return (
    <fieldset className="space-y-1 rounded-lg border border-slate-800 bg-slate-950/40 p-3">
      <legend className="px-1">Avisos no post do TikTok</legend>
      {(
        [
          ['ai_generated', 'Feito com IA'],
          ['brand_organic', 'Divulga a minha marca ou negócio'],
          ['brand_content', 'Parceria paga com outra marca'],
        ] as const
      ).map(([k, label]) => (
        <label key={k} className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={Boolean(options[k])}
            onChange={(e) => onChange({ [k]: e.target.checked })}
            className="accent-rose-600"
          />
          {label}
        </label>
      ))}
    </fieldset>
  )
}
