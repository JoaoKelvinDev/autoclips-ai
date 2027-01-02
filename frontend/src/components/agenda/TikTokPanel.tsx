import { useCallback, useEffect, useState } from 'react'
import { ApiError, apiGet, apiPost } from '../../services/api'
import type { TikTokAccount, TikTokAccountSummary } from '../../types/publishing'
import { btn } from './ui'

/** Contas do TikTok com login neste app. */
export function TikTokPanel({
  onChanged,
  onAccounts,
  viaBuffer,
}: {
  onChanged: () => void
  onAccounts: (a: TikTokAccountSummary[]) => void
  viaBuffer: boolean
}) {
  const [acc, setAcc] = useState<TikTokAccount | null>(null)
  const [error, setError] = useState<string | null>(null)
  // login em andamento na outra aba: guarda como estava, para saber quando terminou
  const [waiting, setWaiting] = useState<string | null>(null)

  const snapshot = (res: TikTokAccount) =>
    res.accounts.map((a) => `${a.id}:${a.missing_scopes.join(',')}:${a.connected_at}`).join('|')

  const load = useCallback(
    () =>
      apiGet<TikTokAccount>('/publishing/tiktok')
        .then((res) => {
          setAcc(res)
          onAccounts(res.accounts)
          return res
        })
        .catch((err: unknown) => {
          setError(err instanceof ApiError ? err.message : 'Não foi possível ver a conta do TikTok.')
          return null
        }),
    [onAccounts],
  )

  useEffect(() => {
    void load()
  }, [load])

  // Enquanto o login acontece na outra aba, confere a cada 3 s se uma conta entrou ou foi renovada.
  useEffect(() => {
    if (waiting === null) return
    const timer = window.setInterval(() => {
      void load().then((res) => {
        if (res && snapshot(res) !== waiting) {
          setWaiting(null)
          onChanged()
        }
      })
    }, 3000)
    return () => window.clearInterval(timer)
  }, [waiting, load, onChanged])

  const connect = async (add: boolean) => {
    setError(null)
    try {
      const { url } = await apiPost<{ url: string }>(`/publishing/tiktok/connect${add ? '?add=true' : ''}`, {})
      window.open(url, '_blank', 'noopener')
      setWaiting(acc ? snapshot(acc) : '')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível iniciar o login.')
    }
  }

  const act = async (path: string, confirmText?: string) => {
    if (confirmText && !window.confirm(confirmText)) return
    setError(null)
    try {
      const res = await apiPost<TikTokAccount>(path, {})
      setAcc(res)
      onAccounts(res.accounts)
      onChanged()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível salvar.')
    }
  }

  if (!acc) return error ? <p className="text-sm text-rose-300">{error}</p> : null

  if (acc.accounts.length > 0) {
    const many = acc.accounts.length > 1
    return (
      <div className="space-y-2 rounded-xl border border-emerald-500/30 bg-emerald-500/5 px-4 py-3 text-sm">
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-emerald-300">● TikTok conectado {many ? `(${acc.accounts.length} contas)` : ''}</span>
          <span className="text-xs text-slate-400">
            {viaBuffer
              ? 'Os vídeos aprovados saem pelo Buffer. Esta conexão fica de reserva, para enviar rascunhos.'
              : acc.mode === 'direct'
              ? acc.audited
                ? 'Na hora marcada o vídeo é publicado direto no perfil, com a legenda.'
                : 'Na hora marcada o vídeo chega na caixa de entrada do seu app TikTok: toque em Publicar e escolha “Todos”. A conta pode ser pública. Para sair publicado sozinho, conecte o Buffer abaixo.'
              : 'Na hora marcada o vídeo chega como rascunho no TikTok; você cola a legenda e publica.'}
          </span>
          <button
            type="button"
            onClick={() => void connect(true)}
            className={`${btn} ml-auto bg-rose-600 text-white hover:bg-rose-500`}
            title="O TikTok vai perguntar qual conta usar: entre com a outra conta"
          >
            + Adicionar conta
          </button>
        </div>
        <ul className="divide-y divide-emerald-500/10">
          {acc.accounts.map((a) => (
            <li key={a.id} className="flex flex-wrap items-center gap-3 py-2">
              {a.avatar_url ? (
                <img src={a.avatar_url} alt="" className="h-8 w-8 rounded-full" referrerPolicy="no-referrer" onError={(e) => { e.currentTarget.style.visibility = 'hidden' }} />
              ) : (
                <span className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-800 text-xs">♪</span>
              )}
              <span className="font-medium text-slate-100">{a.display_name ?? 'Conta do TikTok'}</span>
              {many &&
                (a.is_default ? (
                  <span className="rounded-full border border-emerald-500/40 px-2 py-0.5 text-[11px] text-emerald-300">
                    padrão
                  </span>
                ) : (
                  <button
                    type="button"
                    onClick={() => void act(`/publishing/tiktok/accounts/${encodeURIComponent(a.id)}/default`)}
                    className={`${btn} bg-slate-800 text-slate-300 hover:bg-slate-700`}
                  >
                    Tornar padrão
                  </button>
                ))}
              <span className="text-xs text-slate-400">{a.mode === 'direct' && !viaBuffer ? 'post direto' : 'rascunho'}</span>
              {a.last_error && <span className="text-xs text-rose-300">{a.last_error}</span>}
              {a.missing_scopes.includes('video.publish') && (
                <button type="button" onClick={() => void connect(true)} className={`${btn} bg-amber-500 text-slate-900 hover:bg-amber-400`}>
                  Reconectar (liberar post direto)
                </button>
              )}
              <button
                type="button"
                onClick={() =>
                  void act(
                    `/publishing/tiktok/disconnect?account=${encodeURIComponent(a.id)}`,
                    `Desconectar ${a.display_name ?? 'esta conta'}? Os posts agendados nela ficam esperando você escolher outra conta.`,
                  )
                }
                className={`${btn} ml-auto bg-slate-800 text-slate-300 hover:bg-slate-700`}
              >
                Desconectar
              </button>
            </li>
          ))}
        </ul>
        {many && (
          <p className="text-[11px] text-slate-500">
            Novos posts vão para a conta padrão. Em cada post dá para trocar a conta (Editar) ou agendar o mesmo corte
            também em outra conta; cada conta tem a própria fila de horários.
          </p>
        )}
        {waiting !== null && (
          <p className="text-xs text-sky-300">
            Aguardando você autorizar na aba do TikTok… Para adicionar outra conta, troque de conta na tela de login do
            TikTok.
          </p>
        )}
        {error && (
          <p role="alert" className="text-xs text-rose-300">
            {error}
          </p>
        )}
      </div>
    )
  }

  return (
    <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-xs text-slate-400">
      <p className="text-sm font-medium text-slate-100">Conectar o TikTok (post automático)</p>
      {!acc.configured ? (
        <p className="text-amber-300">Faltam as chaves do app no arquivo .env (TIKTOK_CLIENT_KEY e TIKTOK_CLIENT_SECRET).</p>
      ) : (
        <>
          <p>
            Antes do primeiro login, confira no portal developers.tiktok.com (no seu app): plataforma <b>Desktop</b>,
            produtos <b>Login Kit</b> e <b>Content Posting API</b> (com <b>Direct Post</b> ligado), escopos{' '}
            <b>user.info.basic</b>, <b>video.upload</b> e <b>video.publish</b>, e este endereço de retorno no Login Kit:
          </p>
          <code className="block rounded bg-slate-950 px-2 py-1 text-slate-200 select-all">{acc.redirect_uri}</code>
          <div className="flex items-center gap-3">
            <button type="button" onClick={() => void connect(false)} className={`${btn} bg-rose-600 text-white hover:bg-rose-500`}>
              Conectar minha conta do TikTok
            </button>
            {waiting !== null && <span className="text-sky-300">Aguardando você autorizar na aba do TikTok…</span>}
          </div>
        </>
      )}
      {error && (
        <p role="alert" className="text-rose-300">
          {error}
        </p>
      )}
    </div>
  )
}
