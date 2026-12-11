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

export function PhonePublish({ kind, id, compact = false }: { kind: 'clip' | 'studio'; id: string; compact?: boolean }) {
  const status = useMobileStatus()
  const [big, setBig] = useState(false)
  if (!status) return null

  if (status.state !== 'ready' || !status.url) {
    const text =
      status.state === 'starting'
        ? 'Abrindo o túnel para o celular…'
        : (status.message ?? 'Publicar pelo celular indisponível.')
    return compact ? null : <p className="max-w-xs text-[11px] text-slate-500">📱 {text}</p>
  }

  const qr = `/api/v1/publishing/mobile/qr.svg?kind=${kind}&id=${encodeURIComponent(id)}&t=${encodeURIComponent(status.url)}`
  const size = big ? 'h-56 w-56' : compact ? 'h-20 w-20' : 'h-28 w-28'
  return (
    <div className="flex items-start gap-3">
      <button
        type="button"
        onClick={() => setBig((v) => !v)}
        title={big ? 'Diminuir' : 'Aumentar o QR code'}
        className="shrink-0 rounded-lg bg-white p-1 focus-visible:outline-2 focus-visible:outline-rose-400"
      >
        <img src={qr} alt="QR code para publicar este vídeo pelo celular" className={size} />
      </button>
      {!compact && (
        <div className="max-w-[12rem] space-y-1 text-[11px] text-slate-400">
          <p className="text-xs font-medium text-slate-200">📱 Publicar pelo celular</p>
          <p>Leia com a câmera do celular, escolha a conta e o app abre já com o vídeo. A legenda vai copiada.</p>
        </div>
      )}
    </div>
  )
}
