import { useState } from 'react'
import type { AnimationProject, Brick, BrickLine, StudioOptions } from '../../types/studio'

const FIELD = 'w-full rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-100'
const TABS = [
  ['falas', 'Falas e câmeras'],
  ['elenco', 'Personagens'],
  ['gigante', 'Gigante'],
  ['cenario', 'Cenário'],
] as const
export type BrickTab = (typeof TABS)[number][0]

const parts = (text: string) => text.split('|').filter((w) => w.trim())

/** Durante a geração do vídeo, só as prévias já prontas aparecem; as que faltam voltam depois. */
function Picture({ src, alt, paused, className }: { src: string; alt: string; paused: boolean; className: string }) {
  const [failed, setFailed] = useState<'gerando' | 'erro' | null>(null)
  const box = `${className} shrink-0 rounded-md border border-slate-800 bg-slate-950`
  if (failed === 'erro' || (failed && paused))
    return <div className={`${box} grid place-items-center p-1 text-center text-[10px] text-slate-500`}>Prévia indisponível agora</div>
  return <img src={src} alt={alt} loading="lazy" onError={() => setFailed(paused ? 'gerando' : 'erro')} className={`${box} object-cover`} />
}

/** Pede à IA outra versão de uma parte da criação. */
function Redo({ label, hint, disabled, onRedo }: { label: string; hint: string; disabled: boolean; onRedo: (wish: string) => void }) {
  const [wish, setWish] = useState('')
  return (
    <div className="flex flex-wrap items-end gap-2">
      <label className="min-w-0 flex-1 basis-56 text-xs text-slate-400">
        O que mudar (opcional)
        <input value={wish} maxLength={300} placeholder={hint} onChange={(e) => setWish(e.target.value)} className={`mt-1 ${FIELD}`} />
      </label>
      <button
        type="button"
        disabled={disabled}
        onClick={() => onRedo(wish.trim())}
        className="rounded-md bg-violet-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-violet-500 disabled:opacity-50"
      >
        {label}
      </button>
    </div>
  )
}

