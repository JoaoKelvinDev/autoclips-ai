import { useState } from 'react'
import { ApiError, apiPost, apiSend } from '../../services/api'
import type { ClipView, CoverSettings } from '../../types/projects'

/** Capa do corte (Fase C-3): é a imagem que aparece na grade do perfil do TikTok.
 * Prévia sob demanda (o servidor desenha em ~1–2 s), texto e estilo editáveis, troca de quadro. */
export function CoverEditor({
  clip,
  settings,
  disabled,
  onChanged,
}: {
  clip: ClipView
  settings?: CoverSettings
  disabled: boolean
  onChanged: () => void
}) {
  const cover = clip.cover
  const [open, setOpen] = useState(false)
  const [text, setText] = useState(cover?.text ?? '')
  const [style, setStyle] = useState(cover?.custom_style ? cover.style : 'auto')
  const [preview, setPreview] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  if (!cover || settings?.enabled === false) return null
  const base = `/api/v1/clips/${clip.id}`
  const api = `/clips/${clip.id}`
  const stamp = encodeURIComponent(clip.rendered_at ?? '')
  const current = cover.in_video && cover.url ? `${cover.url}?v=${stamp}` : null
  const styles = settings?.styles ?? []

  const showPreview = () => {
    const q = new URLSearchParams()
    if (text.trim()) q.set('text', text.trim())
    if (style !== 'auto') q.set('style', style)
    q.set('t', String(Date.now()))
    setPreview(`${base}/cover/preview?${q.toString()}`)
  }

  const run = async (fn: () => Promise<unknown>, thenPreview = true) => {
    setBusy(true)
    setError(null)
    try {
      await fn()
      onChanged()
      if (thenPreview) setPreview(`${base}/cover/preview?t=${Date.now()}`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível salvar a capa.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mt-3 rounded-lg border border-slate-800 bg-slate-950/40 p-3 text-xs text-slate-400">
      <div className="flex items-center gap-3">
        {current ? (
          <img src={current} alt="Capa do corte" className="h-20 w-auto rounded border border-slate-700" />
        ) : (
          <div className="flex h-20 w-[2.8rem] items-center justify-center rounded border border-dashed border-slate-700 text-[10px]">
            capa
          </div>
        )}
        <div className="min-w-0 flex-1">
          <p className="text-slate-300">
            Capa: <b className="text-slate-100">“{cover.text}”</b> · {cover.style_label}
          </p>
          <p className="text-[11px] text-slate-500">
            {cover.in_video
              ? 'Abre o vídeo por 0,5 s e é a imagem da grade do seu perfil.'
              : 'Entra no vídeo ao gerar (formato 9:16).'}
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            setOpen((o) => !o)
            if (!open && !preview) showPreview()
          }}
          aria-expanded={open}
          className="rounded-lg bg-slate-800 px-3 py-1.5 font-medium hover:bg-slate-700"
        >
          {open ? 'Fechar' : '🖼 Editar capa'}
        </button>
      </div>

      {open && (
        <div className="mt-3 flex flex-col gap-3 sm:flex-row">
          <div className="w-40 shrink-0">
            {preview ? (
              <img
                src={preview}
                alt="Prévia da capa"
                className="w-full rounded-lg border border-slate-700 bg-black"
                onError={() => setError('Não foi possível desenhar a prévia.')}
              />
            ) : (
              <div className="aspect-[9/16] w-full rounded-lg bg-slate-900" />
            )}
          </div>
          <div className="min-w-0 flex-1 space-y-2">
            <label className="block">
              Texto da capa (2 a 5 palavras funcionam melhor)
              <input
                value={text}
                maxLength={80}
                onChange={(e) => setText(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100"
              />
            </label>
            <label className="block">
              Estilo
              <select
                value={style}
                onChange={(e) => setStyle(e.target.value)}
                className="mt-1 block w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100"
              >
                {styles.map((s) => (
                  <option key={s.value} value={s.value}>
                    {s.value === 'auto' && settings?.detected_label ? `Automático (${settings.detected_label})` : s.label}
                  </option>
                ))}
              </select>
            </label>
            <div className="flex flex-wrap gap-2">
              <button type="button" disabled={busy} onClick={showPreview} className="rounded-lg bg-slate-800 px-3 py-1.5 hover:bg-slate-700">
                Ver prévia
              </button>
              <button
                type="button"
                disabled={busy || disabled}
                onClick={() => void run(() => apiPost(`${api}/cover/other-frame`, {}))}
                className="rounded-lg bg-slate-800 px-3 py-1.5 hover:bg-slate-700 disabled:opacity-50"
              >
                ↻ Trocar quadro
              </button>
              <button
                type="button"
                disabled={busy || disabled}
                onClick={() =>
                  void run(() => apiSend('PUT', `${api}/cover`, { text: text.trim(), style }))
                }
                className="rounded-lg bg-rose-600 px-3 py-1.5 font-medium text-white hover:bg-rose-500 disabled:opacity-50"
              >
                Salvar capa
              </button>
              {(cover.custom_text || cover.custom_style) && (
                <button
                  type="button"
                  disabled={busy || disabled}
                  onClick={() => void run(() => apiSend('PUT', `${api}/cover`, { reset: true }))}
                  className="rounded-lg bg-slate-800 px-3 py-1.5 hover:bg-slate-700 disabled:opacity-50"
                >
                  Voltar ao automático
                </button>
              )}
            </div>
            <p className="text-[11px] text-slate-500">
              Depois de salvar, use “Gerar de novo” para a capa nova entrar no vídeo.
            </p>
            {error && (
              <p role="alert" className="text-rose-300">
                {error}
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

export function CoverProjectSettings({
  settings,
  projectId,
  disabled,
  onChanged,
}: {
  settings: CoverSettings
  projectId: string
  disabled: boolean
  onChanged: () => void
}) {
  const [error, setError] = useState<string | null>(null)
  const save = async (values: { enabled?: boolean; style?: string }) => {
    setError(null)
    try {
      await apiSend('PUT', `/projects/${projectId}/cover`, values)
      onChanged()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível salvar.')
    }
  }
  const detected = settings.detected
  return (
    <div className="space-y-2 border-t border-rose-500/20 pt-3 text-xs text-slate-400">
      <label className="flex items-center gap-2 text-slate-300">
        <input
          type="checkbox"
          checked={settings.enabled}
          disabled={disabled}
          onChange={(e) => void save({ enabled: e.target.checked })}
          className="accent-rose-500"
        />
        Capa personalizada em cada corte (aparece na grade do perfil do TikTok)
      </label>
      {settings.enabled && (
        <label className="flex flex-wrap items-center gap-2">
          Estilo das capas
          <select
            value={settings.style}
            disabled={disabled}
            onChange={(e) => void save({ style: e.target.value })}
            className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-slate-100"
          >
            {settings.styles.map((s) => (
              <option key={s.value} value={s.value}>
                {s.value === 'auto' && settings.detected_label ? `Automático (${settings.detected_label})` : s.label}
              </option>
            ))}
          </select>
          {detected && (
            <span className="text-[11px] text-slate-500">
              {detected.source === 'gemini' ? 'Detectado pela IA' : 'Detectado pela fala'}
              {detected.reason ? `: ${detected.reason}` : ''}
            </span>
          )}
        </label>
      )}
      {error && (
        <p role="alert" className="text-rose-300">
          {error}
        </p>
      )}
    </div>
  )
}
