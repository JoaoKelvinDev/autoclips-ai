import { useState } from 'react'
import type { AnimationProject, Diorama, DioramaAct, DioramaMember, DioramaScene, StudioOptions } from '../../types/studio'

const TYPE: Record<DioramaScene['type'], string> = {
  gancho: 'Abertura',
  pedaco: 'Lugar novo',
  momento: 'Momento',
  total: 'Conta final',
  pergunta: 'Pergunta final',
}
const FIELD = 'mt-1 w-full rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-100'

function Preview({ projectId, index, version, paused }: { projectId: string; index: number; version: string; paused: boolean }) {
  const [failed, setFailed] = useState(false)
  const box = 'h-48 w-[108px] shrink-0 rounded-md border border-slate-800 bg-slate-950'
  if (failed || paused)
    return <div className={`${box} grid place-items-center p-2 text-center text-[11px] text-slate-500`}>Prévia indisponível agora</div>
  return (
    <img
      src={`/api/v1/animations/${projectId}/diorama/scenes/${index}/preview?v=${encodeURIComponent(version)}`}
      alt={`Prévia da cena ${index + 1}`}
      width={108}
      height={192}
      onError={() => setFailed(true)}
      className={`${box} object-cover`}
    />
  )
}

/** Algo que a IA desenhou para a história (personagem, lugar ou paisagem): prévia animada e "Criar outro". */
function DesignCard({
  title,
  about,
  src,
  alt,
  placeholder,
  button = 'Criar outro',
  disabled,
  paused,
  onRedraw,
}: {
  title: string
  about?: string
  src: string
  alt: string
  placeholder: string
  button?: string
  disabled: boolean
  paused: boolean
  onRedraw: (wish: string) => void
}) {
  const [wish, setWish] = useState('')
  const [failed, setFailed] = useState(false)
  return (
    <article className="flex gap-3 rounded-xl border border-slate-800 bg-slate-900/50 p-3">
      {failed || paused ? (
        <div className="grid h-[150px] w-[120px] shrink-0 place-items-center rounded-md border border-slate-800 bg-slate-950 p-2 text-center text-[11px] text-slate-500">
          Prévia indisponível agora
        </div>
      ) : (
        <img
          src={src}
          alt={alt}
          loading="lazy"
          width={120}
          height={150}
          onError={() => setFailed(true)}
          className="h-[150px] w-[120px] shrink-0 rounded-md border border-slate-800 bg-slate-950 object-cover"
        />
      )}
      <div className="flex min-w-0 flex-1 flex-col text-xs">
        <p className="text-sm font-semibold text-slate-100">{title}</p>
        {about && (
          <details className="mt-1 text-slate-400">
            <summary className="cursor-pointer">Como a IA imaginou</summary>
            <p className="mt-1">{about}</p>
          </details>
        )}
        <label className="mt-auto block pt-2 text-slate-400">
          O que mudar (opcional)
          <input
            value={wish}
            maxLength={300}
            placeholder={placeholder}
            onChange={(e) => setWish(e.target.value)}
            className={FIELD}
          />
        </label>
        <button
          type="button"
          disabled={disabled}
          onClick={() => onRedraw(wish.trim())}
          className="mt-2 self-start rounded-md bg-violet-600 px-2.5 py-1 font-semibold text-white hover:bg-violet-500 disabled:opacity-50"
        >
          {button}
        </button>
      </div>
    </article>
  )
}