/** Boneco 3D: revisar as falas e as câmeras, e trocar personagens, gigante ou cenário criados pela IA. */
export function BrickEditor({
  p,
  initial,
  opts,
  busy,
  tab,
  onTab,
  onSave,
  onApprove,
  onRedo,
}: {
  p: AnimationProject
  initial: Brick
  opts: StudioOptions
  busy: boolean
  tab: BrickTab
  onTab: (tab: BrickTab) => void
  onSave: (lines: BrickLine[], voices: Record<string, string>) => void
  onApprove: () => void
  onRedo: (part: string, wish: string) => void
}) {
  const [lines, setLines] = useState(initial.lines)
  const [voices, setVoices] = useState<Record<string, string>>({})
  const o = opts.brick
  const rendering = p.render.status === 'queued' || p.render.status === 'rendering'
  const edited = JSON.stringify(lines) !== JSON.stringify(initial.lines) || Object.keys(voices).length > 0
  const locked = busy || rendering || edited || !opts.gemini_configured
  const version = encodeURIComponent(`${p.script?.generated_at}-${p.script?.edited_at ?? ''}`)
  const base = `/api/v1/animations/${p.id}/brick`
  const cuts = lines.reduce((n, q) => n + parts(q.text).length, 0)
  const speakers = [
    { id: 'narrador', name: 'Narrador' },
    ...initial.cast.filter((c) => c.id !== initial.narrator_is),
    ...(initial.giant ? [{ id: 'gigante', name: initial.giant }] : []),
  ]
  // As prévias são do roteiro salvo: cada fala aponta para os planos que ela tinha.
  const [origin, setOrigin] = useState(() => initial.lines.map((_, i) => i as number | null))
  const first = (line: number) => initial.lines.slice(0, line).reduce((n, q) => n + q.shots.length, 0)

  const set = (i: number, patch: Partial<BrickLine>) => setLines(lines.map((q, j) => (j === i ? { ...q, ...patch } : q)))
  const setText = (i: number, text: string) => {
    const n = Math.max(1, parts(text).length)
    const old = lines[i].shots
    const shots = Array.from({ length: n }, (_, k) => old[k] ?? { ...(old[old.length - 1] ?? { cam: 'medio' }) })
    // Enquanto a pessoa digita, os planos que sobram ficam guardados até salvar.
    set(i, { text, shots: old.length > n ? old : shots })
  }
  const add = (i: number) => {
    const shot = lines[i].shots[lines[i].shots.length - 1] ?? { cam: 'medio' }
    setLines([...lines.slice(0, i + 1), { who: 'narrador', text: '', shots: [{ ...shot }], pause: 0 }, ...lines.slice(i + 1)])
    setOrigin([...origin.slice(0, i + 1), null, ...origin.slice(i + 1)])
  }
  const remove = (i: number) => {
    setLines(lines.filter((_, j) => j !== i))
    setOrigin(origin.filter((_, j) => j !== i))
  }
  const save = () => onSave(lines.map((q) => ({ ...q, shots: q.shots.slice(0, Math.max(1, parts(q.text).length)) })), voices)

  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-violet-500/30 bg-violet-500/5 p-3 text-sm">
        <p className="text-slate-200">{initial.premise}</p>
        <p className="mt-1 text-xs text-slate-400">
          {initial.style && <>Estilo: {initial.style} · </>}
          {initial.lines.length} falas · ~{initial.seconds} s
        </p>
      </div>

      <div role="tablist" aria-label="Partes da história" className="flex gap-1 overflow-x-auto border-b border-slate-800">
        {TABS.filter(([k]) => k !== 'gigante' || initial.giant || p.script?.notes.some((n) => n.includes('gigante'))).map(([k, label]) => (
          <button
            key={k}
            type="button"
            role="tab"
            aria-selected={tab === k}
            onClick={() => onTab(k)}
            className={`-mb-px whitespace-nowrap border-b-2 px-3 py-2 text-sm ${tab === k ? 'border-rose-500 text-white' : 'border-transparent text-slate-400 hover:text-slate-200'}`}
          >
            {label}
          </button>
        ))}
      </div>

      {tab !== 'falas' && edited && (
        <p className="text-xs text-amber-300">Salve as alterações antes de pedir outra versão para a IA.</p>
      )}

      {tab === 'falas' && (
        <div className="space-y-3">
          <p className="text-xs text-slate-500">
            A barra <b>|</b> marca onde a câmera corta: um plano para cada trecho.
          </p>
          <ol className="space-y-3">
            {lines.map((q, i) => {
              const from = origin[i]
              const n = Math.max(1, parts(q.text).length)
              const saved = from === null ? 0 : Math.min(n, initial.lines[from].shots.length)
              return (
                <li key={from ?? `nova-${i}`} className="rounded-xl border border-slate-800 bg-slate-900/50 p-3">
                  <div className="flex flex-col gap-3 sm:flex-row">
                    <div className="flex shrink-0 gap-1 sm:w-[212px]">
                      {from !== null &&
                        Array.from({ length: saved }, (_, k) => (
                          <Picture
                            key={k}
                            src={`${base}/shots/${first(from) + k}/preview?v=${version}`}
                            alt={`Fala ${i + 1}, plano ${k + 1}`}
                            paused={rendering}
                            className="h-[120px] w-[67px]"
                          />
                        ))}
                      {!saved && <p className="self-center text-[11px] text-slate-500">A prévia aparece depois de salvar.</p>}
                    </div>
                    <div className="min-w-0 flex-1 space-y-2">
                      <div className="flex items-center gap-2">
                        <select
                          aria-label={`Quem diz a fala ${i + 1}`}
                          value={q.who}
                          disabled={rendering}
                          onChange={(e) => set(i, { who: e.target.value })}
                          className={`${FIELD} max-w-44`}
                        >
                          {!speakers.some((s) => s.id === q.who) && (
                            <option value={q.who}>{initial.cast.find((c) => c.id === q.who)?.name ?? q.who}</option>
                          )}
                          {speakers.map((s) => (
                            <option key={s.id} value={s.id}>
                              {s.name}
                            </option>
                          ))}
                        </select>
                        <span className="ml-auto flex gap-3 text-xs text-slate-500">
                          <button type="button" disabled={rendering} onClick={() => add(i)} className="hover:text-white">
                            + Fala abaixo
                          </button>
                          {lines.length > 1 && (
                            <button type="button" disabled={rendering} onClick={() => remove(i)} className="hover:text-rose-300">
                              Remover
                            </button>
                          )}
                        </span>
                      </div>
                      <textarea
                        aria-label={`Texto da fala ${i + 1}`}
                        value={q.text}
                        rows={2}
                        maxLength={400}
                        disabled={rendering}
                        onChange={(e) => setText(i, e.target.value)}
                        className="w-full rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-sm"
                      />
                      <div className="flex flex-wrap gap-2">
                        {q.shots.slice(0, n).map((s, k) => (
                          <select
                            key={k}
                            aria-label={`Câmera do plano ${k + 1} da fala ${i + 1}`}
                            value={s.cam}
                            disabled={rendering}
                            onChange={(e) => set(i, { shots: q.shots.map((x, j) => (j === k ? { ...x, cam: e.target.value } : x)) })}
                            className={`${FIELD} max-w-56`}
                          >
                            {o.cams
                              .filter((c) => initial.giant || !c.value.includes('gigante'))
                              .map((c) => (
                                <option key={c.value} value={c.value}>
                                  {c.label}
                                </option>
                              ))}
                          </select>
                        ))}
                      </div>
                    </div>
                  </div>
                </li>
              )
            })}
          </ol>
          <Redo label="Refazer câmeras e atuação" hint="Ex.: mais closes e mais planos do gigante" disabled={locked} onRedo={(w) => onRedo('planos', w)} />
        </div>
      )}

      {tab === 'elenco' && (
        <div className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {initial.cast.map((c) => (
              <article key={c.id} className="flex gap-3 rounded-xl border border-slate-800 bg-slate-900/50 p-3">
                <Picture src={`${base}/cast/${c.id}/preview?v=${version}`} alt={c.name} paused={rendering} className="h-[160px] w-[90px]" />
                <div className="min-w-0 flex-1 text-xs">
                  <p className="text-sm font-semibold text-slate-100">{c.name}</p>
                  {c.id === initial.narrator_is && <p className="text-slate-400">Conta a história</p>}
                  <label className="mt-2 block text-slate-400">
                    Voz
                    <select
                      value={voices[c.id] ?? c.voice}
                      disabled={rendering}
                      onChange={(e) => setVoices({ ...voices, [c.id]: e.target.value })}
                      className={`mt-1 ${FIELD}`}
                    >
                      {o.voices.map((v) => (
                        <option key={v.value} value={v.value}>
                          {v.label}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
              </article>
            ))}
          </div>
          <Redo label="Criar outro visual" hint="Ex.: o Zé mais velho, com barba e chapéu de palha" disabled={locked} onRedo={(w) => onRedo('elenco', w)} />
        </div>
      )}

      {tab === 'gigante' && (
        <div className="space-y-4">
          {initial.giant && (
            <figure>
              <Picture src={`${base}/giant/preview?v=${version}`} alt={`${initial.giant}, de frente e de lado`} paused={rendering} className="aspect-[2/1] w-full max-w-xl" />
              <figcaption className="mt-1 text-sm text-slate-200">{initial.giant}</figcaption>
            </figure>
          )}
          <Redo label={initial.giant ? 'Criar outro gigante' : 'Criar o gigante'} hint="Ex.: mais fofo, com um chapéu e olhos verdes" disabled={locked} onRedo={(w) => onRedo('gigante', w)} />
        </div>
      )}

      {tab === 'cenario' && (
        <div className="space-y-5">
          <p className="text-xs text-slate-400">Criados para esta história: {initial.objects.join(', ') || 'nenhum objeto'}.</p>
          <section className="space-y-2">
            <p className="text-sm font-medium text-slate-200">Terreno, céu e luz</p>
            <Redo label="Criar outro" hint="Ex.: pôr do sol laranja, com montanhas" disabled={locked} onRedo={(w) => onRedo('mundo', w)} />
          </section>
          <section className="space-y-2">
            <p className="text-sm font-medium text-slate-200">Construções e objetos</p>
            <Redo label="Criar outros" hint="Ex.: casas mais antigas e coloridas" disabled={locked} onRedo={(w) => onRedo('objetos', w)} />
          </section>
        </div>
      )}

      {p.script_warnings.map((w) => (
        <p key={w} className="text-xs text-amber-300/90">
          ⚠ {w}
        </p>
      ))}
      <div className="flex flex-wrap items-center gap-2 border-t border-slate-800 pt-3">
        <button
          type="button"
          disabled={busy || rendering || !edited || cuts === 0 || cuts > o.max_shots}
          onClick={save}
          className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium hover:bg-slate-700 disabled:opacity-50"
        >
          Salvar alterações
        </button>
        <button
          type="button"
          disabled={busy || rendering || edited || !!p.script_approved_at}
          onClick={onApprove}
          className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
        >
          {p.script_approved_at ? '✓ Aprovada' : 'Aprovar história'}
        </button>
        {cuts > o.max_shots && (
          <span role="alert" className="text-xs text-rose-300">
            São {cuts} planos; o máximo é {o.max_shots}. Tire algumas barras ou falas.
          </span>
        )}
      </div>
    </div>
  )
}
