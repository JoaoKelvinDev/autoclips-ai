import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { formatTime } from '../lib/format'
import { ApiError, apiGet, apiPost, request } from '../services/api'
import type { AnimationProject, Scene, ScriptBlock, StudioOptions } from '../types/studio'

const ROLE: Record<string, string> = {
  hook: 'Gancho',
  context: 'Contexto',
  explanation: 'Explicação',
  impact: 'Por que importa',
  closing: 'Fechamento',
}
const CONF: Record<string, { text: string; cls: string }> = {
  corroborated: { text: 'confirmado por 2+ fontes', cls: 'text-emerald-300' },
  single_source: { text: 'fonte única', cls: 'text-amber-300' },
  unverified: { text: 'sem fonte', cls: 'text-rose-300' },
  user_provided: { text: 'texto do usuário', cls: 'text-slate-400' },
}
const WPS = 2.6

const json = (method: string, body?: unknown) => ({
  method,
  headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
  body: body === undefined ? undefined : JSON.stringify(body),
})

function SceneEditor({
  scene,
  opts,
  onSave,
  busy,
}: {
  scene: Scene
  opts: StudioOptions
  onSave: (id: string, data: Record<string, unknown>) => void
  busy: boolean
}) {
  const asset = (kind: string) =>
    scene.asset_requirements.find((a) => a.startsWith(`${kind}:`))?.split(':')[1] ?? ''
  const [d, setD] = useState({
    narration_text: scene.narration_text,
    on_screen_text: scene.on_screen_text ?? '',
    visual_description: scene.visual_description,
    duration_seconds: scene.duration_seconds,
    layout: scene.layout,
    transition: scene.transition ?? 'pop',
    character: asset('character'),
    prop: asset('prop'),
  })
  const need = d.narration_text.split(/\s+/).filter(Boolean).length / WPS
  const sel = 'mt-1 w-full rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-100'
  const isEnd = scene.layout === 'sources_end'
  return (
    <article className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
      <div className="flex items-center justify-between text-xs">
        <span className="font-semibold text-slate-200">Cena {scene.scene_index + 1}</span>
        <span className={need > d.duration_seconds + 0.3 ? 'text-rose-300' : 'text-slate-500'}>
          narração ~{need.toFixed(1)} s / cena {d.duration_seconds} s
        </span>
      </div>
      {isEnd ? (
        <p className="mt-2 text-sm text-slate-400">{scene.visual_description}</p>
      ) : (
        <>
          <textarea
            value={d.narration_text}
            onChange={(e) => setD({ ...d, narration_text: e.target.value })}
            rows={2}
            maxLength={600}
            className="mt-2 w-full rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-sm"
          />
          <div className="mt-2 grid grid-cols-2 gap-2 text-xs text-slate-400 sm:grid-cols-3">
            <label>
              Texto na tela
              <input
                value={d.on_screen_text}
                maxLength={40}
                onChange={(e) => setD({ ...d, on_screen_text: e.target.value.toUpperCase() })}
                className={sel}
              />
            </label>
            <label>
              Duração (s)
              <input
                type="number"
                min={1}
                max={30}
                step={0.5}
                value={d.duration_seconds}
                onChange={(e) => setD({ ...d, duration_seconds: Number(e.target.value) })}
                className={sel}
              />
            </label>
            <label>
              Layout
              <select value={d.layout} onChange={(e) => setD({ ...d, layout: e.target.value })} className={sel}>
                {opts.layouts
                  .filter((l) => l.value !== 'sources_end')
                  .map((l) => (
                    <option key={l.value} value={l.value}>
                      {l.label}
                    </option>
                  ))}
              </select>
            </label>
            <label>
              Personagem
              <select value={d.character} onChange={(e) => setD({ ...d, character: e.target.value })} className={sel}>
                <option value="">—</option>
                {opts.characters.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Objeto
              <select value={d.prop} onChange={(e) => setD({ ...d, prop: e.target.value })} className={sel}>
                <option value="">—</option>
                {opts.props.map((p) => (
                  <option key={p.value} value={p.value}>
                    {p.label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Transição
              <select value={d.transition} onChange={(e) => setD({ ...d, transition: e.target.value })} className={sel}>
                {opts.transitions.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <label className="mt-2 block text-xs text-slate-400">
            Descrição visual
            <input
              value={d.visual_description}
              maxLength={600}
              onChange={(e) => setD({ ...d, visual_description: e.target.value })}
              className={sel}
            />
          </label>
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              onSave(scene.id, {
                ...d,
                on_screen_text: d.on_screen_text || null,
                character: d.character || null,
                prop: d.prop || null,
              })
            }
            className="mt-3 rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium hover:bg-slate-700 disabled:opacity-50"
          >
            Salvar cena
          </button>
        </>
      )}
    </article>
  )
}

export function AnimationPage() {
  const { animationId = '' } = useParams()
  const navigate = useNavigate()
  const [p, setP] = useState<AnimationProject | null>(null)
  const [opts, setOpts] = useState<StudioOptions | null>(null)
  const [blocks, setBlocks] = useState<ScriptBlock[] | null>(null)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(() => {
    apiGet<AnimationProject>(`/animations/${animationId}`)
      .then((r) => {
        setP(r)
        setBlocks(r.script?.blocks ?? null)
      })
      .catch((err: unknown) => setError(err instanceof ApiError ? err.message : 'Erro inesperado.'))
  }, [animationId])

  useEffect(() => {
    load()
    apiGet<StudioOptions>('/animations/options').then(setOpts).catch(() => setOpts(null))
  }, [load])

  const act = async (fn: () => Promise<AnimationProject | unknown>, ok: string) => {
    setBusy(true)
    setMsg(null)
    try {
      const r = await fn()
      if (r && typeof r === 'object' && 'id' in (r as object)) {
        setP(r as AnimationProject)
        setBlocks((r as AnimationProject).script?.blocks ?? null)
      } else load()
      setMsg({ ok: true, text: ok })
    } catch (err) {
      setMsg({ ok: false, text: err instanceof ApiError ? err.message : 'Não foi possível concluir.' })
    } finally {
      setBusy(false)
    }
  }

  if (error) return <p role="alert" className="text-rose-300">{error}</p>
  if (!p || !opts) return <p className="text-sm text-slate-400">Carregando…</p>

  const sourceName = (id: string) => {
    const s = p.sources.find((x) => x.id === id)
    return s ? `${s.position + 1}. ${s.publisher ?? s.title.slice(0, 20)}` : '?'
  }
  const totalNarration = (blocks ?? []).reduce(
    (acc, b) => acc + b.narration.split(/\s+/).filter(Boolean).length / WPS,
    0,
  )
  const edited = JSON.stringify(blocks) !== JSON.stringify(p.script?.blocks ?? null)
  const step = !p.script ? 1 : !p.script_approved_at ? 2 : p.scenes.length === 0 ? 3 : 4

  return (
    <section className="mx-auto max-w-5xl space-y-6">
      <Link to="/studio" className="text-sm text-slate-400 hover:text-white">
        ← Studio
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">{p.title}</h1>
          <p className="mt-1 text-xs text-slate-500">
            {p.target_duration_seconds} s · {p.aspect_ratio} · estilo {p.visual_style} · criado {formatTime(p.created_at)}
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            if (window.confirm('Excluir este projeto de animação?')) {
              void act(async () => {
                await request(`/animations/${p.id}`, json('DELETE'))
                navigate('/studio')
              }, 'Excluído.')
            }
          }}
          className="rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-300 hover:text-rose-300"
        >
          Excluir
        </button>
      </div>

      <ol className="flex flex-wrap gap-2 text-xs">
        {['Fontes', 'Roteiro', 'Aprovação', 'Storyboard', 'Vídeo (0.7B)'].map((label, i) => (
          <li
            key={label}
            className={`rounded-full border px-3 py-1 ${
              i < step ? 'border-emerald-500/40 text-emerald-300' : i === step ? 'border-rose-500 text-white' : 'border-slate-700 text-slate-500'
            }`}
          >
            {i < step ? '✓ ' : ''}
            {label}
          </li>
        ))}
      </ol>

      {p.sensitive && (
        <p className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-3 text-sm text-amber-200">
          Assunto sensível (morte, violência, desastre…). Revise o roteiro com atenção redobrada e evite tom
          sensacionalista. O vídeo será ilustrado, nunca com aparência de filmagem real.
        </p>
      )}
      {msg && (
        <p role={msg.ok ? 'status' : 'alert'} className={`text-sm ${msg.ok ? 'text-emerald-300' : 'text-rose-300'}`}>
          {msg.text}
        </p>
      )}

      <details open={step <= 2} className="rounded-xl border border-slate-800 bg-slate-900/40 p-4">
        <summary className="cursor-pointer font-medium">Fontes ({p.sources.length})</summary>
        <ol className="mt-3 space-y-2 text-sm">
          {p.sources.map((s) => (
            <li key={s.id}>
              <span className="text-slate-500">{s.position + 1}.</span>{' '}
              {s.url ? (
                <a href={s.url} target="_blank" rel="noopener noreferrer" className="text-slate-100 hover:text-rose-200">
                  {s.title}
                </a>
              ) : (
                <span className="text-slate-100">{s.title}</span>
              )}
              <span className="text-xs text-slate-500">
                {' '}
                · {s.publisher}
                {s.published_at && ` · ${formatTime(s.published_at)}`}
              </span>
            </li>
          ))}
        </ol>
      </details>

      <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/40 p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="font-medium">Roteiro</p>
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              if (!p.script || window.confirm('Gerar de novo substitui o roteiro atual e o storyboard. Continuar?'))
                void act(() => apiPost<AnimationProject>(`/animations/${p.id}/script`, {}), 'Roteiro gerado.')
            }}
            className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold hover:bg-rose-500 disabled:opacity-50"
          >
            {p.script ? 'Gerar de novo' : 'Gerar roteiro'}
          </button>
        </div>
        {!p.script && (
          <p className="text-sm text-slate-400">
            {opts.script_provider === 'gemini'
              ? 'O roteiro será escrito com IA (Gemini) usando só as fontes acima.'
              : 'Roteiro local (sem IA): usa as manchetes reais com atribuição ou o seu texto. Você edita antes de aprovar.'}
          </p>
        )}
        {p.script?.notes.map((n) => (
          <p key={n} className="text-xs text-slate-400">
            ⓘ {n}
          </p>
        ))}
        {blocks?.map((b, i) => (
          <div key={b.id} className="rounded-lg border border-slate-800 p-3">
            <div className="flex items-center justify-between text-xs">
              <span className="font-semibold text-rose-300">{ROLE[b.role] ?? b.role}</span>
              <span className="text-slate-500">
                ~{(b.narration.split(/\s+/).filter(Boolean).length / WPS).toFixed(1)} s
              </span>
            </div>
            <textarea
              value={b.narration}
              rows={3}
              maxLength={1500}
              onChange={(e) => setBlocks(blocks.map((x, j) => (j === i ? { ...x, narration: e.target.value } : x)))}
              placeholder={b.uncertainty ?? 'Escreva a narração deste bloco'}
              className="mt-2 w-full rounded-md border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm"
            />
            {b.uncertainty && b.narration && <p className="mt-1 text-xs text-amber-300/90">⚠ {b.uncertainty}</p>}
            {b.claims.length > 0 && (
              <ul className="mt-2 space-y-0.5 text-[11px]">
                {b.claims.map((c, k) => (
                  <li key={k} className="text-slate-400">
                    <span className={CONF[c.confidence]?.cls}>● {CONF[c.confidence]?.text ?? c.confidence}</span>{' '}
                    {c.source_reference_ids.map(sourceName).join(', ')}
                  </li>
                ))}
              </ul>
            )}
          </div>
        ))}
        {blocks && (
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs text-slate-500">
              Narração total ~{totalNarration.toFixed(0)} s (alvo {p.target_duration_seconds} s)
            </span>
            <button
              type="button"
              disabled={busy || !edited}
              onClick={() =>
                void act(
                  () => request<AnimationProject>(`/animations/${p.id}/script`, json('PATCH', { blocks })),
                  'Roteiro salvo. Aprove para seguir.',
                )
              }
              className="rounded-lg bg-slate-800 px-3 py-1.5 text-xs font-medium hover:bg-slate-700 disabled:opacity-50"
            >
              Salvar alterações
            </button>
            <button
              type="button"
              disabled={busy || edited || !!p.script_approved_at || p.script_problems.length > 0}
              onClick={() =>
                void act(() => apiPost<AnimationProject>(`/animations/${p.id}/script/approve`, {}), 'Roteiro aprovado.')
              }
              className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
            >
              {p.script_approved_at ? '✓ Aprovado' : 'Aprovar roteiro'}
            </button>
          </div>
        )}
        {[...p.script_problems, ...p.script_warnings].map((w) => (
          <p key={w} className="text-xs text-amber-300/90">
            ⚠ {w}
          </p>
        ))}
      </div>

      {p.script_approved_at && (
        <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/40 p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="font-medium">
              Storyboard {p.scenes.length > 0 && `(${p.scenes.length} cenas · ${p.total_scene_seconds} s)`}
            </p>
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                void act(() => apiPost<AnimationProject>(`/animations/${p.id}/storyboard`, {}), 'Storyboard criado.')
              }
              className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold hover:bg-rose-500 disabled:opacity-50"
            >
              {p.scenes.length ? 'Refazer storyboard' : 'Criar storyboard'}
            </button>
          </div>
          {p.scene_problems.map((w) => (
            <p key={w} className="text-xs text-amber-300/90">
              ⚠ {w}
            </p>
          ))}
          <div className="grid gap-3 md:grid-cols-2">
            {p.scenes.map((s) => (
              <SceneEditor
                key={`${s.id}-${s.duration_seconds}-${s.layout}-${s.on_screen_text}`}
                scene={s}
                opts={opts}
                busy={busy}
                onSave={(id, data) =>
                  void act(
                    () => request<AnimationProject>(`/animations/${p.id}/scenes/${id}`, json('PATCH', data)),
                    'Cena salva.',
                  )
                }
              />
            ))}
          </div>
          {p.scenes.length > 0 && (
            <p className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3 text-xs text-amber-200">
              Próxima entrega (0.7B): narração local, personagens desenhados no estilo cartoon 2D e o render do vídeo
              com legenda amarela palavra por palavra e tela final de fontes. Custo estimado: R$ 0 (tudo local).
            </p>
          )}
        </div>
      )}
    </section>
  )
}
