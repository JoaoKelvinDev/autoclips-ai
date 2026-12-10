import { useState } from 'react'
import type { CastView, Look, LookOptions, StoryCastMember } from '../../types/studio'

const btn =
  'rounded-md border border-slate-700 px-2 py-0.5 text-[11px] text-slate-300 hover:bg-slate-800 disabled:opacity-40'
const sel = 'mt-0.5 w-full rounded-md border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-[11px] text-slate-100'

const AGE: Record<string, string> = { child: 'Criança', teen: 'Adolescente', adult: 'Adulto(a)', elder: 'Idoso(a)' }
const HAIR: Record<string, string> = {
  short: 'Curto',
  buzz: 'Raspado',
  curly: 'Cacheado',
  spiky: 'Espetado',
  long: 'Comprido',
  ponytail: 'Rabo de cavalo',
  bun: 'Coque',
  pigtails: 'Maria-chiquinha',
  afro: 'Black power',
  bald: 'Careca',
}
const TOP: Record<string, string> = {
  tshirt: 'Camiseta',
  hoodie: 'Moletom',
  jacket: 'Jaqueta',
  sweater: 'Suéter listrado',
  dress: 'Vestido',
  suit: 'Terno',
  shirt: 'Camisa social',
}
const BOTTOM: Record<string, string> = { pants: 'Calça', shorts: 'Bermuda', skirt: 'Saia' }
const FACE: Record<string, string> = { round: 'Redondo', oval: 'Oval', wide: 'Largo' }
const EYES: Record<string, string> = { round: 'Redondos', big: 'Grandes', sleepy: 'Sonolentos', dots: 'Pontinhos' }
const EXTRAS: Record<string, string> = {
  glasses: 'Óculos',
  beard: 'Barba',
  mustache: 'Bigode',
  stubble: 'Barba por fazer',
  freckles: 'Sardas',
  blush: 'Bochecha rosada',
  earrings: 'Brincos',
  bow: 'Laço',
  cap: 'Boné',
  headphones: 'Fone',
  backpack: 'Mochila',
  scarf: 'Cachecol',
  necklace: 'Colar',
  coat: 'Jaleco',
  stethoscope: 'Estetoscópio',
  scrubs: 'Roupa de hospital',
  badge: 'Distintivo',
  duty_belt: 'Cinto de polícia',
  police_cap: 'Quepe',
  apron: 'Avental',
  vest: 'Colete refletivo',
  hardhat: 'Capacete de obra',
  tie: 'Gravata',
}
const EMOTIONS: Record<string, string> = {
  neutral: 'Neutro',
  happy: 'Feliz',
  worried: 'Preocupado',
  sad: 'Triste',
  shocked: 'Chocado',
  angry: 'Bravo',
  suspicious: 'Desconfiado',
}

function Pick({
  label,
  value,
  values,
  names,
  onChange,
}: {
  label: string
  value: string
  values: string[]
  names?: Record<string, string>
  onChange: (v: string) => void
}) {
  return (
    <label className="block">
      {label}
      <select value={value} onChange={(e) => onChange(e.target.value)} className={sel}>
        {values.map((v) => (
          <option key={v} value={v}>
            {names?.[v] ?? v}
          </option>
        ))}
      </select>
    </label>
  )
}

function Swatches({
  label,
  value,
  colors,
  onChange,
}: {
  label: string
  value: string
  colors: Record<string, string>
  onChange: (v: string) => void
}) {
  return (
    <div>
      {label}
      <div className="mt-0.5 flex flex-wrap gap-1">
        {Object.entries(colors).map(([name, hex]) => (
          <button
            key={name}
            type="button"
            title={name}
            aria-label={`${label}: ${name}`}
            aria-pressed={value === name || value === hex}
            onClick={() => onChange(name)}
            className={`h-4 w-4 rounded-full border ${value === name || value === hex ? 'border-white ring-2 ring-violet-400' : 'border-slate-600'}`}
            style={{ background: hex }}
          />
        ))}
      </div>
    </div>
  )
}

