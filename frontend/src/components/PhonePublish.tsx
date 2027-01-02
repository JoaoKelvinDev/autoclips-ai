import { useEffect, useState } from 'react'
import { apiGet } from '../services/api'

/** Fase M: QR code ao lado de cada vídeo pronto. Lido pelo celular, abre a página do vídeo (pelo túnel
 * HTTPS) com um botão por conta do TikTok/perfil do Kwai, que abre o app já no editor com o vídeo. */

export interface MobileStatus {
  state: 'disabled' | 'missing' | 'starting' | 'ready' | 'failed' | 'off'
  url: string | null
  message: string | null
}

// Um só pedido de status para a página inteira (vários vídeos na mesma tela)
let cached: MobileStatus | null = null
let inflight: Promise<MobileStatus> | null = null
const listeners = new Set<(s: MobileStatus) => void>()

function fetchStatus(): Promise<MobileStatus> {
  inflight ??= apiGet<MobileStatus>('/publishing/mobile/status')
    .then((s) => {
      cached = s
      listeners.forEach((fn) => fn(s))
      return s
    })
    .finally(() => {
      inflight = null
    })
  return inflight
}

function useMobileStatus(): MobileStatus | null {
  const [status, setStatus] = useState<MobileStatus | null>(cached)
  useEffect(() => {
    listeners.add(setStatus)
    void fetchStatus().catch(() => undefined)
    return () => {
      listeners.delete(setStatus)
    }
  }, [])
  // enquanto o túnel abre, confere de novo a cada 3 s; pronto, a cada minuto (o endereço pode mudar)
  const wait = status?.state === 'starting' ? 3000 : 60_000
  useEffect(() => {
    const timer = window.setInterval(() => void fetchStatus().catch(() => undefined), wait)
    return () => window.clearInterval(timer)
  }, [wait])
  return status
}

/** QR que abre a página do vídeo no celular. Com ``dest``, ela já vem no perfil escolhido. */
export function PhonePublish({ kind, id, dest, destLabel }: {
  kind: 'clip' | 'studio'
  id: string
  dest?: string | null
  destLabel?: string
}) {
  const status = useMobileStatus()
  const [big, setBig] = useState(false)
  if (!status) return null

  if (status.state !== 'ready' || !status.url) {
    const text =
      status.state === 'starting'
        ? 'Abrindo a conexão com o celular…'
        : (status.message ?? 'Publicar pelo celular indisponível.')
    return <p className="max-w-xs text-xs text-slate-400">{text}</p>
  }

  const query = new URLSearchParams({ kind, id, t: status.url })
  if (dest) query.set('dest', dest)
  return (
    <div className={`flex gap-3 ${big ? 'flex-col' : 'flex-wrap items-start'}`}>
      <button
        type="button"
        onClick={() => setBig((v) => !v)}
        title={big ? 'Diminuir' : 'Aumentar o QR code'}
        className="w-fit shrink-0 rounded-lg bg-white p-1 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300"
      >
        <img
          src={`/api/v1/publishing/mobile/qr.svg?${query}`}
          alt={`QR code para publicar este vídeo pelo celular${destLabel ? ` em ${destLabel}` : ''}`}
          className={big ? 'h-56 w-56' : 'h-28 w-28'}
        />
      </button>
      <div className="min-w-32 max-w-[14rem] flex-1 space-y-1 text-xs text-slate-400">
        <p className="text-sm font-medium text-slate-100">Publicar pelo celular</p>
        <p>
          {destLabel ? (
            <>
              Aponte a câmera: abre pronto para <b className="font-medium text-slate-200">{destLabel}</b>, com a legenda
              copiada.
            </>
          ) : (
            'Aponte a câmera, escolha a conta e o app abre com o vídeo. A legenda vai copiada.'
          )}
        </p>
      </div>
    </div>
  )
}
