import { useState } from 'react'
import type { AnimationProject, Novela, NovelaScene, StudioOptions } from '../../types/studio'
import { FlowAccount } from './FlowAccount'

const FIELD = 'w-full rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-100'
const TABS = [
  ['cenas', 'Cenas e falas'],
  ['elenco', 'Personagens'],
] as const
type Tab = (typeof TABS)[number][0]
type Draft = { source: number; lines: { who: string; text: string }[]; mood: string; context: string }

const words = (lines: { text: string }[]) => lines.reduce((n, q) => n + q.text.split(/\s+/).filter(Boolean).length, 0)
const drafts = (scenes: NovelaScene[]): Draft[] =>
  scenes.map((s, i) => ({ source: i, mood: s.mood, context: s.context, lines: s.lines.map((q) => ({ who: q.who, text: q.text })) }))

function Media({ base, scene, name }: { base: string; scene: NovelaScene; name: string }) {
  const box = 'aspect-[9/16] w-28 shrink-0 rounded-md border border-slate-800 bg-slate-950 object-cover'
  if (scene.clip)
    return (
      <video
        key={scene.clip}
        src={`${base}/clip/${scene.clip}`}
        poster={scene.image ? `${base}/image/${scene.image}` : undefined}
        controls
        playsInline
        preload="none"
        aria-label={name}
        className={box}
      />
    )
  if (scene.image) return <img src={`${base}/image/${scene.image}`} alt={name} loading="lazy" className={box} />
  return <div className={`${box} grid place-items-center p-2 text-center text-[10px] text-slate-500`}>Sem imagem ainda</div>
}

