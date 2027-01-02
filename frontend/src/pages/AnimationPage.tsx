import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { formatTime } from '../lib/format'
import { ApiError, apiGet, apiPost, request } from '../services/api'
import { BrickEditor, type BrickTab } from '../components/studio/BrickEditor'
import { DioramaEditor } from '../components/studio/DioramaEditor'
import { LinkPanel } from '../components/studio/LinkPanel'
import { NovelaEditor } from '../components/studio/NovelaEditor'
import { StoryEditor } from '../components/studio/StoryEditor'
import { StudioPublishBox } from '../components/studio/StudioPublishBox'
import type { AnimationProject, RenderState, Scene, ScriptBlock, StudioOptions } from '../types/studio'
import { PhonePublish } from '../components/PhonePublish'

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

const ACTIVE = ['queued', 'rendering']

function ScenePreview({ projectId, scene, theme }: { projectId: string; scene: Scene; theme: string }) {
  // A chave muda quando a cena muda: o navegador busca uma prévia nova.
  const v = encodeURIComponent(
    [theme, scene.location ?? '', scene.layout, scene.on_screen_text, scene.transition, scene.asset_requirements.join(','), scene.narration_text.length].join('|'),
  )
  return (
    <img
      src={`/api/v1/animations/${projectId}/scenes/${scene.id}/preview?v=${v}`}
      alt={`Prévia da cena ${scene.scene_index + 1}`}
      loading="lazy"
      width={108}
      height={192}
      className="h-48 w-[108px] shrink-0 rounded-md border border-slate-800 bg-slate-950 object-cover"
    />
  )
}

