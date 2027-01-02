import { useEffect, useState } from 'react'
import { ApiError, apiGet, apiSend } from '../../services/api'
import type { Delivery, PublishingSettings, TikTokAccountSummary } from '../../types/publishing'
import { DELIVERY_OPTIONS } from './DirectPostOptions'
import { btn } from './ui'

/** Horários, limites e regras dos próximos agendamentos no TikTok. */
export function SettingsPanel({ accounts, onSaved }: { accounts: TikTokAccountSummary[]; onSaved: () => void }) {
  const [s, setS] = useState<PublishingSettings | null>(null)
  const [text, setText] = useState<Record<string, string>>({})
  const [tags, setTags] = useState('')
  const [msg, setMsg] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    apiGet<PublishingSettings>('/publishing/settings')
      .then((res) => {
        setS(res)
        setText(Object.fromEntries(Object.entries(res.windows).map(([k, v]) => [k, v.join(', ')])))
        setTags(res.default_hashtags.join(' '))
      })
      .catch((err: unknown) => setError(err instanceof ApiError ? err.message : 'Não foi possível carregar.'))
  }, [])

  if (!s) return error ? <p className="text-sm text-rose-300">{error}</p> : null

  const save = async () => {
    setError(null)
    setMsg(null)
    try {
      const windows = Object.fromEntries(
        Object.entries(text).map(([k, v]) => [k, v.split(/[\s,;]+/).filter(Boolean)]),
      )
      await apiSend('PUT', '/publishing/settings', {
        timezone: s.timezone,
        windows,
        max_per_day: s.max_per_day,
        min_gap_minutes: s.min_gap_minutes,
        default_hashtags: tags.split(/[\s,]+/).filter(Boolean),
        post_defaults: s.post_defaults,
        auto_schedule: s.auto_schedule,
        auto_accounts: s.auto_accounts,
        require_approval: s.require_approval ?? true,
      })
      setMsg('Horários salvos. Valem para os próximos agendamentos.')
      onSaved()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível salvar.')
    }
  }

  // sem escolha, o automático agenda só na conta padrão
  const chosen = accounts.filter((a) => s.auto_accounts.includes(a.id)).map((a) => a.id)
  const autoIds = chosen.length > 0 ? chosen : accounts.filter((a) => a.is_default).map((a) => a.id)

  const input = 'mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100'
  return (
    <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/40 p-4 text-xs text-slate-400">
      <p>
        Horários de referência para o público brasileiro no TikTok (fuso: Brasília). Ajuste à vontade; na próxima etapa o
        app aprende com os resultados dos seus próprios posts.
      </p>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {s.weekdays.map((day, i) => (
          <label key={day}>
            {day}
            <input
              value={text[String(i)] ?? ''}
              onChange={(e) => setText({ ...text, [String(i)]: e.target.value })}
              placeholder="ex.: 12:00, 18:30"
              className={input}
            />
          </label>
        ))}
      </div>
      <div className="grid gap-3 sm:grid-cols-3">
        <label>
          Máximo de posts por dia
          <input
            type="number"
            min={1}
            max={10}
            value={s.max_per_day}
            onChange={(e) => setS({ ...s, max_per_day: Number(e.target.value) })}
            className={input}
          />
        </label>
        <label>
          Intervalo mínimo entre posts (min)
          <input
            type="number"
            min={0}
            max={720}
            step={15}
            value={s.min_gap_minutes}
            onChange={(e) => setS({ ...s, min_gap_minutes: Number(e.target.value) })}
            className={input}
          />
        </label>
        <label>
          Hashtags fixas
          <input value={tags} onChange={(e) => setTags(e.target.value)} className={input} />
        </label>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <label>
          Como postar (padrão dos novos posts)
          <select
            value={s.post_defaults.delivery}
            onChange={(e) => setS({ ...s, post_defaults: { ...s.post_defaults, delivery: e.target.value as Delivery } })}
            className={input}
          >
            {DELIVERY_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label} — {o.hint}
              </option>
            ))}
          </select>
        </label>
        <fieldset className="flex flex-wrap items-end gap-x-4 gap-y-1 pb-1.5">
          <legend className="mb-1">Interações liberadas no post direto</legend>
          {(
            [
              ['allow_comment', 'Comentários'],
              ['allow_duet', 'Dueto'],
              ['allow_stitch', 'Costura'],
            ] as const
          ).map(([k, label]) => (
            <label key={k} className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={s.post_defaults[k]}
                onChange={(e) => setS({ ...s, post_defaults: { ...s.post_defaults, [k]: e.target.checked } })}
                className="accent-rose-600"
              />
              {label}
            </label>
          ))}
        </fieldset>
      </div>
      <fieldset className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <legend className="mb-1">Agendar sozinho quando o vídeo fica pronto (precisa do TikTok conectado)</legend>
        {(
          [
            ['clips', 'Cortes'],
            ['studio', 'Vídeos do Studio IA'],
          ] as const
        ).map(([k, label]) => (
          <label key={k} className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={s.auto_schedule?.[k] ?? true}
              onChange={(e) =>
                setS({
                  ...s,
                  auto_schedule: { ...(s.auto_schedule ?? { clips: true, studio: true }), [k]: e.target.checked },
                })
              }
              className="accent-rose-600"
            />
            {label}
          </label>
        ))}
      </fieldset>
      {accounts.length > 1 && (
        <fieldset className="flex flex-wrap items-center gap-x-4 gap-y-1">
          <legend className="mb-1">Em quais contas (o mesmo vídeo sai em horários diferentes)</legend>
          {accounts.map((a) => (
            <label key={a.id} className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={autoIds.includes(a.id)}
                disabled={autoIds.length === 1 && autoIds[0] === a.id}
                onChange={(e) =>
                  setS({
                    ...s,
                    auto_accounts: e.target.checked ? [...autoIds, a.id] : autoIds.filter((id) => id !== a.id),
                  })
                }
                className="accent-rose-600"
              />
              {a.display_name ?? 'Conta do TikTok'}
            </label>
          ))}
        </fieldset>
      )}
      <label className="flex items-start gap-2">
        <input
          type="checkbox"
          checked={s.require_approval ?? true}
          onChange={(e) => setS({ ...s, require_approval: e.target.checked })}
          className="mt-0.5 accent-rose-600"
        />
        <span>
          Pedir minha aprovação antes de postar o que foi agendado sozinho
          <span className="block text-slate-500">
            Desligado, os vídeos prontos saem no horário sem passar por você. Pelo Buffer a aprovação é sempre pedida.
          </span>
        </span>
      </label>
      <div className="flex items-center gap-3">
        <button type="button" onClick={() => void save()} className={`${btn} bg-rose-600 text-white hover:bg-rose-500`}>
          Salvar horários
        </button>
        {msg && <span className="text-emerald-300">{msg}</span>}
        {error && (
          <span role="alert" className="text-rose-300">
            {error}
          </span>
        )}
      </div>
    </div>
  )
}
