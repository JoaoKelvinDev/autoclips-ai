import { useState } from 'react'
import type { CastView, Look, PlaceStatus, Story, StoryBeat, StoryLine, StudioOptions } from '../../types/studio'
import { CastPanel } from './CastPanel'
import { PlacesPanel } from './PlacesPanel'

const WPS = 2.6
const NARRATOR = 'narrator'
const MAX_CAST = 3

/** Mesma conta do backend (storyboard.story_line_scene): mínimo de 2,5 s por fala. */
function lineSeconds(text: string) {
  return Math.max(2.5, text.split(/\s+/).filter(Boolean).length / WPS + 0.5)
}

export function estimateStorySeconds(story: Story) {
  let total = story.beats.reduce((acc, b) => acc + b.lines.reduce((a, l) => a + lineSeconds(l.text), 0), 0)
  if (story.episode && story.beats.length) {
    const ep = story.episode
    const open = [story.series, ep.number ? `Episódio ${ep.number}` : '', ep.title].filter(Boolean).join('. ')
    total += lineSeconds(open) + lineSeconds('Continua...')
  }
  return total
}

const sel = 'mt-1 w-full rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-100'
const btn =
  'rounded-md border border-slate-700 px-2 py-0.5 text-[11px] text-slate-300 hover:bg-slate-800 disabled:opacity-40'

function move<T>(list: T[], i: number, delta: number): T[] {
  const j = i + delta
  if (j < 0 || j >= list.length) return list
  const out = [...list]
  ;[out[i], out[j]] = [out[j], out[i]]
  return out
}

function newKey(story: Story) {
  for (let n = 1; ; n++) {
    const k = `p${n}`
    if (!story.cast.some((c) => c.key === k)) return k
  }
}

