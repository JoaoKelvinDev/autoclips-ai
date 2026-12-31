import type { Delivery, PostOptions, PrivacyLevel, TikTokCreator } from '../../types/publishing'

/** Opções do post direto no TikTok (P-2B), seguindo as regras de UX da Content Posting API:
 * mostra a conta que vai postar, privacidade só entre as que a conta aceita, interações bloqueadas pela
 * conta ficam desligadas, divulgação de conteúdo de marca e o aviso de consentimento. */

const MUSIC_URL = 'https://www.tiktok.com/legal/page/global/music-usage-confirmation/en'
const BRAND_URL = 'https://www.tiktok.com/legal/page/global/bc-policy/en'

export const DELIVERY_OPTIONS: { value: Delivery; label: string; hint: string }[] = [
  { value: 'auto', label: 'Automático', hint: 'pelo Buffer, se estiver conectado; senão, rascunho na caixa de entrada do app' },
  { value: 'buffer', label: 'Buffer', hint: 'sai público no horário, depois do seu “Aprovar”' },
  { value: 'direct', label: 'Post direto', hint: 'sai publicado no perfil; sem auditoria, só “Só eu” e com conta privada' },
  { value: 'draft', label: 'Rascunho', hint: 'chega na caixa de entrada do app; você finaliza' },
]

export function ConsentNote({ brand }: { brand: boolean }) {
  return (
    <p className="text-[11px] text-slate-500">
      Ao postar, você concorda com a{' '}
      <a href={MUSIC_URL} target="_blank" rel="noreferrer" className="underline hover:text-slate-300">
        Confirmação de Uso de Música
      </a>
      {brand && (
        <>
          {' '}e com a{' '}
          <a href={BRAND_URL} target="_blank" rel="noreferrer" className="underline hover:text-slate-300">
            Política de Conteúdo de Marca
          </a>
        </>
      )}{' '}
      do TikTok. Depois de enviado, o post pode levar alguns minutos para aparecer no perfil.
    </p>
  )
}

function Toggle({
  label,
  checked,
  disabled,
  note,
  onChange,
}: {
  label: string
  checked: boolean
  disabled?: boolean
  note?: string
  onChange: (v: boolean) => void
}) {
  return (
    <label className={`flex items-center gap-2 ${disabled ? 'opacity-50' : ''}`}>
      <input
        type="checkbox"
        checked={checked && !disabled}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
        className="accent-rose-600"
      />
      {label}
      {note && <span className="text-[11px] text-slate-500">({note})</span>}
    </label>
  )
}

export function DirectPostOptions({
  creator,
  options,
  onChange,
}: {
  creator: TikTokCreator
  options: PostOptions
  onChange: (o: PostOptions) => void
}) {
  const set = (patch: PostOptions) => onChange({ ...options, ...patch })
  const privacy = options.privacy_level ?? ''
  const brand = Boolean(options.brand_content)
  const lockedPrivate = !creator.audited

  return (
    <div className="space-y-2 rounded-lg border border-slate-800 bg-slate-950/40 p-3">
      <div className="flex items-center gap-2 text-slate-300">
        {creator.avatar_url && <img src={creator.avatar_url} alt="" className="h-6 w-6 rounded-full" />}
        <span>
          Vai postar como <b className="text-slate-100">{creator.nickname ?? creator.username ?? 'sua conta'}</b>
          {creator.username && <span className="text-slate-500"> @{creator.username}</span>}
        </span>
      </div>

      <label className="block">
        Quem pode ver
        <select
          value={lockedPrivate ? 'SELF_ONLY' : privacy}
          disabled={lockedPrivate}
          onChange={(e) => set({ privacy_level: e.target.value as PrivacyLevel })}
          className="mt-1 block w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100"
        >
          {!lockedPrivate && !privacy && <option value="">Escolha…</option>}
          {creator.privacy_options.map((p) => (
            <option key={p} value={p} disabled={brand && p === 'SELF_ONLY'}>
              {creator.privacy_labels[p] ?? p}
            </option>
          ))}
        </select>
      </label>
      {lockedPrivate && (
        <p className="text-[11px] text-amber-300">
          Até o TikTok aprovar o app (auditoria), todo post direto sai como “Só eu”. Depois da aprovação, os posts
          podem ser públicos.
        </p>
      )}

      <div className="flex flex-wrap gap-x-4 gap-y-1">
        <Toggle
          label="Comentários"
          checked={options.allow_comment ?? true}
          disabled={creator.comment_disabled}
          note={creator.comment_disabled ? 'desligado na sua conta' : undefined}
          onChange={(v) => set({ allow_comment: v })}
        />
        <Toggle
          label="Dueto"
          checked={options.allow_duet ?? false}
          disabled={creator.duet_disabled}
          note={creator.duet_disabled ? 'desligado na sua conta' : undefined}
          onChange={(v) => set({ allow_duet: v })}
        />
        <Toggle
          label="Costura"
          checked={options.allow_stitch ?? false}
          disabled={creator.stitch_disabled}
          note={creator.stitch_disabled ? 'desligado na sua conta' : undefined}
          onChange={(v) => set({ allow_stitch: v })}
        />
      </div>

      <div className="space-y-1 border-t border-slate-800 pt-2">
        <Toggle
          label="Divulgação de conteúdo comercial"
          checked={brand || Boolean(options.brand_organic)}
          onChange={(v) => set(v ? { brand_organic: true } : { brand_organic: false, brand_content: false })}
        />
        {(brand || options.brand_organic) && (
          <div className="ml-6 space-y-1">
            <Toggle
              label="Sua marca (promove você ou seu negócio)"
              checked={Boolean(options.brand_organic)}
              onChange={(v) => set({ brand_organic: v })}
            />
            <Toggle
              label="Conteúdo de marca (parceria paga)"
              checked={brand}
              disabled={lockedPrivate}
              note={lockedPrivate ? 'não pode ser “Só eu”' : undefined}
              onChange={(v) => set({ brand_content: v })}
            />
            <p className="text-[11px] text-slate-500">
              O post ganha o selo {brand ? '“Parceria paga”' : '“Conteúdo promocional”'}.
            </p>
          </div>
        )}
      </div>
      <ConsentNote brand={brand} />
    </div>
  )
}

export function optionsSummary(o: PostOptions, creator: TikTokCreator | null): string {
  const privacy = creator?.audited === false ? 'SELF_ONLY' : o.privacy_level
  const label = (privacy && creator?.privacy_labels[privacy]) || (privacy === 'SELF_ONLY' ? 'Só eu' : privacy)
  const flags = [o.allow_comment ? 'comentários' : null, o.allow_duet ? 'dueto' : null, o.allow_stitch ? 'costura' : null]
    .filter(Boolean)
    .join(', ')
  return [label, flags || 'sem interações'].filter(Boolean).join(' · ')
}