function MemberCard({
  projectId,
  member,
  saved,
  opts,
  aiReady,
  busy,
  onUpdate,
}: {
  projectId: string
  member: CastView
  saved: StoryCastMember | undefined
  opts: LookOptions
  aiReady: boolean
  busy: boolean
  onUpdate: (key: string, body: { look?: Partial<Look>; redraw?: boolean; description?: string }) => void
}) {
  const [look, setLook] = useState<Look | null>(member.look)
  const [description, setDescription] = useState(member.description)
  const [emotion, setEmotion] = useState('neutral')
  const changedLook = JSON.stringify(look) !== JSON.stringify(member.look)
  const changedText = description !== member.description
  const set = (patch: Partial<Look>) => look && setLook({ ...look, ...patch })
  const toggleExtra = (x: string) =>
    look &&
    set({ extras: look.extras.includes(x) ? look.extras.filter((e) => e !== x) : [...look.extras, x].slice(-4) })
  const v = encodeURIComponent(saved?.character ?? '')

  return (
    <div className="flex gap-3 rounded-md border border-slate-800 bg-slate-950/40 p-2">
      <div className="w-24 shrink-0 text-center">
        <div className="flex h-40 items-end justify-center overflow-hidden rounded border border-slate-800 bg-sky-100/90">
          <img
            src={`/api/v1/animations/${projectId}/cast/${member.key}/preview?emotion=${emotion}&v=${v}`}
            alt={`Desenho de ${member.name}`}
            className="max-h-full w-full object-contain"
            loading="lazy"
          />
        </div>
        <select
          value={emotion}
          onChange={(e) => setEmotion(e.target.value)}
          className={sel}
          aria-label={`Expressão da prévia de ${member.name}`}
        >
          {Object.entries(EMOTIONS).map(([k, l]) => (
            <option key={k} value={k}>
              {l}
            </option>
          ))}
        </select>
      </div>
      <div className="min-w-0 flex-1 space-y-2 text-[11px] text-slate-400">
        <div className="flex flex-wrap items-center gap-2">
          <p className="text-sm font-medium text-slate-100">{member.name}</p>
          <span className="text-[10px] text-slate-500">{member.label}</span>
        </div>
        <label className="block">
          Descrição (idade, jeito, aparência)
          <input
            value={description}
            maxLength={200}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Ex.: menina de 12 anos, curiosa, cabelo ruivo"
            className={sel}
          />
        </label>
        {look ? (
          <>
            <div className="grid grid-cols-2 gap-x-2 gap-y-1 sm:grid-cols-4">
              <Pick label="Idade" value={look.age} values={opts.age} names={AGE} onChange={(age) => set({ age })} />
              <Pick
                label="Cabelo"
                value={look.hair}
                values={opts.hair}
                names={HAIR}
                onChange={(hair) => set({ hair })}
              />
              <Pick label="Rosto" value={look.face} values={opts.face} names={FACE} onChange={(face) => set({ face })} />
              <Pick label="Olhos" value={look.eyes} values={opts.eyes} names={EYES} onChange={(eyes) => set({ eyes })} />
              <Pick label="Roupa" value={look.top} values={opts.top} names={TOP} onChange={(top) => set({ top })} />
              <Pick
                label="Parte de baixo"
                value={look.bottom}
                values={opts.bottom}
                names={BOTTOM}
                onChange={(bottom) => set({ bottom })}
              />
            </div>
            <div className="grid gap-1 sm:grid-cols-2">
              <div>
                Pele
                <div className="mt-0.5 flex gap-1">
                  {opts.skin_colors.map((hex, i) => (
                    <button
                      key={hex}
                      type="button"
                      aria-label={`Tom de pele ${i + 1}`}
                      aria-pressed={look.skin === i}
                      onClick={() => set({ skin: i })}
                      className={`h-4 w-4 rounded-full border ${look.skin === i ? 'border-white ring-2 ring-violet-400' : 'border-slate-600'}`}
                      style={{ background: hex }}
                    />
                  ))}
                </div>
              </div>
              <Swatches
                label="Cor do cabelo"
                value={look.hair_color}
                colors={opts.hair_colors}
                onChange={(hair_color) => set({ hair_color })}
              />
              <Swatches
                label="Cor da roupa"
                value={look.top_color}
                colors={opts.colors}
                onChange={(top_color) => set({ top_color })}
              />
              <Swatches
                label="Cor da parte de baixo"
                value={look.bottom_color}
                colors={opts.colors}
                onChange={(bottom_color) => set({ bottom_color })}
              />
            </div>
            <details>
              <summary className="cursor-pointer text-slate-300">Acessórios ({look.extras.length}/4)</summary>
              <div className="mt-1 flex flex-wrap gap-1">
                {opts.extras.map((x) => (
                  <button
                    key={x}
                    type="button"
                    aria-pressed={look.extras.includes(x)}
                    onClick={() => toggleExtra(x)}
                    className={`rounded-full border px-2 py-0.5 ${look.extras.includes(x) ? 'border-violet-400 bg-violet-500/20 text-violet-100' : 'border-slate-700 text-slate-400'}`}
                  >
                    {EXTRAS[x] ?? x}
                  </button>
                ))}
              </div>
            </details>
          </>
        ) : (
          <p className="text-slate-500">
            Este personagem usa um desenho pronto. Clique em “Montar pela descrição” para ele ganhar aparência
            própria.
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          {(changedLook || changedText) && (
            <button
              type="button"
              className={`${btn} border-violet-500 text-violet-100`}
              disabled={busy}
              onClick={() =>
                onUpdate(member.key, {
                  ...(changedLook && look ? { look } : {}),
                  ...(changedText ? { description } : {}),
                })
              }
            >
              ✓ Aplicar
            </button>
          )}
          <button
            type="button"
            className={btn}
            disabled={busy || changedLook}
            onClick={() => onUpdate(member.key, { redraw: true, ...(changedText ? { description } : {}) })}
            title="Uma aparência nova, de acordo com a descrição"
          >
            {look ? (aiReady ? '↻ Redesenhar com IA' : '↻ Sortear outro') : '✏️ Montar pela descrição'}
          </button>
        </div>
      </div>
    </div>
  )
}

/** Fase V-2: aparência de cada personagem, montada pela descrição da história. */
export function CastPanel({
  projectId,
  cast,
  saved,
  opts,
  aiReady,
  busy,
  onUpdate,
}: {
  projectId: string
  cast: CastView[]
  saved: StoryCastMember[]
  opts: LookOptions
  aiReady: boolean
  busy: boolean
  onUpdate: (key: string, body: { look?: Partial<Look>; redraw?: boolean; description?: string }) => void
}) {
  if (!cast.length) return null
  return (
    <div className="rounded-lg border border-slate-800 p-3">
      <p className="text-sm font-medium">Aparência dos personagens</p>
      <p className="mt-1 text-xs text-slate-500">
        Cada personagem é desenhado de acordo com a descrição: idade, cabelo, roupa e jeito. Mudar a aparência não
        desfaz a aprovação; só as cenas desse personagem são geradas de novo.
        {busy && ' Salve as mudanças da história antes de mexer aqui.'}
      </p>
      <div className="mt-3 grid gap-3 lg:grid-cols-2">
        {cast.map((m) => (
          <MemberCard
            key={`${m.key}-${JSON.stringify(m.look)}-${m.description}`}
            projectId={projectId}
            member={m}
            saved={saved.find((s) => s.key === m.key)}
            opts={opts}
            aiReady={aiReady}
            busy={busy}
            onUpdate={onUpdate}
          />
        ))}
      </div>
    </div>
  )
}