function LineEditor({
  line,
  story,
  opts,
  onChange,
  onMove,
  onRemove,
  first,
  last,
}: {
  line: StoryLine
  story: Story
  opts: StudioOptions
  onChange: (l: StoryLine) => void
  onMove: (delta: number) => void
  onRemove: () => void
  first: boolean
  last: boolean
}) {
  const set = (patch: Partial<StoryLine>) => onChange({ ...line, ...patch })
  const layout = line.layout || 'dialogue'
  const sfx = line.sfx ?? []
  const speakerName = story.cast.find((c) => c.key === line.speaker)?.name ?? 'Narrador'
  return (
    <div className="rounded-lg border border-slate-800 bg-slate-950/40 p-3">
      <div className="flex flex-wrap items-end gap-2 text-xs text-slate-400">
        <label className="min-w-28 flex-1">
          Quem fala
          <select value={line.speaker} onChange={(e) => set({ speaker: e.target.value })} className={sel}>
            <option value={NARRATOR}>Narrador</option>
            {story.cast.map((c) => (
              <option key={c.key} value={c.key}>
                {c.name || '(sem nome)'}
              </option>
            ))}
          </select>
        </label>
        <label className="min-w-36 flex-1">
          Tipo
          <select value={layout} onChange={(e) => set({ layout: e.target.value })} className={sel}>
            {opts.story.line_layouts.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </label>
        <span className="flex gap-1 pb-0.5">
          <button type="button" className={btn} disabled={first} onClick={() => onMove(-1)} aria-label="Subir fala">
            ↑
          </button>
          <button type="button" className={btn} disabled={last} onClick={() => onMove(1)} aria-label="Descer fala">
            ↓
          </button>
          <button type="button" className={`${btn} hover:text-rose-300`} onClick={onRemove} aria-label="Remover fala">
            ✕
          </button>
        </span>
      </div>
      <label className="mt-2 block text-xs text-slate-400">
        {line.speaker === NARRATOR ? 'Narração' : `Fala de ${speakerName}`}
        <span className="float-right text-slate-500">~{lineSeconds(line.text).toFixed(1)} s</span>
        <textarea
          value={line.text}
          rows={2}
          maxLength={300}
          onChange={(e) => set({ text: e.target.value })}
          className="mt-1 w-full rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-sm text-slate-100"
        />
      </label>

      {layout === 'dialogue' && story.cast.length > 0 && (
        <div className="mt-2 grid grid-cols-2 gap-2 text-xs text-slate-400 sm:grid-cols-3">
          {story.cast.map((c) => (
            <label key={c.key}>
              Expressão de {c.name || '…'}
              <select
                value={line.emotions?.[c.key] ?? 'neutral'}
                onChange={(e) =>
                  set({
                    emotions: {
                      ...(line.emotions ?? {}),
                      [c.key]: e.target.value,
                    },
                  })
                }
                className={sel}
              >
                {opts.story.emotions.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
          ))}
          {story.cast.length > 2 && (
            <label className="col-span-2 sm:col-span-3">
              Em cena (até 2)
              <span className="mt-1 flex flex-wrap gap-2">
                {story.cast.map((c) => {
                  const show = line.show ?? story.cast.slice(0, 2).map((x) => x.key)
                  const on = show.includes(c.key)
                  return (
                    <button
                      key={c.key}
                      type="button"
                      onClick={() =>
                        set({
                          show: on ? show.filter((k) => k !== c.key) : [...show, c.key].slice(-2),
                        })
                      }
                      className={`rounded-full border px-2 py-0.5 ${on ? 'border-rose-500 text-white' : 'border-slate-700'}`}
                    >
                      {c.name || '…'}
                    </button>
                  )
                })}
              </span>
            </label>
          )}
        </div>
      )}

      {layout === 'phone_message' && (
        <div className="mt-2 grid grid-cols-2 gap-2 text-xs text-slate-400 sm:grid-cols-4">
          <label className="col-span-2">
            Mensagem na tela
            <input
              value={line.message ?? ''}
              maxLength={140}
              onChange={(e) => set({ message: e.target.value })}
              className={sel}
            />
          </label>
          <label>
            Quem mandou
            <input
              value={line.contact ?? ''}
              maxLength={40}
              placeholder="Número desconhecido"
              onChange={(e) => set({ contact: e.target.value })}
              className={sel}
            />
          </label>
          <label>
            Hora
            <input
              value={line.clock ?? ''}
              maxLength={5}
              placeholder="02:47"
              onChange={(e) => set({ clock: e.target.value })}
              className={sel}
            />
          </label>
        </div>
      )}

      {layout === 'prop_focus' && (
        <label className="mt-2 block text-xs text-slate-400">
          Objeto
          <select value={line.prop ?? 'phone'} onChange={(e) => set({ prop: e.target.value })} className={sel}>
            {opts.props
              .filter((p) => p.world === null)
              .map((p) => (
                <option key={p.value} value={p.value}>
                  {p.label}
                </option>
              ))}
          </select>
        </label>
      )}

      <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[11px] text-slate-400">
        <span>Som:</span>
        {opts.story.sfx.map((o) => {
          const on = sfx.includes(o.value)
          return (
            <button
              key={o.value}
              type="button"
              aria-pressed={on}
              onClick={() =>
                set({
                  sfx: on ? sfx.filter((x) => x !== o.value) : [...sfx, o.value],
                })
              }
              className={`rounded-full border px-2 py-0.5 ${on ? 'border-amber-400 text-amber-200' : 'border-slate-700'}`}
            >
              {o.label}
            </button>
          )
        })}
        <label className="ml-auto flex items-center gap-1">
          Texto na tela
          <input
            value={line.on_screen ?? ''}
            maxLength={40}
            onChange={(e) => set({ on_screen: e.target.value.toUpperCase() })}
            className="w-28 rounded-md border border-slate-700 bg-slate-900 px-2 py-0.5 text-xs text-slate-100"
          />
        </label>
      </div>
    </div>
  )
}

export function StoryEditor({
  projectId,
  initial,
  title,
  opts,
  busy,
  approved,
  problems,
  warnings,
  target,
  onSave,
  onApprove,
  onImprove,
  canImprove,
  placeStatus,
  onRedrawPlace,
  onDrawScenery,
  cast,
  onCastUpdate,
}: {
  projectId: string
  initial: Story
  title: string
  opts: StudioOptions
  busy: boolean
  approved: boolean
  problems: string[]
  warnings: string[]
  target: number
  onSave: (story: Story) => void
  onApprove: () => void
  onImprove: () => void
  canImprove: boolean
  placeStatus: PlaceStatus[]
  onRedrawPlace: (id: string) => void
  onDrawScenery: () => void
  cast: CastView[]
  onCastUpdate: (key: string, body: { look?: Partial<Look>; redraw?: boolean; description?: string }) => void
}) {
  const [story, setStory] = useState<Story>(initial)
  const [sample, setSample] = useState<{
    key: string | null
    error: string | null
  }>({ key: null, error: null })
  const edited = JSON.stringify(story) !== JSON.stringify(initial)
  const total = estimateStorySeconds(story)
  const characters = opts.characters.filter((c) => c.world === null)
  const ep = story.episode ?? { number: null, title: '', next: '', cta: '' }

  const setBeat = (i: number, b: StoryBeat) =>
    setStory({ ...story, beats: story.beats.map((x, j) => (j === i ? b : x)) })
  const setEp = (patch: Partial<typeof ep>) => setStory({ ...story, episode: { ...ep, ...patch } })

  const listen = async (key: string, voice: string) => {
    setSample({ key, error: null })
    const first = story.beats.flatMap((b) => b.lines).find((l) => l.speaker === key)?.text
    try {
      const res = await fetch(`/api/v1/animations/${projectId}/voice-preview`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Accept: 'application/json',
        },
        body: JSON.stringify({ voice, speed: 1, text: first || null }),
      })
      if (!res.ok) {
        const body = await res.json().catch(() => null)
        throw new Error(body?.error?.message ?? 'Não foi possível gerar a amostra.')
      }
      const url = URL.createObjectURL(await res.blob())
      const audio = new Audio(url)
      audio.onended = () => URL.revokeObjectURL(url)
      await audio.play()
      setSample({ key: null, error: null })
    } catch (err) {
      setSample({
        key: null,
        error: err instanceof Error ? err.message : 'Erro ao tocar a amostra.',
      })
    }
  }

  const voiceSelect = (value: string, onChange: (v: string) => void, key: string) => (
    <span className="mt-1 flex gap-1">
      <select value={value} onChange={(e) => onChange(e.target.value)} className={`${sel} mt-0`}>
        {opts.voices
          .filter((v) => v.available)
          .map((v) => (
            <option key={v.value} value={v.value}>
              {v.label}
            </option>
          ))}
      </select>
      <button
        type="button"
        disabled={sample.key !== null}
        onClick={() => void listen(key, value)}
        className={btn}
        aria-label="Ouvir a voz"
        title="Ouvir a voz"
      >
        {sample.key === key ? '…' : '▶'}
      </button>
    </span>
  )

  return (
    <div className="space-y-4">
      <div className="grid gap-2 text-xs text-slate-400 sm:grid-cols-4">
        <label className="sm:col-span-2">
          Série
          <input
            value={story.series}
            maxLength={60}
            placeholder={title}
            onChange={(e) => setStory({ ...story, series: e.target.value })}
            className={sel}
          />
        </label>
        <label>
          Episódio nº
          <input
            type="number"
            min={1}
            max={999}
            value={ep.number ?? ''}
            onChange={(e) => setEp({ number: e.target.value ? Number(e.target.value) : null })}
            className={sel}
          />
        </label>
        <label>
          Título do episódio
          <input value={ep.title} maxLength={60} onChange={(e) => setEp({ title: e.target.value })} className={sel} />
        </label>
        <label className="sm:col-span-2">
          Chamada do próximo (tela “CONTINUA…”)
          <input
            value={ep.next}
            maxLength={60}
            placeholder="Parte 2: o que ele escondia"
            onChange={(e) => setEp({ next: e.target.value })}
            className={sel}
          />
        </label>
        <label className="sm:col-span-2">
          Pedido ao público
          <input
            value={ep.cta}
            maxLength={60}
            placeholder="Comenta o que você faria!"
            onChange={(e) => setEp({ cta: e.target.value })}
            className={sel}
          />
        </label>
      </div>

      <PlacesPanel
        projectId={projectId}
        places={story.places ?? []}
        saved={initial.places ?? []}
        status={placeStatus}
        aiReady={opts.gemini_configured}
        busy={busy || edited}
        onChange={(places) =>
          setStory({
            ...story,
            places,
            beats: story.beats.map((b) => (b.place && !places.some((x) => x.id === b.place) ? { ...b, place: null } : b)),
          })
        }
        onRedraw={onRedrawPlace}
        onDrawAll={onDrawScenery}
      />

      <div className="rounded-lg border border-slate-800 p-3">
        <p className="text-sm font-medium">Elenco</p>
        <div className="mt-2 space-y-2">
          {story.cast.map((c, i) => (
            <div key={c.key} className="grid items-end gap-2 text-xs text-slate-400 sm:grid-cols-[1fr_1fr_1.4fr_auto]">
              <label>
                Nome
                <input
                  value={c.name}
                  maxLength={30}
                  onChange={(e) =>
                    setStory({
                      ...story,
                      cast: story.cast.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)),
                    })
                  }
                  className={sel}
                />
              </label>
              <label>
                Desenho
                <select
                  value={c.character}
                  onChange={(e) =>
                    setStory({
                      ...story,
                      cast: story.cast.map((x, j) => (j === i ? { ...x, character: e.target.value } : x)),
                    })
                  }
                  className={sel}
                >
                  {c.character.startsWith('look:') && <option value={c.character}>Montado pela história</option>}
                  {(initial.cast.find((x) => x.key === c.key)?.character ?? '').startsWith('look:') &&
                    !c.character.startsWith('look:') && (
                      <option value={initial.cast.find((x) => x.key === c.key)?.character}>Montado pela história</option>
                    )}
                  {characters.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Voz
                {voiceSelect(
                  c.voice,
                  (v) =>
                    setStory({
                      ...story,
                      cast: story.cast.map((x, j) => (j === i ? { ...x, voice: v } : x)),
                    }),
                  c.key,
                )}
              </label>
              <button
                type="button"
                className={`${btn} mb-1 hover:text-rose-300`}
                disabled={story.cast.length <= 1}
                onClick={() =>
                  setStory({
                    ...story,
                    cast: story.cast.filter((_, j) => j !== i),
                    beats: story.beats.map((b) => ({
                      ...b,
                      lines: b.lines.map((l) => (l.speaker === c.key ? { ...l, speaker: NARRATOR } : l)),
                    })),
                  })
                }
                aria-label={`Remover ${c.name}`}
              >
                ✕
              </button>
            </div>
          ))}
          <div className="grid items-end gap-2 text-xs text-slate-400 sm:grid-cols-[2fr_1.4fr_auto]">
            <button
              type="button"
              disabled={story.cast.length >= MAX_CAST}
              onClick={() =>
                setStory({
                  ...story,
                  cast: [
                    ...story.cast,
                    {
                      key: newKey(story),
                      name: '',
                      character: 'student',
                      voice: 'edge-thalita',
                    },
                  ],
                })
              }
              className={`${btn} mb-1 justify-self-start`}
            >
              + personagem
            </button>
            <label>
              Voz do narrador
              {voiceSelect(story.narrator_voice, (v) => setStory({ ...story, narrator_voice: v }), NARRATOR)}
            </label>
          </div>
          {sample.error && (
            <p role="alert" className="text-xs text-rose-300">
              {sample.error}
            </p>
          )}
        </div>
      </div>

      <CastPanel
        projectId={projectId}
        cast={cast}
        saved={initial.cast}
        opts={opts.looks}
        aiReady={opts.gemini_configured}
        busy={busy || edited}
        onUpdate={onCastUpdate}
      />

      {story.beats.map((b, bi) => (
        <div key={bi} className="space-y-2 rounded-lg border border-slate-800 p-3">
          <div className="flex flex-wrap items-end gap-2 text-xs text-slate-400">
            <span className="pb-1 text-sm font-medium text-slate-200">Cena {bi + 1}</span>
            <label className="min-w-36 flex-1">
              Lugar
              <select
                value={b.place ?? ''}
                onChange={(e) => setBeat(bi, { ...b, place: e.target.value || null })}
                className={sel}
              >
                <option value="">— só cenário pronto —</option>
                {(story.places ?? []).map((pl) => (
                  <option key={pl.id} value={pl.id}>
                    {pl.name || pl.id}
                  </option>
                ))}
              </select>
            </label>
            <label className="min-w-24">
              Hora
              <select
                value={b.time ?? 'day'}
                onChange={(e) => setBeat(bi, { ...b, time: e.target.value })}
                className={sel}
              >
                {opts.story.times.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="min-w-24">
              Clima
              <select
                value={b.weather ?? 'clear'}
                onChange={(e) => setBeat(bi, { ...b, weather: e.target.value })}
                className={sel}
              >
                {opts.story.weathers.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="min-w-36 flex-1" title="Usado enquanto o desenho do lugar não fica pronto (ou se a IA falhar).">
              Cenário pronto (reserva)
              <select
                value={b.location}
                onChange={(e) => setBeat(bi, { ...b, location: e.target.value })}
                className={sel}
              >
                {opts.story.locations.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
            <span className="flex gap-1 pb-0.5">
              <button
                type="button"
                className={btn}
                disabled={bi === 0}
                onClick={() => setStory({ ...story, beats: move(story.beats, bi, -1) })}
                aria-label="Subir cena"
              >
                ↑
              </button>
              <button
                type="button"
                className={btn}
                disabled={bi === story.beats.length - 1}
                onClick={() => setStory({ ...story, beats: move(story.beats, bi, 1) })}
                aria-label="Descer cena"
              >
                ↓
              </button>
              <button
                type="button"
                className={`${btn} hover:text-rose-300`}
                disabled={story.beats.length <= 1}
                onClick={() => {
                  if (window.confirm(`Remover a cena ${bi + 1} e as falas dela?`))
                    setStory({
                      ...story,
                      beats: story.beats.filter((_, j) => j !== bi),
                    })
                }}
                aria-label="Remover cena"
              >
                ✕
              </button>
            </span>
          </div>
          {b.lines.map((l, li) => (
            <LineEditor
              key={li}
              line={l}
              story={story}
              opts={opts}
              first={li === 0}
              last={li === b.lines.length - 1}
              onChange={(nl) =>
                setBeat(bi, {
                  ...b,
                  lines: b.lines.map((x, j) => (j === li ? nl : x)),
                })
              }
              onMove={(d) => setBeat(bi, { ...b, lines: move(b.lines, li, d) })}
              onRemove={() => setBeat(bi, { ...b, lines: b.lines.filter((_, j) => j !== li) })}
            />
          ))}
          <button
            type="button"
            className={btn}
            onClick={() => {
              const prev = b.lines[b.lines.length - 1]?.speaker
              const next = story.cast.find((c) => c.key !== prev)?.key ?? NARRATOR
              setBeat(bi, {
                ...b,
                lines: [...b.lines, { speaker: next, layout: 'dialogue', text: '' }],
              })
            }}
          >
            + fala
          </button>
        </div>
      ))}
      <button
        type="button"
        className={btn}
        onClick={() =>
          setStory({
            ...story,
            beats: [
              ...story.beats,
              {
                location: story.beats[story.beats.length - 1]?.location ?? 'city/home',
                lines: [{ speaker: NARRATOR, layout: 'dialogue', text: '' }],
              },
            ],
          })
        }
      >
        + cena
      </button>

      <div className="flex flex-wrap items-center gap-2 border-t border-slate-800 pt-3">
        <span
          className={`text-xs ${Math.abs(total - target) > Math.max(10, target * 0.3) ? 'text-amber-300' : 'text-slate-500'}`}
        >
          Duração estimada ~{total.toFixed(0)} s (alvo {target} s)
        </span>
        <button
          type="button"
          disabled={busy || !edited}
          onClick={() => onSave(story)}
          className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium hover:bg-slate-700 disabled:opacity-50"
        >
          Salvar história
        </button>
        <button
          type="button"
          disabled={busy || edited || approved || problems.length > 0}
          onClick={onApprove}
          className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
        >
          {approved ? '✓ Aprovada' : 'Aprovar história'}
        </button>
        <button
          type="button"
          disabled={busy || edited || !canImprove}
          title={
            canImprove
              ? 'A IA amplia a história até a duração alvo: mais cenas, contexto, tensão e um gancho mais forte. Suas falas ficam.'
              : 'Configure o Gemini (GEMINI_API_KEY e SCRIPT_PROVIDER=gemini) para usar.'
          }
          onClick={onImprove}
          className="rounded-lg bg-violet-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-violet-500 disabled:opacity-50"
        >
          {busy ? 'Trabalhando…' : '✨ Melhorar com IA'}
        </button>
        {edited && <span className="text-xs text-amber-300/90">Alterações não salvas</span>}
      </div>
      {[...problems, ...warnings].map((w) => (
        <p key={w} className="text-xs text-amber-300/90">
          ⚠ {w}
        </p>
      ))}
    </div>
  )
}
