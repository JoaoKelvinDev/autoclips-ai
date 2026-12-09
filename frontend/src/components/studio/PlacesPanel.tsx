import type { PlaceStatus, StoryPlace } from '../../types/studio'

const btn =
  'rounded-md border border-slate-700 px-2 py-0.5 text-[11px] text-slate-300 hover:bg-slate-800 disabled:opacity-40'

const STATUS: Record<PlaceStatus['status'], { text: string; cls: string }> = {
  ready: { text: '✓ desenhado', cls: 'text-emerald-300' },
  drawing: { text: '✏️ desenhando…', cls: 'text-violet-300' },
  pending: { text: 'na fila', cls: 'text-slate-400' },
  failed: { text: '⚠ falhou', cls: 'text-rose-300' },
}

function newId(places: StoryPlace[]) {
  for (let n = 1; ; n++) {
    const id = `l${n}`
    if (!places.some((p) => p.id === id)) return id
  }
}

/** Lugares da história: a IA desenha cada um sob medida; o mesmo lugar reaparece igual nas cenas. */
export function PlacesPanel({
  projectId,
  places,
  saved,
  status,
  aiReady,
  busy,
  onChange,
  onRedraw,
  onDrawAll,
}: {
  projectId: string
  places: StoryPlace[]
  saved: StoryPlace[]
  status: PlaceStatus[]
  aiReady: boolean
  busy: boolean
  onChange: (places: StoryPlace[]) => void
  onRedraw: (id: string) => void
  onDrawAll: () => void
}) {
  const set = (i: number, patch: Partial<StoryPlace>) => onChange(places.map((p, j) => (j === i ? { ...p, ...patch } : p)))
  const missing = status.some((s) => s.status === 'pending' || s.status === 'failed')
  return (
    <div className="rounded-lg border border-slate-800 p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm font-medium">Lugares da história</p>
        {aiReady && missing && (
          <button type="button" className={btn} disabled={busy} onClick={onDrawAll}>
            ✏️ Desenhar os que faltam
          </button>
        )}
      </div>
      <p className="mt-1 text-xs text-slate-500">
        {aiReady
          ? 'A IA desenha cada lugar de acordo com a descrição. Quando a história volta a um lugar, o desenho é o mesmo. Enquanto o desenho não fica pronto, a cena usa o cenário pronto mais parecido.'
          : 'Configure o Gemini (GEMINI_API_KEY) para a IA desenhar os lugares. Sem ele, cada cena usa o cenário pronto escolhido.'}
      </p>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        {places.map((pl, i) => {
          const st = status.find((s) => s.id === pl.id)
          const unchanged = saved.some(
            (s) => s.id === pl.id && s.description === pl.description && (s.variant ?? 0) === (pl.variant ?? 0),
          )
          const state = unchanged ? st : undefined
          return (
            <div key={pl.id} className="flex gap-2 rounded-md border border-slate-800 bg-slate-950/40 p-2">
              <div className="flex h-32 w-[72px] shrink-0 items-center justify-center overflow-hidden rounded border border-slate-800 bg-slate-900 text-center text-[10px] text-slate-500">
                {state?.status === 'ready' ? (
                  <img
                    src={`/api/v1/animations/${projectId}/places/${pl.id}/preview?v=${state.art}`}
                    alt={`Desenho do lugar ${pl.name}`}
                    className="h-full w-full object-cover"
                    loading="lazy"
                  />
                ) : (
                  <span className="px-1">{unchanged ? STATUS[st?.status ?? 'pending'].text : 'salve para desenhar'}</span>
                )}
              </div>
              <div className="min-w-0 flex-1 space-y-1 text-xs text-slate-400">
                <div className="flex items-center gap-1">
                  <input
                    value={pl.name}
                    maxLength={40}
                    onChange={(e) => set(i, { name: e.target.value })}
                    className="w-full rounded-md border border-slate-700 bg-slate-900 px-2 py-0.5 text-xs font-medium text-slate-100"
                    aria-label="Nome do lugar"
                  />
                  <button
                    type="button"
                    className={`${btn} hover:text-rose-300`}
                    onClick={() => onChange(places.filter((_, j) => j !== i))}
                    aria-label={`Remover o lugar ${pl.name}`}
                  >
                    ✕
                  </button>
                </div>
                <textarea
                  value={pl.description}
                  rows={3}
                  maxLength={500}
                  onChange={(e) => set(i, { description: e.target.value })}
                  placeholder="O que tem no lugar: móveis, objetos, plantas, cores… (sem pessoas)"
                  className="w-full rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-100"
                  aria-label={`Descrição do lugar ${pl.name}`}
                />
                <div className="flex flex-wrap items-center gap-2">
                  {state && <span className={STATUS[state.status].cls}>{STATUS[state.status].text}</span>}
                  {aiReady && unchanged && state?.status !== 'drawing' && (
                    <button type="button" className={btn} disabled={busy} onClick={() => onRedraw(pl.id)}>
                      ↻ Gerar outro
                    </button>
                  )}
                </div>
                {state?.status === 'failed' && state.error && (
                  <p className="text-[10px] text-rose-300/80">{state.error}</p>
                )}
              </div>
            </div>
          )
        })}
      </div>
      <button
        type="button"
        className={`${btn} mt-2`}
        onClick={() => onChange([...places, { id: newId(places), name: 'Novo lugar', description: '', variant: 0 }])}
      >
        + lugar
      </button>
    </div>
  )
}
