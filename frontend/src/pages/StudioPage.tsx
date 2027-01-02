import { FlowAccount } from '../components/studio/FlowAccount'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { formatRelative } from '../lib/format'
import { clearStudioHandoff, clearStudioVideoHandoff, loadStudioHandoff, loadStudioVideoHandoff } from '../lib/handoff'
import { ApiError, apiGet, apiPost } from '../services/api'
import type { AnimationListItem, AnimationProject, StudioOptions } from '../types/studio'

const STATUS: Record<string, string> = {
  draft: 'Rascunho',
  script_ready: 'Roteiro pronto',
  storyboard_ready: 'Storyboard pronto',
  rendering: 'Gerando vídeo',
  completed: 'Concluído',
  failed: 'Falhou',
}
const INPUT: Record<string, string> = {
  news_cluster: 'Notícia',
  trending_video: 'Vídeo do Radar',
  url: 'Link',
  text: 'Texto',
  topic: 'Tema',
  video_link: 'Link de vídeo',
}

export function StudioPage() {
  const navigate = useNavigate()
  const [news, setNews] = useState(loadStudioHandoff)
  const [video, setVideo] = useState(loadStudioVideoHandoff)
  const [opts, setOpts] = useState<StudioOptions | null>(null)
  const [list, setList] = useState<AnimationListItem[] | null>(null)
  const [mode, setMode] = useState<'text' | 'topic' | 'url' | 'video_link'>('text')
  const [text, setText] = useState('')
  const [url, setUrl] = useState('')
  const [objective, setObjective] = useState('explain')
  const [duration, setDuration] = useState(45)
  const [tone, setTone] = useState('informativo')
  const [style, setStyle] = useState('cartoon_2d')
  const [rights, setRights] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [videoMode, setVideoMode] = useState<'retell' | 'inspired'>('retell')

  useEffect(() => {
    apiGet<StudioOptions>('/animations/options').then(setOpts).catch(() => setOpts(null))
    apiGet<{ items: AnimationListItem[] }>('/animations?page_size=50')
      .then((r) => setList(r.items))
      .catch(() => setList([]))
  }, [])

  const create = async (body: Record<string, unknown>, after?: () => void) => {
    setBusy(true)
    setError(null)
    try {
      const p = await apiPost<AnimationProject>('/animations', {
        objective,
        target_duration_seconds: duration,
        tone,
        visual_style: style,
        rights_confirmed: true,
        ...body,
      })
      after?.()
      // Na maquete 3D, a IA já começa a melhorar a história enviada (o link de vídeo tem o próprio andamento).
      navigate(`/studio/${p.id}`, { state: { improve: ['maquete_3d', 'boneco_3d', 'frutas_reais'].includes(style) && p.input_type !== 'video_link' } })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível criar o projeto.')
    } finally {
      setBusy(false)
    }
  }

  const frutas = style === 'frutas_reais'
  const boneco = style === 'boneco_3d' || frutas // a IA cria a história inteira
  const maquete = style === 'maquete_3d' || boneco
  const limit = (frutas ? opts?.novela.max_seconds : opts?.brick.max_seconds) ?? 60
  const durations = (opts?.durations ?? []).filter((d) => !boneco || d <= limit)
  const sel = 'mt-1 w-full rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100'

  return (
    <section className="mx-auto max-w-5xl space-y-8">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Studio de animação</h1>
        <p className="mt-1 text-sm text-slate-400">
          Vídeos curtos animados (personagens e objetos em estilo cartoon 2D) a partir de uma notícia, um vídeo do
          Radar, um link ou o seu texto. Fluxo: fontes → roteiro → revisão → storyboard → vídeo. Grátis e local.
        </p>
      </div>

      {(news || video) && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/5 p-5">
          <p className="text-sm font-medium text-rose-300">
            {news ? 'Assunto recebido do Radar de Notícias' : 'Vídeo recebido do Radar'}
          </p>
          <p className="mt-2 font-semibold">{news?.topic ?? video?.title}</p>
          {news && <p className="text-xs text-slate-400">{news.sources.length} fonte(s) independente(s)</p>}
          {video && <p className="text-xs text-slate-400">{video.creatorName}</p>}
          <label className="mt-3 flex items-start gap-2 text-sm text-slate-300">
            <input type="checkbox" checked={rights} onChange={(e) => setRights(e.target.checked)} className="mt-0.5 accent-rose-500" />
            Vou revisar o roteiro antes de publicar e não vou reutilizar imagem, voz ou personagens de terceiros.
          </label>
          {error && <p role="alert" className="mt-2 text-sm text-rose-300">{error}</p>}
          <div className="mt-3 flex gap-2">
            <button
              type="button"
              disabled={busy || !rights}
              onClick={() =>
                news
                  ? void create({ input_type: 'news_cluster', news_cluster_id: news.clusterId }, () => {
                      clearStudioHandoff()
                      setNews(null)
                    })
                  : video &&
                    void create({ input_type: 'trending_video', trending_video_id: video.trendVideoId }, () => {
                      clearStudioVideoHandoff()
                      setVideo(null)
                    })
              }
              className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-semibold hover:bg-rose-500 disabled:opacity-50"
            >
              Criar projeto de animação
            </button>
            <button
              type="button"
              onClick={() => {
                clearStudioHandoff()
                clearStudioVideoHandoff()
                setNews(null)
                setVideo(null)
              }}
              className="rounded-lg px-3 py-2 text-sm text-slate-400 hover:text-white"
            >
              Descartar
            </button>
          </div>
        </div>
      )}

      <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900/40 p-5">
        <p className="font-medium">Novo vídeo animado</p>
        <div role="tablist" className="flex gap-1 border-b border-slate-800">
          {(
            [
              ['text', 'Meu texto'],
              ['topic', 'Só um tema'],
              ['url', 'Link'],
              ['video_link', 'Link de vídeo'],
            ] as const
          ).map(([k, label]) => (
            <button
              key={k}
              type="button"
              role="tab"
              aria-selected={mode === k}
              onClick={() => {
                setMode(k)
                if (k === 'video_link' && !boneco && opts?.durations.includes(60)) setDuration(60)
              }}
              className={`-mb-px border-b-2 px-4 py-2 text-sm ${mode === k ? 'border-rose-500 text-white' : 'border-transparent text-slate-400'}`}
            >
              {label}
            </button>
          ))}
        </div>
        {mode === 'url' ? (
          <input
            type="url"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
            placeholder="https://site.com/materia"
            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
          />
        ) : mode === 'video_link' ? (
          <div className="space-y-3">
            <input
              type="url"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://www.youtube.com/watch?v=...  ou link direto de um .mp4"
              className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
            />
            <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Como usar o vídeo">
              {(
                [
                  ['retell', 'Recontar o vídeo', 'A animação conta a mesma história, com personagens desenhados.'],
                  ['inspired', 'História inspirada', 'Usa o tema e o clima do vídeo para criar uma história nova.'],
                ] as const
              ).map(([k, label, hint]) => (
                <button
                  key={k}
                  type="button"
                  role="radio"
                  aria-checked={videoMode === k}
                  onClick={() => setVideoMode(k)}
                  className={`flex-1 rounded-lg border px-3 py-2 text-left text-sm ${
                    videoMode === k ? 'border-rose-500 bg-rose-500/10' : 'border-slate-700 hover:border-slate-500'
                  }`}
                >
                  <span className="font-medium">{label}</span>
                  <span className="mt-0.5 block text-xs text-slate-400">{hint}</span>
                </button>
              ))}
            </div>
            <p className="text-xs text-slate-400">
              O app baixa o vídeo, transcreve a fala, olha algumas cenas e
              {opts?.gemini_configured ? ' a IA escreve o episódio' : ' monta um esqueleto (sem IA configurada)'}.
              Você revisa as falas antes de gerar o vídeo; a tela final dá o crédito ao vídeo de origem.
            </p>
          </div>
        ) : (
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={mode === 'text' ? 6 : 2}
            maxLength={10000}
            placeholder={
              frutas
                ? 'Uma ideia, um tema ou a sua história. Ex.: Uma costureira humilde é expulsa do ateliê e dá a volta por cima.'
                : boneco
                ? 'Uma ideia, um tema ou a sua história. Ex.: Uma vila no Nordeste onde ninguém pode assobiar depois das seis, porque o morro acorda.'
                : maquete
                ? 'Conte a sua história do seu jeito. Ex.: O menino Davi perdeu o cachorro Pipoca numa noite de chuva. Procurou na escola e na praça. No fim achou ele na igreja.'
                : objective === 'story'
                ? 'Premissa da história. Ex.: Ana perdeu o emprego e não contou ao marido. Léo vendeu o carro escondido. Uma mensagem anônima marca um encontro na praça...'
                : mode === 'text'
                ? 'Escreva o conteúdo em frases. Ex.: Você sabia que dá para proteger suas contas em dois minutos? Use uma senha diferente em cada site...'
                : 'Ex.: Golpe do Pix'
            }
            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
          />
        )}
        {frutas && (
          <div className="space-y-2">
            <p className="text-xs text-emerald-300/90">
              Frutas realistas:{' '}
              {opts?.gemini_configured && opts.script_provider === 'gemini'
                ? `a IA escreve uma novelinha com frutas de verdade, você revisa, e o robô gera os clipes na sua conta do Google Flow. Este vídeo usa cerca de ${opts.novela.credits_by_duration[duration] ?? 50} créditos do seu plano, só quando você mandar gerar.`
                : 'este estilo precisa da IA. Configure GEMINI_API_KEY (gratuita) e SCRIPT_PROVIDER=gemini.'}
            </p>
            <FlowAccount />
          </div>
        )}
        {boneco && !frutas && (
          <p className="text-xs text-emerald-300/90">
            Boneco 3D:{' '}
            {opts?.gemini_configured && opts.script_provider === 'gemini'
              ? 'a IA cria tudo a partir da sua ideia: roteiro, personagens, mundo e o elemento gigante, com um visual diferente a cada história. Leva alguns minutos; depois você revisa e pode pedir outra versão de cada parte.'
              : 'este estilo precisa da IA. Configure GEMINI_API_KEY (gratuita) e SCRIPT_PROVIDER=gemini.'}
          </p>
        )}
        {maquete && !boneco && (
          <p className="text-xs text-emerald-300/90">
            Maquete 3D:{' '}
            {opts?.gemini_configured && opts.script_provider === 'gemini'
              ? 'a IA melhora toda história que você enviar, sem mudar os seus fatos, desenha os personagens dela em 3D e monta o ambiente (cidade, praia, sertão, floresta, neve, reino, espaço ou sítio), com hora e clima. Você revisa antes de gerar o vídeo.'
              : 'sem IA configurada, o seu texto vira a narração e o ambiente é escolhido pelas palavras dele.'}
          </p>
        )}
        {!maquete && objective === 'story' && mode !== 'video_link' && (
          <p className="text-xs text-slate-400">
            Modo história: episódios com diálogo entre personagens, um lugar por cena, vozes por personagem e tela
            “CONTINUA…”.{' '}
            {opts?.gemini_configured && opts.script_provider === 'gemini'
              ? 'A IA escreve o episódio a partir da premissa; você revisa e edita as falas.'
              : 'Sem IA, a premissa vira a narração da 1ª cena e você escreve as falas no editor.'}
          </p>
        )}
        {!maquete && objective !== 'story' && mode === 'topic' && opts?.gemini_configured && opts.script_provider === 'gemini' && (
          <p className="text-xs text-emerald-300/90">
            A IA (Gemini) escreve o roteiro a partir do tema: conteúdo explicativo, sem notícia nem número inventado.
            As afirmações vêm marcadas para você conferir antes de aprovar.
          </p>
        )}
        {!maquete && objective !== 'story' && mode === 'topic' && !opts?.gemini_configured && (
          <p className="text-xs text-amber-300/90">
            Sem IA configurada, só o tema não basta: o roteiro vem em branco para você escrever. Para a IA escrever a
            partir do tema, configure GEMINI_API_KEY e SCRIPT_PROVIDER=gemini.
          </p>
        )}
        {opts && (
          <div className="grid grid-cols-2 gap-3 text-xs text-slate-400 sm:grid-cols-4">
            <label className={mode === 'video_link' || maquete ? 'hidden' : ''}>
              Objetivo
              <select
                value={objective}
                onChange={(e) => {
                  setObjective(e.target.value)
                  if (e.target.value === 'story' && opts.durations.includes(60)) setDuration(60)
                }}
                className={sel}
              >
                {opts.objectives.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Duração
              <select value={duration} onChange={(e) => setDuration(Number(e.target.value))} className={sel}>
                {durations.map((d) => (
                  <option key={d} value={d}>
                    {d} s
                  </option>
                ))}
              </select>
            </label>
            <label className={boneco ? 'hidden' : ''}>
              Tom
              <select value={tone} onChange={(e) => setTone(e.target.value)} className={sel}>
                {opts.tones.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Estilo
              <select
                value={style}
                onChange={(e) => {
                  setStyle(e.target.value)
                  if (e.target.value === 'maquete_3d' && opts.durations.includes(60)) setDuration(60)
                  if (e.target.value === 'boneco_3d') setDuration(45)
                  if (e.target.value === 'frutas_reais') setDuration(30)
                }}
                className={sel}
              >
                {opts.styles.map((o) => (
                  <option key={o.value} value={o.value} disabled={!o.available}>
                    {o.label}
                    {o.available ? '' : ' (em breve)'}
                  </option>
                ))}
              </select>
            </label>
          </div>
        )}
        <label className="flex items-start gap-2 text-sm text-slate-300">
          <input type="checkbox" checked={rights} onChange={(e) => setRights(e.target.checked)} className="mt-0.5 accent-rose-500" />
          Tenho direito de usar esse conteúdo e vou revisar o roteiro antes de publicar.
        </label>
        {error && !news && !video && (
          <p role="alert" className="text-sm text-rose-300">
            {error}
          </p>
        )}
        <button
          type="button"
          disabled={
            busy ||
            !rights ||
            (mode === 'url' ? url.length < 8 : mode === 'video_link' ? url.length < 8 : !text.trim())
          }
          onClick={() =>
            void create(
              mode === 'url'
                ? { input_type: 'url', url }
                : mode === 'video_link'
                ? { input_type: 'video_link', url, video_mode: videoMode, target_duration_seconds: duration }
                : { input_type: mode, text }
            )
          }
          className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-semibold hover:bg-rose-500 disabled:opacity-50"
        >
          Criar projeto
        </button>
      </div>

      <div>
        <h2 className="text-lg font-semibold">Meus vídeos animados</h2>
        {!list && <p className="mt-2 text-sm text-slate-400">Carregando…</p>}
        {list && list.length === 0 && <p className="mt-2 text-sm text-slate-400">Nenhum projeto ainda.</p>}
        <ul className="mt-3 grid gap-3 sm:grid-cols-2">
          {list?.map((p) => (
            <li key={p.id}>
              <Link
                to={`/studio/${p.id}`}
                className="block rounded-xl border border-slate-800 bg-slate-900/50 p-4 hover:border-slate-600"
              >
                <p className="line-clamp-2 font-medium">{p.title}</p>
                <p className="mt-2 text-xs text-slate-400">
                  {INPUT[p.input_type] ?? p.input_type} · {STATUS[p.status] ?? p.status} · {p.target_duration_seconds} s
                  · {p.scene_count} cena(s) · {formatRelative(p.created_at)}
                  {p.sensitive && <span className="ml-1 text-amber-300">· assunto sensível</span>}
                </p>
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </section>
  )
}