function RenderPanel({
  p,
  opts,
  busy,
  onRender,
  onCancel,
  onTheme,
}: {
  p: AnimationProject
  opts: StudioOptions
  busy: boolean
  onRender: (cfg: {
    caption_style: string
    voice: string
    speed: number
    music: string
    music_volume: string
    sfx: boolean
  }) => void
  onCancel: () => void
  onTheme: (theme: string) => void
}) {
  const r: RenderState = p.render
  const [style, setStyle] = useState(r.caption_style || opts.default_caption_style)
  const [voice, setVoice] = useState(r.voice || opts.default_voice)
  const [speed, setSpeed] = useState(r.speed || 1)
  const [sample, setSample] = useState<{ busy: boolean; error: string | null }>({ busy: false, error: null })
  const [music, setMusic] = useState(r.music || opts.default_music)
  const [musicVolume, setMusicVolume] = useState(r.music_volume || 'low')
  const [sfx, setSfx] = useState(r.sfx ?? true)
  const [musicAudio, setMusicAudio] = useState<HTMLAudioElement | null>(null)

  const toggleMusic = () => {
    if (musicAudio) {
      musicAudio.pause()
      setMusicAudio(null)
      return
    }
    if (music === 'none') return
    const audio = new Audio(`/api/v1/animations/music-preview?music=${encodeURIComponent(music)}`)
    audio.volume = 0.6
    audio.onended = () => setMusicAudio(null)
    audio.play().then(() => setMusicAudio(audio)).catch(() => setMusicAudio(null))
  }
  const active = ACTIVE.includes(r.status)
  const voiceInfo = opts.voices.find((v) => v.value === voice)

  const listen = async () => {
    setSample({ busy: true, error: null })
    try {
      const res = await fetch(`/api/v1/animations/${p.id}/voice-preview`, json('POST', { voice, speed }))
      if (!res.ok) {
        const body = await res.json().catch(() => null)
        throw new Error(body?.error?.message ?? 'Não foi possível gerar a amostra.')
      }
      const url = URL.createObjectURL(await res.blob())
      const audio = new Audio(url)
      audio.onended = () => URL.revokeObjectURL(url)
      await audio.play()
      setSample({ busy: false, error: null })
    } catch (err) {
      setSample({ busy: false, error: err instanceof Error ? err.message : 'Erro ao tocar a amostra.' })
    }
  }
  // Na história, cada cena tem o próprio lugar e cada personagem a própria voz (editor da história).
  const story = p.script?.kind === 'story'
  const novela = p.script?.kind === 'novela' ? p.script.novela : undefined
  const boneco = p.script?.kind === 'brick' || !!novela // tudo já nasce da história
  const maquete = p.script?.kind === 'diorama' || boneco
  const videoUrl = `/api/v1/animations/${p.id}/video?v=${encodeURIComponent(r.rendered_at ?? '')}`
  return (
    <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/40 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-medium">Vídeo</p>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {!story && !maquete && (
          <label className="text-slate-400">
            Cenário{' '}
            <select
              value={r.theme}
              disabled={active || busy}
              onChange={(e) => onTheme(e.target.value)}
              className="rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-slate-100"
            >
              <option value="auto">
                Automático ({opts.themes.find((t) => t.value === r.theme_resolved)?.label ?? r.theme_resolved})
              </option>
              <optgroup label="Fundos">
                {opts.themes
                  .filter((t) => t.group === 'theme')
                  .map((t) => (
                    <option key={t.value} value={t.value}>
                      {t.label}
                    </option>
                  ))}
              </optgroup>
              <optgroup label="Mundos ilustrados">
                {opts.themes
                  .filter((t) => t.group === 'world')
                  .map((t) => (
                    <option key={t.value} value={t.value}>
                      {t.label}
                    </option>
                  ))}
              </optgroup>
            </select>
          </label>
          )}
          {!boneco && (
          <label className="text-slate-400">
            Legenda{' '}
            <select
              value={style}
              disabled={active}
              onChange={(e) => setStyle(e.target.value)}
              className="rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-slate-100"
            >
              {opts.caption_styles.map((c) => (
                <option key={c.key} value={c.key}>
                  {c.label}
                </option>
              ))}
            </select>
          </label>
          )}
          {active ? (
            <button
              type="button"
              disabled={busy}
              onClick={onCancel}
              className="rounded-lg border border-slate-700 px-3 py-1.5 font-medium text-slate-200 hover:text-rose-300 disabled:opacity-50"
            >
              Cancelar
            </button>
          ) : (
            <button
              type="button"
              disabled={busy || p.scenes.length === 0}
              onClick={() => onRender({ caption_style: style, voice, speed, music, music_volume: musicVolume, sfx })}
              className="rounded-lg bg-rose-600 px-3 py-1.5 font-semibold hover:bg-rose-500 disabled:opacity-50"
            >
              {novela?.missing_clips ? `Gerar vídeo (${novela.credits} créditos)` : r.has_video ? 'Gerar de novo' : 'Gerar vídeo'}
            </button>
          )}
        </div>
      </div>
      {boneco ? (
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <span className="text-slate-400">{novela
              ? 'O robô abre a janela do Google Flow e gera uma cena por vez (cerca de 2 minutos cada). Deixe o computador ligado e não mexa nessa janela.'
              : 'Vozes, legenda, efeitos e trilha já combinam com a história.'}
          </span>
          <label className="text-slate-400">
            Volume da trilha{' '}
            <select
              value={musicVolume}
              disabled={active}
              onChange={(e) => setMusicVolume(e.target.value)}
              className="rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-slate-100"
            >
              {opts.music_volumes.map((v) => (
                <option key={v.value} value={v.value}>
                  {v.label}
                </option>
              ))}
            </select>
          </label>
        </div>
      ) : (
      <>
      <div className="flex flex-wrap items-center gap-2 text-xs">
        {story ? (
          <span className="text-slate-400">Vozes: as do elenco, no editor da história.</span>
        ) : (
        <label className="text-slate-400">
          Voz{' '}
          <select
            value={voice}
            disabled={active}
            onChange={(e) => setVoice(e.target.value)}
            className="rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-slate-100"
          >
            {opts.voices
              .filter((v) => v.available)
              .map((v) => (
                <option key={v.value} value={v.value}>
                  {v.label}
                </option>
              ))}
          </select>
        </label>
        )}
        <label className="text-slate-400">
          Velocidade{' '}
          <select
            value={speed}
            disabled={active}
            onChange={(e) => setSpeed(Number(e.target.value))}
            className="rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-slate-100"
          >
            {opts.speeds.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>
        </label>
        {!story && (
        <button
          type="button"
          disabled={sample.busy}
          onClick={() => void listen()}
          className="rounded-lg border border-slate-700 px-3 py-1 font-medium text-slate-200 hover:border-slate-500 disabled:opacity-50"
        >
          {sample.busy ? (voiceInfo?.downloaded ? 'Gerando…' : 'Baixando a voz…') : '▶ Ouvir'}
        </button>
        )}
        {(voice !== r.voice || speed !== r.speed) && r.has_video && (
          <span className="text-amber-300">Gere de novo para usar a nova voz.</span>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <label className="text-slate-400">
          Trilha{' '}
          <select
            value={music}
            disabled={active}
            onChange={(e) => {
              musicAudio?.pause()
              setMusicAudio(null)
              setMusic(e.target.value)
            }}
            className="rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-slate-100"
          >
            {opts.musics.map((m) => (
              <option key={m.value} value={m.value}>
                {m.label}
              </option>
            ))}
          </select>
        </label>
        <label className="text-slate-400">
          Volume{' '}
          <select
            value={musicVolume}
            disabled={active || music === 'none'}
            onChange={(e) => setMusicVolume(e.target.value)}
            className="rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-slate-100"
          >
            {opts.music_volumes.map((v) => (
              <option key={v.value} value={v.value}>
                {v.label}
              </option>
            ))}
          </select>
        </label>
        <button
          type="button"
          disabled={music === 'none'}
          onClick={toggleMusic}
          className="rounded-lg border border-slate-700 px-3 py-1 font-medium text-slate-200 hover:border-slate-500 disabled:opacity-50"
        >
          {musicAudio ? '■ Parar' : '▶ Ouvir trilha'}
        </button>
        <label className="flex items-center gap-1 text-slate-300">
          <input type="checkbox" checked={sfx} disabled={active} onChange={(e) => setSfx(e.target.checked)} />
          Efeitos sonoros
        </label>
      </div>
      <p className="text-[11px] text-slate-500">
        A trilha abaixa sozinha quando alguém fala. Para usar suas músicas (só as que você tem direito de usar), coloque os
        arquivos em <code className="text-slate-400">{opts.music_folder}</code> e recarregue a página.
      </p>
      </>
      )}
      {sample.error && (
        <p role="alert" className="text-xs text-rose-300">
          {sample.error}
        </p>
      )}
      {!boneco && voiceInfo && !voiceInfo.downloaded && (
        <p className="text-xs text-slate-400">
          ⓘ Na primeira vez, esta voz (~63 MB, gratuita) é baixada. Depois tudo roda no seu computador.
        </p>
      )}
      {active && (
        <div aria-live="polite">
          <div className="h-2 overflow-hidden rounded-full bg-slate-800">
            <div className="h-full bg-rose-500 transition-all" style={{ width: `${Math.max(2, r.progress)}%` }} />
          </div>
          <p className="mt-1 text-xs text-slate-400">
            {r.message ?? 'Gerando'} · {r.progress.toFixed(0)}%
          </p>
        </div>
      )}
      {r.status === 'failed' && r.error && (
        <p role="alert" className="text-xs text-rose-300">
          {r.error}
        </p>
      )}
      {r.status === 'cancelled' && <p className="text-xs text-slate-400">Render cancelado.</p>}
      {r.has_video && (
        <div className="flex flex-wrap items-start gap-4">
          <video
            key={videoUrl}
            src={videoUrl}
            controls
            playsInline
            className="aspect-[9/16] w-64 rounded-lg border border-slate-800 bg-black"
          />
          <div className="space-y-2 text-sm">
            <p className="text-slate-300">
              {r.video_duration_seconds?.toFixed(1)} s · 1080×1920
              {r.rendered_at && <span className="text-slate-500"> · gerado {formatTime(r.rendered_at)}</span>}
            </p>
            {r.outdated && (
              <p className="text-xs text-amber-300">⚠ Você mudou cenas depois deste vídeo. Gere de novo para atualizar.</p>
            )}
            <a
              href={`/api/v1/animations/${p.id}/video?download=1`}
              className="inline-block rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
            >
              Baixar MP4
            </a>
            <StudioPublishBox animationId={p.id} renderedAt={r.rendered_at} />
            <PhonePublish key={r.rendered_at ?? ''} kind="studio" id={p.id} />
            <p className="max-w-xs text-xs text-slate-500">
              Revise antes de postar: confira fatos, nomes e números.
              {maquete ? '' : ' O vídeo termina com a tela de fontes e o aviso de conteúdo ilustrativo.'}
            </p>
          </div>
        </div>
      )}
    </div>
  )
}

function SceneEditor({
  scene,
  projectId,
  theme,
  opts,
  onSave,
  busy,
}: {
  scene: Scene
  projectId: string
  theme: string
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
  const cast = opts.world_casts[theme]
  // Num mundo, só o elenco da época; fora dele, só o elenco moderno. O valor atual sempre aparece.
  const inCast = (kind: 'characters' | 'props', item: { value: string; world: string | null }, current: string) =>
    item.value === current || (cast ? cast[kind].includes(item.value) : item.world === null)
  const need = d.narration_text.split(/\s+/).filter(Boolean).length / WPS
  const sel = 'mt-1 w-full rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-100'
  const isEnd = scene.layout === 'sources_end'
  return (
    <article className="rounded-xl border border-slate-800 bg-slate-900/50 p-4">
      <div className="flex items-center justify-between text-xs">
        <span className="font-semibold text-slate-200">
          Cena {scene.scene_index + 1}
          {scene.location && <span className="ml-2 font-normal text-amber-300/80">📍 {scene.location}</span>}
        </span>
        <span className={need > d.duration_seconds + 0.3 ? 'text-rose-300' : 'text-slate-500'}>
          narração ~{need.toFixed(1)} s / cena {d.duration_seconds} s
        </span>
      </div>
      <div className="mt-2 flex gap-3">
      <ScenePreview projectId={projectId} scene={scene} theme={theme} />
      <div className="min-w-0 flex-1">
      {isEnd ? (
        <p className="text-sm text-slate-400">{scene.visual_description}</p>
      ) : (
        <>
          <textarea
            value={d.narration_text}
            onChange={(e) => setD({ ...d, narration_text: e.target.value })}
            rows={2}
            maxLength={600}
            className="w-full rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-sm"
          />
          <div className="mt-2 grid grid-cols-2 gap-2 text-xs text-slate-400">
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
                {opts.characters.filter((c) => inCast('characters', c, d.character)).map((c) => (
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
                {opts.props.filter((p) => inCast('props', p, d.prop)).map((p) => (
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
      </div>
      </div>
    </article>
  )
}

export function AnimationPage() {
  const { animationId = '' } = useParams()
  const navigate = useNavigate()
  const [p, setP] = useState<AnimationProject | null>(null)
  const [opts, setOpts] = useState<StudioOptions | null>(null)
  const [blocks, setBlocks] = useState<ScriptBlock[] | null>(null)
  const [brickTab, setBrickTab] = useState<BrickTab>('falas')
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

  // Enquanto o vídeo é gerado, atualiza só o estado do projeto (não mexe no roteiro em edição).
  const rendering = p ? ACTIVE.includes(p.render.status) : false
  useEffect(() => {
    if (!rendering) return
    const t = window.setInterval(() => {
      apiGet<AnimationProject>(`/animations/${animationId}`)
        .then((r) => {
          setP(r)
          if (!ACTIVE.includes(r.render.status)) {
            apiGet<StudioOptions>('/animations/options').then(setOpts).catch(() => undefined)
            setMsg(
              r.render.status === 'completed'
                ? { ok: true, text: 'Vídeo pronto!' }
                : r.render.status === 'failed'
                  ? { ok: false, text: 'O vídeo não pôde ser gerado.' }
                  : null,
            )
          }
        })
        .catch(() => undefined)
    }, 1500)
    return () => window.clearInterval(t)
  }, [rendering, animationId])

  // Enquanto o vídeo do link é baixado e analisado, atualiza o projeto (a história chega no fim).
  const linking = !!p?.link && (p.link.status === 'queued' || p.link.status === 'running')
  useEffect(() => {
    if (!linking) return
    const t = window.setInterval(() => {
      apiGet<AnimationProject>(`/animations/${animationId}`)
        .then((r) => {
          setP(r)
          const st = r.link?.status
          if (st === 'completed') setMsg({ ok: true, text: 'História pronta! Revise as falas antes de aprovar.' })
          else if (st === 'failed') setMsg({ ok: false, text: 'Não foi possível analisar o vídeo.' })
        })
        .catch(() => undefined)
    }, 1500)
    return () => window.clearInterval(t)
  }, [linking, animationId])

  // Boneco 3D: a criação roda em segundo plano (pode sair da página e voltar).
  const creating = !p?.link && (p?.creation?.status === 'queued' || p?.creation?.status === 'running')
  useEffect(() => {
    if (!creating) return
    const t = window.setInterval(() => {
      apiGet<AnimationProject>(`/animations/${animationId}`)
        .then((r) => {
          setP(r)
          if (r.creation?.status === 'completed')
            setMsg({ ok: true, text: `${r.creation.message ?? 'Pronto'}. Revise antes de aprovar.` })
        })
        .catch(() => undefined)
    }, 1500)
    return () => window.clearInterval(t)
  }, [creating, animationId])

  // Enquanto a IA desenha os lugares da história, atualiza só o estado dos desenhos (não mexe na edição).
  const drawing =
    !!p && !!opts?.gemini_configured && (p.places ?? []).some((x) => x.status === 'drawing' || x.status === 'pending')
  useEffect(() => {
    if (!drawing) return
    const t = window.setInterval(() => {
      apiGet<AnimationProject>(`/animations/${animationId}`)
        .then((r) => setP((old) => (old ? { ...old, places: r.places, scenes: r.scenes } : r)))
        .catch(() => undefined)
    }, 4000)
    return () => window.clearInterval(t)
  }, [drawing, animationId])

  const act = async (fn: () => Promise<AnimationProject | unknown>, ok: string, waiting?: string) => {
    setBusy(true)
    setMsg(waiting ? { ok: true, text: waiting } : null)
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

  // Veio da criação: a IA já começa a melhorar a história enviada, sem precisar de outro clique.
  const { state } = useLocation()
  const improving = useRef(false)
  useEffect(() => {
    if (!p || p.script || improving.current || !(state as { improve?: boolean } | null)?.improve) return
    improving.current = true
    navigate('.', { replace: true, state: null })
    void act(
      () => apiPost<AnimationProject>(`/animations/${p.id}/script`, {}),
      p.visual_style === 'boneco_3d' || p.visual_style === 'frutas_reais' ? 'A IA começou a criar a sua história.' : 'História pronta! Revise antes de aprovar.',
    )
  }, [p, state])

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
  const isStory = p.script?.kind === 'story' || p.objective === 'story'
  const story = p.script?.kind === 'story' ? p.script.story : undefined
  const frutas = p.visual_style === 'frutas_reais'
  const boneco = p.visual_style === 'boneco_3d' || frutas // a IA cria a história em segundo plano
  const maquete = p.visual_style === 'maquete_3d' || boneco
  const diorama = p.script?.kind === 'diorama' ? p.script.diorama : undefined
  const brick = p.script?.kind === 'brick' ? p.script.brick : undefined
  const novela = p.script?.kind === 'novela' ? p.script.novela : undefined
  const step = !p.script ? 1 : !p.script_approved_at ? 2 : p.scenes.length === 0 ? 3 : p.render.has_video ? 5 : 4

  return (
    <section className="mx-auto max-w-5xl space-y-6">
      <Link to="/studio" className="text-sm text-slate-400 hover:text-white">
        ← Studio
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">{p.title}</h1>
          <p className="mt-1 text-xs text-slate-500">
            {p.target_duration_seconds} s · {p.aspect_ratio} · estilo {opts.styles.find((s) => s.value === p.visual_style)?.label ?? p.visual_style} · criado {formatTime(p.created_at)}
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
        {['Fontes', isStory ? 'História' : 'Roteiro', 'Aprovação', 'Storyboard', 'Vídeo'].map((label, i) => (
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

      {p.link && (
        <LinkPanel
          key={p.link.mode}
          link={p.link}
          hasStory={!!p.script}
          busy={busy}
          onStart={(mode) =>
            void act(
              () => apiPost<AnimationProject>(`/animations/${p.id}/video-link`, { mode }),
              'Analisando o vídeo…',
            )
          }
          onCancel={() =>
            void act(() => apiPost<AnimationProject>(`/animations/${p.id}/video-link/cancel`, {}), 'Cancelando…')
          }
        />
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
          <p className="font-medium">{isStory ? 'História' : 'Roteiro'}</p>
          <div className="flex flex-wrap gap-2">
            {(story || (novela && p.render.has_video)) && (
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  void act(async () => {
                    const n = await apiPost<AnimationProject>(`/animations/${p.id}/next-episode`, {})
                    navigate(`/studio/${n.id}`)
                    return n
                  }, 'Próximo episódio criado.')
                }
                className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800 disabled:opacity-50"
              >
                {novela ? `Criar a parte ${novela.part + 1} →` : 'Próximo episódio →'}
              </button>
            )}
            <button
              type="button"
              disabled={busy || creating || linking || (boneco && rendering)}
              onClick={() => {
                const what = isStory ? 'a história atual' : 'o roteiro atual'
                if (!p.script || window.confirm(`Gerar de novo substitui ${what} e o storyboard. Continuar?`))
                  void act(
                    () => apiPost<AnimationProject>(`/animations/${p.id}/script`, {}),
                    boneco ? 'A IA começou a criar a história.' : isStory ? 'História gerada.' : 'Roteiro gerado.',
                  )
              }}
              className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold hover:bg-rose-500 disabled:opacity-50"
            >
              {boneco ? (p.script ? 'Criar outra história' : 'Criar com IA') : maquete ? (p.script ? 'Melhorar de novo com IA' : 'Melhorar com IA') : p.script ? 'Gerar de novo' : isStory ? 'Gerar história' : 'Gerar roteiro'}
            </button>
          </div>
        </div>
        {creating && p.creation && (
          <div aria-live="polite" className="space-y-2">
            <div className="h-2 overflow-hidden rounded-full bg-slate-800">
              <div className="h-full bg-violet-500 transition-all" style={{ width: `${Math.max(3, p.creation.progress)}%` }} />
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-400">
              <span>
                {p.creation.message ?? 'Criando'} · {p.creation.progress.toFixed(0)}%. Pode sair desta página: a criação continua.
              </span>
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  void act(() => apiPost<AnimationProject>(`/animations/${p.id}/${frutas ? 'novela' : 'brick'}/cancel`, {}), 'Cancelando…')
                }
                className="text-rose-300 hover:underline"
              >
                Cancelar
              </button>
            </div>
          </div>
        )}
        {!p.link && p.creation?.status === 'failed' && (
          <p role="alert" className="text-sm text-rose-300">
            {p.creation.error ?? 'A criação não deu certo.'}
          </p>
        )}
        {!p.script && boneco && !creating && (
          <p className="text-sm text-slate-400">
            {frutas
              ? 'A IA escreve a novelinha e cria os personagens a partir da sua ideia. Leva 1 a 2 minutos e não gasta créditos.'
              : 'A IA cria o roteiro, os personagens, o mundo e o elemento gigante a partir da sua ideia. Leva alguns minutos.'}
          </p>
        )}
        {!p.script && maquete && !boneco && (
          <p className="text-sm text-slate-400" aria-live="polite">
            {busy
              ? 'A IA está melhorando a sua história e criando os personagens e o ambiente dela. Costuma levar até 2 minutos.'
              : 'A IA melhora a sua história, sem mudar os seus fatos, e monta o ambiente dela em 3D.'}
          </p>
        )}
        {!p.script && isStory && !maquete && (
          <p className="text-sm text-slate-400">
            {opts.script_provider === 'gemini'
              ? 'A IA (Gemini) escreve um episódio original com diálogo a partir da sua premissa. Você revisa tudo antes de aprovar.'
              : 'Sem IA: a sua premissa vira a narração da 1ª cena e você escreve as falas dos personagens no editor.'}
          </p>
        )}
        {!p.script && !isStory && (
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
        {p.script?.analysis && (
          <details className="rounded-lg border border-violet-500/30 bg-violet-500/5 p-3 text-sm">
            <summary className="cursor-pointer font-medium text-violet-200">Análise da IA</summary>
            <div className="mt-2 space-y-2 text-xs text-slate-300">
              <p>{p.script.analysis.summary}</p>
              {(p.script.analysis.genre || p.script.analysis.mood || p.script.analysis.setting) && (
                <p className="text-slate-400">
                  {[p.script.analysis.genre, p.script.analysis.mood, p.script.analysis.setting].filter(Boolean).join(' · ')}
                </p>
              )}
              <p>
                <span className="text-slate-400">Conflito:</span> {p.script.analysis.conflict}
              </p>
              <ul className="list-inside list-disc">
                {p.script.analysis.characters.map((c) => (
                  <li key={c.name}>
                    <b>{c.name}</b> ({c.role}): {c.description}
                  </li>
                ))}
              </ul>
              {p.script.analysis.missing.length > 0 && (
                <p>
                  <span className="text-slate-400">O que faltava (a IA completou):</span>{' '}
                  {p.script.analysis.missing.join('; ')}
                </p>
              )}
              {p.script.analysis.scene_plan.length > 0 && (
                <ol className="list-inside list-decimal text-slate-400">
                  {p.script.analysis.scene_plan.map((x) => (
                    <li key={x}>{x}</li>
                  ))}
                </ol>
              )}
            </div>
          </details>
        )}
        {story && (
          <StoryEditor
            key={`${p.script?.generated_at}-${p.script?.edited_at ?? ''}`}
            projectId={p.id}
            initial={story}
            title={p.title}
            opts={opts}
            busy={busy}
            approved={!!p.script_approved_at}
            problems={p.script_problems}
            warnings={p.script_warnings}
            target={p.target_duration_seconds}
            onSave={(s) =>
              void act(
                () => request<AnimationProject>(`/animations/${p.id}/story`, json('PATCH', { story: s })),
                'História salva. Aprove para seguir.',
              )
            }
            onApprove={() =>
              void act(() => apiPost<AnimationProject>(`/animations/${p.id}/script/approve`, {}), 'História aprovada.')
            }
            canImprove={opts.script_provider === 'gemini'}
            placeStatus={p.places ?? []}
            onRedrawPlace={(id) =>
              void act(
                () => apiPost<AnimationProject>(`/animations/${p.id}/places/${id}/redraw`, {}),
                'Pedi outro desenho para esse lugar.',
              )
            }
            cast={p.cast ?? []}
            onCastUpdate={(key, body) =>
              void act(
                () => request<AnimationProject>(`/animations/${p.id}/cast/${key}`, json('PATCH', body)),
                body.redraw ? 'Personagem redesenhado.' : 'Aparência atualizada.',
              )
            }
            onDrawScenery={() =>
              void act(() => apiPost<AnimationProject>(`/animations/${p.id}/scenery`, {}), 'Desenhando os lugares…')
            }
            onImprove={() => {
              if (window.confirm('A IA vai ampliar a história (suas falas ficam). Isso desfaz a aprovação. Continuar?'))
                void act(
                  () => apiPost<AnimationProject>(`/animations/${p.id}/story/improve`, {}),
                  'História melhorada. Revise as falas novas.',
                )
            }}
          />
        )}
        {diorama && (
          <DioramaEditor
            key={`${p.script?.generated_at}-${p.script?.edited_at ?? ''}`}
            p={p}
            initial={diorama}
            opts={opts}
            busy={busy}
            onSave={(d) =>
              void act(
                () => request<AnimationProject>(`/animations/${p.id}/diorama`, json('PATCH', { diorama: d })),
                'História salva. Aprove para seguir.',
              )
            }
            onApprove={() =>
              void act(
                () => apiPost<AnimationProject>(`/animations/${p.id}/script/approve`, {}),
                'História aprovada. Agora é só gerar o vídeo.',
              )
            }
            onRedraw={(key, name, wish) =>
              void act(
                () => apiPost<AnimationProject>(`/animations/${p.id}/diorama/cast/${key}`, { wish }),
                `${name} ganhou um visual novo. Aprove para seguir.`,
                `A IA está desenhando ${name} de novo. Costuma levar até 1 minuto.`,
              )
            }
            onRedrawPlace={(key, name, wish) =>
              void act(
                () => apiPost<AnimationProject>(`/animations/${p.id}/diorama/places/${key}`, { wish }),
                `${name}: desenho novo pronto. Aprove para seguir.`,
                `A IA está desenhando de novo: ${name}. Costuma levar até 1 minuto.`,
              )
            }
          />
        )}
        {brick && (
          <BrickEditor
            key={`${p.script?.generated_at}-${p.script?.edited_at ?? ''}`}
            p={p}
            initial={brick}
            opts={opts}
            busy={busy || creating || linking}
            tab={brickTab}
            onTab={setBrickTab}
            onSave={(lines, voices) =>
              void act(
                () => request<AnimationProject>(`/animations/${p.id}/brick`, json('PATCH', { lines, voices })),
                'História salva. Aprove para seguir.',
              )
            }
            onApprove={() =>
              void act(
                () => apiPost<AnimationProject>(`/animations/${p.id}/script/approve`, {}),
                'História aprovada. Agora é só gerar o vídeo.',
              )
            }
            onRedo={(part, wish) =>
              void act(
                () => apiPost<AnimationProject>(`/animations/${p.id}/brick/parts/${part}`, { wish }),
                'Pedido enviado para a IA.',
              )
            }
          />
        )}
        {novela && (
          <NovelaEditor
            key={`${p.script?.generated_at}-${p.script?.edited_at ?? ''}`}
            p={p}
            initial={novela}
            opts={opts}
            busy={busy || creating || linking}
            onSave={(scenes) =>
              void act(
                () => request<AnimationProject>(`/animations/${p.id}/novela`, json('PATCH', { scenes })),
                'História salva. Aprove para seguir.',
              )
            }
            onApprove={() =>
              void act(
                () => apiPost<AnimationProject>(`/animations/${p.id}/script/approve`, {}),
                'História aprovada. Agora é só gerar o vídeo.',
              )
            }
            onImages={() =>
              void act(
                () => apiPost<AnimationProject>(`/animations/${p.id}/novela/images`, {}),
                'O robô vai criar as imagens no Google Flow, sem gastar créditos.',
              )
            }
            onRedo={(index, wish) =>
              void act(
                () => apiPost<AnimationProject>(`/animations/${p.id}/novela/scenes/${index}`, { wish }),
                'Pedido enviado.',
              )
            }
          />
        )}
        {!story && !diorama && !brick && !novela && blocks?.map((b, i) => (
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
        {!story && !diorama && !brick && !novela && blocks && (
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
        {!story && !diorama && !brick && !novela &&
          [...p.script_problems, ...p.script_warnings].map((w) => (
            <p key={w} className="text-xs text-amber-300/90">
              ⚠ {w}
            </p>
          ))}
      </div>

      {p.script_approved_at && !maquete && (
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
                key={`${s.id}-${s.duration_seconds}-${s.layout}-${s.on_screen_text}-${s.asset_requirements.join(",")}`}
                scene={s}
                projectId={p.id}
                theme={p.render.theme_resolved}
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
        </div>
      )}

      {p.scenes.length > 0 && (
        <RenderPanel
          p={p}
          opts={opts}
          busy={busy}
          onRender={(cfg) =>
            void act(
              () => apiPost<AnimationProject>(`/animations/${p.id}/render`, cfg),
              'Gerando o vídeo… pode continuar usando o app.',
            )
          }
          onCancel={() =>
            void act(() => apiPost<AnimationProject>(`/animations/${p.id}/render/cancel`, {}), 'Cancelando o render.')
          }
          onTheme={(theme) =>
            void act(
              () => request<AnimationProject>(`/animations/${p.id}/theme`, json('PUT', { theme })),
              'Cenário trocado. As prévias já mostram o novo fundo.',
            )
          }
        />
      )}
    </section>
  )
}