/** Atuação da cena: quem, o que faz, o que sente e em que trecho da narração. */
function Acts({
  acts,
  cast,
  parts,
  opts,
  onChange,
}: {
  acts: DioramaAct[]
  cast: DioramaMember[]
  parts: number
  opts: StudioOptions['diorama']
  onChange: (acts: DioramaAct[]) => void
}) {
  const name = (id: string) => cast.find((c) => c.id === id)?.name ?? id
  const label = (value: string) => opts.actions.find((a) => a.value === value)?.label.toLowerCase() ?? value
  const set = (i: number, patch: Partial<DioramaAct>) => onChange(acts.map((a, j) => (j === i ? { ...a, ...patch } : a)))
  const last = Math.min(4, Math.max(parts, ...acts.map((a) => a.part)))
  return (
    <details className="mt-2 text-xs">
      <summary className="cursor-pointer text-slate-300">
        Atuação: <span className="text-slate-400">{acts.map((a) => `${name(a.who)} ${label(a.do)}`).join(' → ')}</span>
      </summary>
      <div className="mt-2 space-y-2">
        {acts.map((a, i) => (
          <div key={i} className="grid grid-cols-2 gap-1 rounded-md border border-slate-800 p-2">
            <select aria-label="Personagem" value={a.who} onChange={(e) => set(i, { who: e.target.value })} className={FIELD}>
              {cast.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <select aria-label="Ação" value={a.do} onChange={(e) => set(i, { do: e.target.value })} className={FIELD}>
              {opts.actions.map((x) => (
                <option key={x.value} value={x.value}>
                  {x.label}
                </option>
              ))}
            </select>
            <select aria-label="Emoção" value={a.feel} onChange={(e) => set(i, { feel: e.target.value })} className={FIELD}>
              {opts.feels.map((x) => (
                <option key={x.value} value={x.value}>
                  {x.label}
                </option>
              ))}
            </select>
            <select aria-label="Quando" value={a.part} onChange={(e) => set(i, { part: Number(e.target.value) })} className={FIELD}>
              {Array.from({ length: last }, (_, n) => (
                <option key={n} value={n + 1}>
                  {n === 0 ? 'No início' : `Depois da ${n}ª barra |`}
                </option>
              ))}
            </select>
            {acts.length > 1 && (
              <button
                type="button"
                onClick={() => onChange(acts.filter((_, j) => j !== i))}
                className="justify-self-start text-slate-500 hover:text-rose-300"
              >
                Remover ação
              </button>
            )}
          </div>
        ))}
        {acts.length < 8 && cast.length > 0 && (
          <button
            type="button"
            onClick={() => onChange([...acts, { who: cast[0].id, do: 'fala', feel: 'calma', part: 1 }])}
            className="rounded-md bg-slate-800 px-2 py-1 text-slate-200 hover:bg-slate-700"
          >
            + Ação
          </button>
        )}
      </div>
    </details>
  )
}

/** Maquete 3D: o que a IA melhorou, o ambiente escolhido e as cenas para revisar. */
export function DioramaEditor({
  p,
  initial,
  opts,
  busy,
  onSave,
  onApprove,
  onRedraw,
  onRedrawPlace,
}: {
  p: AnimationProject
  initial: Diorama
  opts: StudioOptions
  busy: boolean
  onSave: (d: Diorama) => void
  onApprove: () => void
  onRedraw: (key: string, name: string, wish: string) => void
  onRedrawPlace: (key: string, name: string, wish: string) => void
}) {
  const [d, setD] = useState(initial)
  const o = opts.diorama
  const improved = p.script?.improved
  const edited = JSON.stringify(d) !== JSON.stringify(initial)
  const rendering = p.render.status === 'queued' || p.render.status === 'rendering'
  const version = `${p.script?.generated_at}-${p.script?.edited_at ?? ''}`

  const set = (i: number, patch: Partial<DioramaScene>) =>
    setD({ ...d, scenes: d.scenes.map((s, j) => (j === i ? { ...s, ...patch } : s)) })
  const remove = (i: number) => {
    // Os momentos apontam para o lugar pelo número: tirar um lugar renumera os seguintes.
    const gone = d.scenes[i].type === 'pedaco' ? d.scenes.slice(0, i + 1).filter((s) => s.type === 'pedaco').length : 0
    const scenes = d.scenes
      .filter((_, j) => j !== i)
      .map((s) => {
        if (!gone || typeof s.place !== 'number' || s.place < gone) return s
        return { ...s, place: s.place === gone ? 'porteira' : s.place - 1 }
      })
    setD({ ...d, scenes })
  }
  const plots = d.scenes.filter((s) => s.type === 'pedaco')
  const cast = d.cast ?? []
  const preview = (what: string) =>
    `/api/v1/animations/${p.id}/diorama/${what}/preview?v=${encodeURIComponent(version)}`
  const locked = busy || rendering || edited || !opts.gemini_configured
  const saved = initial.scenes.filter((s) => s.type === 'pedaco')

  return (
    <div className="space-y-4">
      {improved && (
        <details open className="rounded-lg border border-violet-500/30 bg-violet-500/5 p-3 text-sm">
          <summary className="cursor-pointer font-medium text-violet-200">História melhorada pela IA</summary>
          <p className="mt-2 whitespace-pre-line text-slate-200">{improved.story}</p>
          {improved.changes.length > 0 && (
            <div className="mt-3 text-xs text-slate-300">
              <p className="text-slate-400">O que mudou:</p>
              <ul className="list-inside list-disc">
                {improved.changes.map((c) => (
                  <li key={c}>{c}</li>
                ))}
              </ul>
            </div>
          )}
          {improved.facts.length > 0 && (
            <p className="mt-2 text-xs text-slate-300">
              <span className="text-slate-400">Seus fatos, mantidos:</span> {improved.facts.join(' · ')}
            </p>
          )}
          {improved.why_world && (
            <p className="mt-2 text-xs text-slate-300">
              <span className="text-slate-400">Por que este ambiente:</span> {improved.why_world}
            </p>
          )}
          {p.brief_text && (
            <details className="mt-2 text-xs text-slate-400">
              <summary className="cursor-pointer">Ver o texto que você enviou</summary>
              <p className="mt-1 whitespace-pre-line">{p.brief_text}</p>
            </details>
          )}
        </details>
      )}

      {cast.length > 0 && (
        <section aria-label="Personagens">
          <p className="text-sm font-medium text-slate-200">Personagens criados para esta história</p>
          <p className="mb-2 text-xs text-slate-500">
            Não gostou de algum? Diga o que mudar e a IA desenha outro.
            {edited && ' Salve as alterações das cenas antes.'}
          </p>
          <div className="grid gap-3 md:grid-cols-2">
            {cast.map((c) => (
              <DesignCard
                key={`${c.id}-${version}`}
                title={c.name}
                about={c.about}
                src={preview(`cast/${c.id}`)}
                alt={`${c.name} em movimento`}
                placeholder="Ex.: mais velho, com barba e chapéu"
                paused={rendering}
                disabled={locked}
                onRedraw={(wish) => onRedraw(c.id, c.name, wish)}
              />
            ))}
          </div>
        </section>
      )}

      <section aria-label="Lugares e paisagem">
        <p className="text-sm font-medium text-slate-200">Lugares e paisagem criados para esta história</p>
        <p className="mb-2 text-xs text-slate-500">
          Cada um é desenhado na hora pela IA. Peça outro quando quiser.
          {edited && ' Salve as alterações das cenas antes.'}
        </p>
        <div className="grid gap-3 md:grid-cols-2">
          {saved.map((s, i) => (
            <DesignCard
              key={`${i}-${version}`}
              title={s.name || `Lugar ${i + 1}`}
              about={s.set ? s.about : 'Este lugar é de reserva: a IA ainda não desenhou.'}
              src={preview(`places/${i + 1}`)}
              alt={`${s.name}, visto em volta`}
              placeholder="Ex.: mais antigo, com telhado azul"
              button={s.set ? 'Criar outro' : 'Criar com IA'}
              paused={rendering}
              disabled={locked}
              onRedraw={(wish) => onRedrawPlace(String(i + 1), s.name || `Lugar ${i + 1}`, wish)}
            />
          ))}
          <DesignCard
            key={`paisagem-${version}`}
            title="Paisagem em volta"
            about={initial.scenery ? undefined : 'Esta paisagem é de reserva: a IA ainda não desenhou.'}
            src={preview('places/paisagem')}
            alt="O mapa da história, visto em volta"
            placeholder="Ex.: outono, com folhas laranja"
            button={initial.scenery ? 'Criar outra' : 'Criar com IA'}
            paused={rendering}
            disabled={locked}
            onRedraw={(wish) => onRedrawPlace('paisagem', 'A paisagem', wish)}
          />
        </div>
      </section>

      {!d.scenery && (
        <label className="block max-w-xs text-xs text-slate-400">
          Ambiente
          <select value={d.world} disabled={rendering} onChange={(e) => setD({ ...d, world: e.target.value })} className={FIELD}>
            {o.worlds.map((w) => (
              <option key={w.value} value={w.value}>
                {w.label}
              </option>
            ))}
          </select>
        </label>
      )}

      <div className="grid gap-3 md:grid-cols-2">
        {d.scenes.map((s, i) => (
          <article key={i} className="flex gap-3 rounded-xl border border-slate-800 bg-slate-900/50 p-3">
            <Preview key={version} projectId={p.id} index={i} version={version} paused={rendering} />
            <div className="min-w-0 flex-1">
              <div className="flex items-center justify-between text-xs">
                <span className="font-semibold text-slate-200">
                  {i + 1}. {TYPE[s.type]}
                </span>
                {d.scenes.length > 2 && (
                  <button
                    type="button"
                    disabled={rendering}
                    onClick={() => remove(i)}
                    className="text-slate-500 hover:text-rose-300 disabled:opacity-50"
                    aria-label={`Remover a cena ${i + 1}`}
                  >
                    Remover
                  </button>
                )}
              </div>
              <textarea
                value={s.narration}
                rows={4}
                maxLength={600}
                aria-label={`Narração da cena ${i + 1}`}
                onChange={(e) => set(i, { narration: e.target.value })}
                className="mt-1 w-full rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-sm"
              />
              <div className="mt-1 grid grid-cols-2 gap-2 text-xs text-slate-400">
                {s.type === 'pedaco' && (
                  <>
                    {!s.set && (
                      <label>
                        Lugar
                        <select value={s.kind} onChange={(e) => set(i, { kind: e.target.value })} className={FIELD}>
                          {o.kinds.map((k) => (
                            <option key={k.value} value={k.value}>
                              {k.label}
                            </option>
                          ))}
                        </select>
                      </label>
                    )}
                    <label>
                      Nome na tela
                      <input value={s.name ?? ''} maxLength={26} onChange={(e) => set(i, { name: e.target.value })} className={FIELD} />
                    </label>
                  </>
                )}
                {s.type === 'momento' && (
                  <label>
                    Onde
                    <select
                      value={String(s.place)}
                      onChange={(e) => set(i, { place: /^\d+$/.test(e.target.value) ? Number(e.target.value) : e.target.value })}
                      className={FIELD}
                    >
                      {plots.map((x, n) => (
                        <option key={n} value={n + 1}>
                          {x.name || `Lugar ${n + 1}`}
                        </option>
                      ))}
                      {o.places.map((x) => (
                        <option key={x.value} value={x.value}>
                          {x.label}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                {(s.type === 'gancho' || s.type === 'momento') && (
                  <label className="col-span-2">
                    Texto na tela (uma linha por texto)
                    <textarea
                      value={(s.lines ?? []).map((l) => l.text).join('\n')}
                      rows={2}
                      onChange={(e) =>
                        set(i, {
                          lines: e.target.value
                            .split('\n')
                            .slice(0, 4)
                            .map((text, n) => ({ ...(s.lines?.[n] ?? { color: 'branco', big: false }), text })),
                        })
                      }
                      className={FIELD}
                    />
                  </label>
                )}
                {(s.type === 'pedaco' || s.type === 'momento') && !!initial.scenes.some((x) => x.value) && (
                  <label>
                    Valor no placar
                    <input
                      type="number"
                      value={s.value ?? 0}
                      onChange={(e) => set(i, { value: Number(e.target.value) || 0 })}
                      className={FIELD}
                    />
                  </label>
                )}
                {s.type === 'pergunta' && (
                  <label className="col-span-2">
                    Pergunta na tela
                    <input value={s.text ?? ''} maxLength={32} onChange={(e) => set(i, { text: e.target.value })} className={FIELD} />
                  </label>
                )}
                <label>
                  Hora
                  <select value={s.time} onChange={(e) => set(i, { time: e.target.value })} className={FIELD}>
                    {o.times.map((x) => (
                      <option key={x.value} value={x.value}>
                        {x.label}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Clima
                  <select value={s.weather} onChange={(e) => set(i, { weather: e.target.value })} className={FIELD}>
                    {o.weathers.map((x) => (
                      <option key={x.value} value={x.value}>
                        {x.label}
                      </option>
                    ))}
                  </select>
                </label>
              </div>
              {cast.length > 0 && (
                <Acts
                  acts={s.acts ?? []}
                  cast={cast}
                  parts={s.narration.split('|').length}
                  opts={o}
                  onChange={(acts) => set(i, { acts })}
                />
              )}
            </div>
          </article>
        ))}
      </div>
      <p className="text-[11px] text-slate-500">
        A barra | na narração marca o instante em que o próximo texto, valor ou ação acontece. As prévias mudam ao salvar.
      </p>
      {p.script_warnings.map((w) => (
        <p key={w} className="text-xs text-amber-300/90">
          ⚠ {w}
        </p>
      ))}
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          disabled={busy || rendering || !edited}
          onClick={() => onSave(d)}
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
      </div>
    </div>
  )
}