/** Frutas realistas: revisar falas, conferir as imagens (grátis) e refazer cenas antes de gastar créditos. */
export function NovelaEditor({
  p,
  initial,
  opts,
  busy,
  onSave,
  onApprove,
  onImages,
  onRedo,
}: {
  p: AnimationProject
  initial: Novela
  opts: StudioOptions
  busy: boolean
  onSave: (scenes: Draft[]) => void
  onApprove: () => void
  onImages: () => void
  onRedo: (index: number, wish: string) => void
}) {
  const [tab, setTab] = useState<Tab>('cenas')
  const [scenes, setScenes] = useState(() => drafts(initial.scenes))
  const [wishes, setWishes] = useState<Record<number, string>>({})
  const rendering = p.render.status === 'queued' || p.render.status === 'rendering'
  const edited = JSON.stringify(scenes) !== JSON.stringify(drafts(initial.scenes))
  const locked = busy || rendering
  const base = `/api/v1/animations/${p.id}/novela`
  const name = (id: string) => initial.cast.find((c) => c.id === id)?.name ?? id
  const set = (i: number, patch: Partial<Draft>) => setScenes(scenes.map((s, j) => (j === i ? { ...s, ...patch } : s)))
  const empty = scenes.some((s) => s.lines.some((q) => !q.text.trim()))

  return (
    <div className="space-y-4">
      <div className="rounded-lg border border-violet-500/30 bg-violet-500/5 p-3 text-sm">
        <p className="text-slate-200">{initial.premise}</p>
        <p className="mt-1 text-xs text-slate-400">
          Parte {initial.part} · {initial.scenes.length} cenas · ~{initial.seconds} s ·{' '}
          {initial.credits > 0 ? `${initial.credits} créditos do Flow para gerar o vídeo` : 'clipes prontos, sem gastar créditos'}
        </p>
      </div>
      <FlowAccount working={locked} />

      <div role="tablist" aria-label="Partes da história" className="flex gap-1 overflow-x-auto border-b border-slate-800">
        {TABS.map(([k, label]) => (
          <button
            key={k}
            type="button"
            role="tab"
            aria-selected={tab === k}
            onClick={() => setTab(k)}
            className={`-mb-px whitespace-nowrap border-b-2 px-3 py-2 text-sm ${tab === k ? 'border-rose-500 text-white' : 'border-transparent text-slate-400 hover:text-slate-200'}`}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === 'elenco' && (
        <ul className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {initial.cast.map((c) => (
            <li key={c.id} className="rounded-xl border border-slate-800 bg-slate-900/50 p-2 text-center text-sm">
              {c.image ? (
                <img src={`${base}/image/${c.image}`} alt={c.name} loading="lazy" className="aspect-[9/16] w-full rounded-md object-cover" />
              ) : (
                <div className="grid aspect-[9/16] w-full place-items-center rounded-md bg-slate-950 p-2 text-xs text-slate-500">Sem imagem ainda</div>
              )}
              <p className="mt-2 font-medium text-slate-100">{c.name}</p>
              <p className="text-xs text-slate-400">{c.fruit}</p>
            </li>
          ))}
        </ul>
      )}

      {tab === 'cenas' && (
        <ol className="space-y-3">
          {scenes.map((d, i) => {
            const s = initial.scenes[d.source]
            const n = words(d.lines)
            return (
              <li key={d.source} className="flex gap-3 rounded-xl border border-slate-800 bg-slate-900/50 p-3">
                <Media base={base} scene={s} name={`Cena ${i + 1}`} />
                <div className="min-w-0 flex-1 space-y-2">
                  <div className="flex items-baseline justify-between gap-2 text-xs">
                    <span className="font-semibold text-slate-200">Cena {i + 1}</span>
                    <span className={n > opts.novela.max_words ? 'text-rose-300' : 'text-slate-500'}>
                      {n}/{opts.novela.max_words} palavras
                    </span>
                  </div>
                  <p className="text-xs text-slate-400">{s.summary}</p>
                  <label className="block text-xs text-slate-400">
                    Texto na tela (contexto)
                    <input
                      value={d.context}
                      maxLength={80}
                      disabled={locked}
                      placeholder="Ex.: 3 meses depois, na feira"
                      onChange={(e) => set(i, { context: e.target.value })}
                      className={`mt-1 ${FIELD}`}
                    />
                  </label>
                  {d.lines.map((q, k) => (
                    <div key={k} className="flex flex-col gap-1 sm:flex-row">
                      <select
                        aria-label={`Quem diz a fala ${k + 1} da cena ${i + 1}`}
                        value={q.who}
                        disabled={locked}
                        onChange={(e) => set(i, { lines: d.lines.map((x, j) => (j === k ? { ...x, who: e.target.value } : x)) })}
                        className={`${FIELD} sm:w-32`}
                      >
                        {[s.left, s.right].filter(Boolean).map((id) => (
                          <option key={id} value={id}>
                            {name(id)}
                          </option>
                        ))}
                      </select>
                      <input
                        aria-label={`Fala ${k + 1} da cena ${i + 1}`}
                        value={q.text}
                        maxLength={160}
                        disabled={locked}
                        onChange={(e) => set(i, { lines: d.lines.map((x, j) => (j === k ? { ...x, text: e.target.value } : x)) })}
                        className="min-w-0 flex-1 rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-sm"
                      />
                    </div>
                  ))}
                  {s.problem && <p className="text-xs text-amber-300">⚠ Confira esta cena: {s.problem}.</p>}
                  <details className="text-xs text-slate-400">
                    <summary className="cursor-pointer hover:text-slate-200">Mudar esta cena</summary>
                    <div className="mt-2 flex flex-wrap items-end gap-2">
                      <label className="min-w-0 flex-1 basis-52">
                        O que mudar (vazio = mesma cena, outra imagem)
                        <input
                          value={wishes[d.source] ?? ''}
                          maxLength={300}
                          placeholder="Ex.: passar na cozinha, com ela sorrindo"
                          onChange={(e) => setWishes({ ...wishes, [d.source]: e.target.value })}
                          className={`mt-1 ${FIELD}`}
                        />
                      </label>
                      <button
                        type="button"
                        disabled={locked || edited}
                        onClick={() => onRedo(d.source, (wishes[d.source] ?? '').trim())}
                        className="rounded-md bg-violet-600 px-3 py-1.5 font-semibold text-white hover:bg-violet-500 disabled:opacity-50"
                      >
                        Refazer cena
                      </button>
                      <label>
                        Trilha
                        <select value={d.mood} disabled={locked} onChange={(e) => set(i, { mood: e.target.value })} className={`mt-1 ${FIELD}`}>
                          {opts.novela.moods.map((m) => (
                            <option key={m.value} value={m.value}>
                              {m.label}
                            </option>
                          ))}
                        </select>
                      </label>
                      {scenes.length > 1 && (
                        <button
                          type="button"
                          disabled={locked}
                          onClick={() => setScenes(scenes.filter((_, j) => j !== i))}
                          className="py-1.5 hover:text-rose-300 disabled:opacity-50"
                        >
                          Remover
                        </button>
                      )}
                    </div>
                    {s.clip && (
                      <p className="mt-1">O clipe atual sai da história; o novo gasta {initial.clip_cost} créditos quando você gerar o vídeo.</p>
                    )}
                  </details>
                </div>
              </li>
            )
          })}
        </ol>
      )}

      {p.script_warnings.map((w) => (
        <p key={w} className="text-xs text-amber-300/90">
          ⚠ {w}
        </p>
      ))}
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          disabled={locked || !edited || empty}
          onClick={() => onSave(scenes)}
          className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium hover:bg-slate-700 disabled:opacity-50"
        >
          Salvar alterações
        </button>
        {initial.missing_images > 0 && (
          <button
            type="button"
            disabled={locked || edited}
            onClick={onImages}
            className="rounded-lg border border-violet-500/60 px-3 py-1.5 text-xs font-medium text-violet-200 hover:bg-violet-500/10 disabled:opacity-50"
          >
            Ver as imagens antes (0 créditos)
          </button>
        )}
        <button
          type="button"
          disabled={locked || edited || !!p.script_approved_at}
          onClick={onApprove}
          className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
        >
          {p.script_approved_at ? '✓ Aprovada' : 'Aprovar história'}
        </button>
        {edited && <span className="text-xs text-amber-300">Há alterações não salvas.</span>}
      </div>
    </div>
  )
}
