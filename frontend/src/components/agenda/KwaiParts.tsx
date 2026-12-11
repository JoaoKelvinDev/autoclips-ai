import { useEffect, useState } from 'react'
import { ApiError, apiGet, apiSend } from '../../services/api'
import type { KwaiConfig, ShareLink } from '../../types/publishing'

/** K-2: Kwai semiautomático. O Kwai não tem API aberta: o AutoClips prepara tudo e avisa na hora; você
 * posta pelo app do Kwai (vídeo baixado, título e legenda copiados). */

const btn = 'rounded-lg px-3 py-1.5 text-xs font-medium disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-orange-400'

export function KwaiPanel({ onChanged }: { onChanged: (cfg: KwaiConfig) => void }) {
  const [cfg, setCfg] = useState<KwaiConfig | null>(null)
  const [name, setName] = useState('')
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    apiGet<KwaiConfig>('/publishing/kwai')
      .then((res) => {
        setCfg(res)
        onChanged(res)
      })
      .catch((err: unknown) => setError(err instanceof ApiError ? err.message : 'Não foi possível carregar o Kwai.'))
  }, [onChanged])

  const save = async (names: string[], mirror: boolean) => {
    setError(null)
    try {
      const res = await apiSend<KwaiConfig>('PUT', '/publishing/kwai', { names, mirror })
      setCfg(res)
      onChanged(res)
      setName('')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível salvar.')
    }
  }

  if (!cfg) return error ? <p className="text-sm text-rose-300">{error}</p> : null
  const names = cfg.profiles.map((p) => p.name)

  return (
    <div className="space-y-2 rounded-xl border border-orange-500/30 bg-orange-500/5 px-4 py-3 text-sm">
      <div className="flex flex-wrap items-center gap-3">
        <span className="font-medium text-orange-300">Kwai (semiautomático)</span>
        <span className="text-xs text-slate-400">
          Na hora marcada o AutoClips avisa e deixa o vídeo, o título e a legenda prontos. Você posta pelo app do Kwai.
        </span>
      </div>
      <ul className="flex flex-wrap gap-2">
        {cfg.profiles.map((p) => (
          <li key={p.id} className="flex items-center gap-1 rounded-full border border-orange-500/40 py-0.5 pr-1 pl-3 text-xs text-orange-100">
            {p.name}
            <button
              type="button"
              aria-label={`Remover ${p.name}`}
              onClick={() => {
                if (window.confirm(`Remover o perfil ${p.name}? Os posts já agendados nele continuam na Agenda.`))
                  void save(
                    names.filter((n) => n !== p.name),
                    cfg.mirror,
                  )
              }}
              className="rounded-full px-1.5 text-orange-300 hover:bg-orange-500/20"
            >
              ×
            </button>
          </li>
        ))}
        {cfg.profiles.length === 0 && <li className="text-xs text-slate-400">Nenhum perfil cadastrado.</li>}
      </ul>
      <form
        className="flex flex-wrap items-center gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          if (name.trim()) void save([...names, name.trim()], cfg.mirror)
        }}
      >
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          maxLength={40}
          placeholder="Nome do perfil (ex.: @meuperfil)"
          aria-label="Nome do perfil do Kwai"
          className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100"
        />
        <button type="submit" disabled={!name.trim()} className={`${btn} bg-orange-500 text-slate-900 hover:bg-orange-400`}>
          + Adicionar perfil
        </button>
        <label className="ml-auto flex items-center gap-2 text-xs text-slate-300">
          <input
            type="checkbox"
            checked={cfg.mirror}
            onChange={(e) => void save(names, e.target.checked)}
            className="accent-orange-500"
          />
          Todo vídeo agendado no TikTok vai também para o Kwai
        </label>
      </form>
      {error && (
        <p role="alert" className="text-xs text-rose-300">
          {error}
        </p>
      )}
    </div>
  )
}

/** Link (e QR code, quando disponível) para abrir o vídeo e a legenda no celular. */
export function SharePanel({ postId }: { postId: string }) {
  const [link, setLink] = useState<ShareLink | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    apiGet<ShareLink>(`/publishing/posts/${postId}/share`)
      .then(setLink)
      .catch((err: unknown) => setError(err instanceof ApiError ? err.message : 'Não foi possível gerar o link.'))
  }, [postId])

  if (error) return <p className="text-xs text-rose-300">{error}</p>
  if (!link) return null
  return (
    <div className="flex flex-wrap items-start gap-3 rounded-lg bg-slate-950/60 p-3 text-xs text-slate-300">
      {link.qr_url && link.lan && (
        <img src={link.qr_url} alt="QR code para abrir no celular" className="h-36 w-36 rounded bg-white p-1" />
      )}
      <div className="min-w-0 flex-1 space-y-1">
        <p>{link.lan ? 'Aponte a câmera do celular para o QR code ou abra este endereço (mesmo Wi-Fi):' : 'Endereço da página do post:'}</p>
        <code className="block break-all rounded bg-slate-900 px-2 py-1 text-slate-100 select-all">{link.url}</code>
        {!link.lan && (
          <p className="text-amber-300">
            Esse endereço só abre neste PC. Para abrir no celular, coloque <b>SHARE_LAN_ENABLED=true</b> no arquivo .env e
            reinicie a API: ela passa a servir só esta página na rede Wi-Fi (o resto do AutoClips continua fechado).
          </p>
        )}
        {link.lan && !link.qr_url && (
          <p className="text-slate-500">Para ver o QR code aqui, instale a biblioteca opcional segno no backend.</p>
        )}
      </div>
    </div>
  )
}
