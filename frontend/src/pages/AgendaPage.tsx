import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { BufferPanel } from '../components/agenda/BufferPanel'
import { buildFlow, findRepeats, hour, profileName, profileOf, stageOf, STAGES, thumbUrl, videoKey, type Entry, type Stage } from '../components/agenda/flow'
import { KwaiPanel } from '../components/agenda/KwaiParts'
import { NextUp } from '../components/agenda/NextUp'
import { ProgramBoard } from '../components/agenda/ProgramBoard'
import { SettingsPanel } from '../components/agenda/SettingsPanel'
import { TikTokPanel } from '../components/agenda/TikTokPanel'
import { btn, Destination, Empty, Icon, PlatformIcon } from '../components/agenda/ui'
import { VideoInspector, type FreeProfile } from '../components/agenda/VideoInspector'
import { YouTubePanel } from '../components/agenda/YouTubePanel'
import { ApiError, apiDelete, apiGet, apiPost } from '../services/api'
import type {
  BufferView,
  KwaiConfig,
  PostList,
  ReadyVideo,
  ScheduledPost,
  TikTokAccountSummary,
  TikTokCreator,
} from '../types/publishing'

const STAGE_TEXT: Record<Stage, { label: string; hint: string }> = {
  prontos: { label: 'Prontos', hint: 'ainda sem destino' },
  fazer: { label: 'Com você', hint: 'aprovar ou publicar' },
  programados: { label: 'Programados', hint: 'com dia e hora' },
  postados: { label: 'Postados', hint: 'já no ar' },
}

const EMPTY: Record<Stage, { title: string; text: string }> = {
  prontos: { title: 'Todo vídeo pronto já tem destino', text: 'Quando um vídeo novo ficar pronto no Studio ou no Motor de Cortes, ele aparece aqui.' },
  fazer: { title: 'Nada esperando por você', text: 'Aprovações, posts do Kwai e o que der erro aparecem aqui.' },
  programados: { title: 'Nenhum vídeo marcado', text: 'Escolha um vídeo em Prontos e diga onde ele deve sair.' },
  postados: { title: 'Nada publicado ainda', text: 'O que sair no TikTok, no Kwai e no YouTube fica guardado aqui, com o link.' },
}

function useMedia(query: string): boolean {
  const [on, setOn] = useState(() => window.matchMedia(query).matches)
  useEffect(() => {
    const media = window.matchMedia(query)
    const update = () => setOn(media.matches)
    media.addEventListener('change', update)
    return () => media.removeEventListener('change', update)
  }, [query])
  return on
}

export function AgendaPage() {
  const [params, setParams] = useSearchParams()
  const [data, setData] = useState<PostList | null>(null)
  const [videos, setVideos] = useState<ReadyVideo[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [key, setKey] = useState(0)
  const [logins, setLogins] = useState<TikTokAccountSummary[]>([])
  const [buffer, setBuffer] = useState<BufferView | null>(null)
  const [creators, setCreators] = useState<Record<string, TikTokCreator>>({})
  const [kwai, setKwai] = useState<KwaiConfig | null>(null)
  const [youtubeOn, setYoutubeOn] = useState(false)
  // linha aberta e, dentro dela, o post aberto (undefined: o primeiro da linha; null: nenhum)
  const [picked, setPicked] = useState<{ entry: string; post?: string | null } | null>(null)
  const wide = useMedia('(min-width: 1280px)')
  const listRef = useRef<HTMLDivElement>(null)
  const jump = useRef<string | null>(null) // vídeo até onde rolar assim que ele aparecer

  const reload = useCallback(() => setKey((k) => k + 1), [])
  const onKwai = useCallback((cfg: KwaiConfig) => { setKwai(cfg); setKey((k) => k + 1) }, [])
  const onYouTube = useCallback((on: boolean) => { setYoutubeOn(on); setKey((k) => k + 1) }, [])
  const onBuffer = useCallback((v: BufferView) => { setBuffer(v); setKey((k) => k + 1) }, [])

  // contas com login do TikTok + canais que publicam só pelo Buffer
  const accounts = useMemo<TikTokAccountSummary[]>(
    () => [
      ...logins,
      ...(buffer?.own_accounts ?? []).map((a) => ({
        id: a.id,
        display_name: a.name,
        avatar_url: null,
        connected_at: null,
        is_default: false,
        mode: 'buffer',
        missing_scopes: [],
        last_error: null,
      })),
    ],
    [logins, buffer],
  )
  // post sem conta escolhida = conta padrão
  const creatorOf = (p: ScheduledPost): TikTokCreator | null =>
    creators[p.account_id ?? accounts.find((a) => a.is_default)?.id ?? ''] ?? null

  // Opções de cada conta para o post direto (só existem com o Direct Post liberado na conta)
  const directIds = accounts.filter((a) => a.mode === 'direct').map((a) => a.id).join(',')
  useEffect(() => {
    const ids = directIds ? directIds.split(',') : []
    void Promise.all(
      ids.map((id) =>
        apiGet<TikTokCreator>(`/publishing/tiktok/creator?account=${encodeURIComponent(id)}`)
          .then((c) => [id, c] as const)
          .catch(() => null),
      ),
    ).then((pairs) => setCreators(Object.fromEntries(pairs.filter((x) => x !== null))))
  }, [directIds])

  useEffect(() => {
    const ctrl = new AbortController()
    const load = () =>
      Promise.all([
        apiGet<PostList>('/publishing/posts?include_done=true', ctrl.signal),
        apiGet<{ items: ReadyVideo[] }>('/publishing/videos', ctrl.signal),
      ])
        .then(([posts, ready]) => {
          setData(posts)
          setVideos(ready.items)
          setError(null)
        })
        .catch((err: unknown) => {
          if (err instanceof DOMException && err.name === 'AbortError') return
          setError(err instanceof ApiError ? err.message : 'Não foi possível carregar a agenda.')
        })
    void load()
    const timer = window.setInterval(() => void load(), 30_000)
    return () => {
      ctrl.abort()
      window.clearInterval(timer)
    }
  }, [key])

  const items = useMemo(() => data?.items ?? [], [data])
  const flow = useMemo(() => buildFlow(items, videos ?? []), [items, videos])
  const repeats = useMemo(() => findRepeats(items), [items])

  const config = params.get('etapa') === 'contas'
  const board = params.get('etapa') === 'painel'
  const asked = STAGES.find((s) => s === params.get('etapa'))
  const stage: Stage = asked ?? (flow.fazer.length ? 'fazer' : flow.programados.length ? 'programados' : 'prontos')
  const goTo = (to: string) => {
    setParams({ etapa: to }, { replace: true })
    setPicked(null)
  }

  const entries = flow[stage]
  const entry = entries.find((e) => e.id === picked?.entry) ?? (wide ? entries[0] : undefined)
  const openPost = !entry ? null : picked?.entry === entry.id && picked.post !== undefined ? picked.post : (entry.posts[0]?.id ?? null)

  // todos os perfis onde dá para postar (o YouTube entra à parte: só vídeos do Studio, até 3 minutos)
  const profiles: FreeProfile[] = (() => {
    const channelOf = (a: TikTokAccountSummary) => {
      const id = buffer?.active ? buffer.accounts.find((x) => x.id === a.id)?.channel_id : null
      return buffer?.channels.find((c) => c.id === id)?.name ?? a.display_name ?? 'Conta do TikTok'
    }
    const out: FreeProfile[] = accounts.map((a) => ({ key: `tiktok:${channelOf(a).toLowerCase()}`, platform: 'tiktok', id: a.id, name: channelOf(a) }))
    for (const k of kwai?.profiles ?? []) out.push({ key: `kwai:${k.name.toLowerCase()}`, platform: 'kwai', id: k.id, name: k.name })
    return out
  })()

  const freeFor = (e: Entry): FreeProfile[] => {
    const taken = new Set(items.filter((p) => p.status !== 'cancelled' && videoKey(p) === e.video.key).map(profileOf))
    const out = [...profiles]
    const onYouTube = [...taken].some((t) => t.startsWith('youtube:'))
    if (youtubeOn && e.video.kind === 'studio' && !onYouTube && (e.video.duration ?? 0) <= 180)
      out.push({ key: 'youtube', platform: 'youtube', id: 'youtube', name: 'YouTube Shorts' })
    return out.filter((f) => !taken.has(f.key))
  }

  /** Abre um post a partir do painel: vai para a etapa dele e rola até o vídeo. */
  const openPostOf = (p: ScheduledPost) => {
    const to = stageOf(p) ?? 'programados'
    const target = flow[to].find((e) => e.posts.some((x) => x.id === p.id))
    setParams({ etapa: to }, { replace: !board }) // vindo do painel, o “voltar” do navegador retorna a ele
    if (target) {
      setPicked({ entry: target.id, post: p.id })
      jump.current = target.id
    }
  }
  useEffect(() => {
    const row = jump.current && document.getElementById(jump.current)
    if (!row) return // a etapa ainda não apareceu na tela
    ;(wide ? listRef.current : row)?.scrollIntoView({ block: 'start' })
    jump.current = null
  })

  const onScheduled = (p: ScheduledPost) => {
    const where = `${p.platform_label} ${profileName(p)}`
    setNotice(
      p.status === 'pending'
        ? `${p.clip_title}: falta aprovar o post de ${where}. Ele está em Com você.`
        : `${p.clip_title} marcado para ${where}, ${p.local_label.toLowerCase()}.`,
    )
    reload()
  }

  const inspector = entry && (
    <VideoInspector
      key={entry.id}
      video={entry.video}
      // primeiro os posts desta etapa: são os que pedem a sua ação
      posts={[
        ...entry.posts,
        ...items.filter((p) => p.status !== 'cancelled' && videoKey(p) === entry.video.key && !entry.posts.some((x) => x.id === p.id)),
      ]}
      selectedId={openPost}
      repeats={repeats}
      free={freeFor(entry)}
      connected={data?.connected ?? false}
      creatorOf={creatorOf}
      accounts={accounts}
      kwaiProfiles={kwai?.profiles ?? []}
      onSelect={(id) => setPicked({ entry: entry.id, post: id })}
      onChanged={reload}
      onScheduled={onScheduled}
    />
  )

  // Aprovar tudo: cada vídeo conta uma vez (o gêmeo do Kwai vai junto)
  const pending = items.filter((p) => p.status === 'pending' && p.platform !== 'kwai')
  const bulkCreator = pending.filter((p) => p.platform === 'tiktok').map(creatorOf).find((c) => c?.audited) ?? null
  const [approving, setApproving] = useState(false)
  const [privacy, setPrivacy] = useState('')
  const approveAll = async () => {
    if (!window.confirm(`Aprovar ${pending.length} posts? Eles saem públicos nos horários marcados.`)) return
    setApproving(true)
    try {
      await apiPost('/publishing/posts/approve', {
        ids: pending.map((p) => p.id),
        options: bulkCreator ? { privacy_level: privacy } : undefined,
      })
      reload()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível aprovar.')
    } finally {
      setApproving(false)
    }
  }

  const cancelled = items.filter((p) => p.status === 'cancelled')
  const upcoming = flow.programados.filter((e) => e.posts.some((p) => p.status !== 'sent'))
  const loading = !data || !videos

  return (
    <section className="mx-auto max-w-[1320px] space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="font-display text-3xl font-semibold tracking-tight">{config ? 'Contas e horários' : board ? 'Painel' : 'Agenda'}</h1>
        <div className="flex flex-wrap gap-2">
          {!config && !board && (
            <button
              type="button"
              onClick={() => setParams({ etapa: 'painel' })}
              className={`${btn} inline-flex items-center gap-2 bg-cyan-300 text-slate-950 hover:bg-cyan-200`}
            >
              <Icon name="board" />
              Painel
            </button>
          )}
          <button
            type="button"
            onClick={() => goTo(config || board ? 'programados' : 'contas')}
            className={`${btn} inline-flex items-center gap-2 bg-slate-800 text-slate-100 hover:bg-slate-700`}
          >
            {!config && !board && <Icon name="sliders" />}
            {config || board ? 'Voltar para a Agenda' : 'Contas e horários'}
          </button>
        </div>
      </div>

      {error && (
        <p role="alert" className="rounded-lg bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
          {error}
        </p>
      )}

      {/* os painéis ficam montados: são eles que dizem à Agenda quais contas existem */}
      <div hidden={!config} className="max-w-4xl space-y-4">
        <TikTokPanel onChanged={reload} onAccounts={setLogins} viaBuffer={buffer?.active ?? false} />
        <BufferPanel onChanged={onBuffer} />
        <KwaiPanel onChanged={onKwai} />
        <YouTubePanel onChanged={onYouTube} />
        {config && <SettingsPanel accounts={accounts} onSaved={reload} />}
      </div>

      {board && (
        <div className="overflow-hidden rounded-2xl border border-slate-700/80 bg-[#070c1a]">
          {loading ? (
            <div className="h-96 animate-pulse bg-slate-900 motion-reduce:animate-none" aria-label="Carregando a programação" />
          ) : (
            <>
              <NextUp entries={upcoming} posts={items} todo={flow.fazer.length} onPick={openPostOf} onReady={() => goTo('prontos')} onTodo={() => goTo('fazer')} />
              <ProgramBoard
                posts={items.filter((p) => p.status !== 'cancelled')}
                profiles={profiles}
                activeId={picked?.post ?? null}
                onPick={openPostOf}
              />
            </>
          )}
        </div>
      )}

      {!config && !board && (
        <>
          <nav aria-label="Etapas do vídeo" className="grid grid-cols-2 gap-2 sm:grid-cols-4 sm:gap-0">
            {STAGES.map((s, i) => {
              const on = s === stage
              const count = flow[s].length
              return (
                <button
                  key={s}
                  type="button"
                  aria-current={on ? 'step' : undefined}
                  onClick={() => goTo(s)}
                  className={`relative flex items-center gap-3 border px-4 py-3 text-left transition-colors focus-visible:z-10 focus-visible:outline-2 focus-visible:outline-cyan-300 max-sm:rounded-xl sm:-ml-px sm:first:ml-0 sm:first:rounded-l-xl sm:last:rounded-r-xl ${
                    on ? 'z-[1] border-cyan-300/70 bg-cyan-950/60' : 'border-slate-800 bg-slate-900/50 hover:bg-slate-800/60'
                  }`}
                >
                  <span
                    className={`font-display min-w-7 text-2xl font-semibold tabular-nums ${
                      s === 'fazer' && count > 0 ? 'text-amber-300' : on ? 'text-cyan-200' : 'text-slate-200'
                    }`}
                  >
                    {loading ? '–' : count}
                  </span>
                  <span className="min-w-0">
                    <span className="block truncate text-sm font-medium text-slate-100">{STAGE_TEXT[s].label}</span>
                    <span className="block truncate text-xs text-slate-400">{STAGE_TEXT[s].hint}</span>
                  </span>
                  {i < STAGES.length - 1 && (
                    <span className="absolute top-1/2 -right-2.5 z-[2] hidden h-5 w-5 -translate-y-1/2 place-items-center rounded-full border border-slate-700 bg-slate-950 text-slate-300 sm:grid">
                      <Icon name="chevron" className="h-3 w-3" />
                    </span>
                  )}
                </button>
              )
            })}
          </nav>

          {notice && (
            <p role="status" className="flex items-center justify-between gap-3 rounded-lg bg-cyan-950/70 px-4 py-2.5 text-sm text-cyan-100">
              {notice}
              <button type="button" aria-label="Fechar aviso" onClick={() => setNotice(null)} className={btn}>
                <Icon name="close" />
              </button>
            </p>
          )}

          {repeats.size > 0 && (
            <p className="flex items-start gap-2 rounded-lg bg-amber-400/10 px-4 py-2.5 text-sm text-amber-100">
              <Icon name="warning" className="mt-0.5 h-4 w-4 text-amber-300" />
              <span>
                {repeats.size === 1 ? 'Um post repetiria' : `${repeats.size} posts repetiriam`} um vídeo no mesmo perfil:{' '}
                {items
                  .filter((p) => repeats.has(p.id))
                  .map((p, i) => (
                    <span key={p.id}>
                      {i > 0 && '; '}
                      <button
                        type="button"
                        onClick={() => openPostOf(p)}
                        className="font-medium underline underline-offset-2 hover:text-white"
                      >
                        {p.clip_title.split(':')[0]}, {p.local_label.toLowerCase()}
                      </button>
                    </span>
                  ))}
                .
              </span>
            </p>
          )}

          <div ref={listRef} className="grid scroll-mt-6 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_420px]">
            <div className="min-w-0">
              {stage === 'fazer' && pending.length > 1 && (
                <div className="mb-4 flex flex-wrap items-center gap-2">
                  {bulkCreator && (
                    <select
                      value={privacy}
                      onChange={(e) => setPrivacy(e.target.value)}
                      aria-label="Quem pode ver os vídeos aprovados"
                      className="rounded-lg border border-slate-700 bg-slate-900 px-2 py-2 text-xs"
                    >
                      <option value="">Quem pode ver…</option>
                      {bulkCreator.privacy_options.map((o) => (
                        <option key={o} value={o}>
                          {bulkCreator.privacy_labels[o] ?? o}
                        </option>
                      ))}
                    </select>
                  )}
                  <button
                    type="button"
                    disabled={approving || (!!bulkCreator && !privacy)}
                    onClick={() => void approveAll()}
                    className={`${btn} bg-emerald-400 text-slate-950 hover:bg-emerald-300`}
                  >
                    {approving ? 'Aprovando…' : `Aprovar os ${pending.length}`}
                  </button>
                </div>
              )}

              {loading && !error && (
                <div className="space-y-2" aria-label="Carregando os vídeos">
                  {[0, 1, 2, 3].map((i) => (
                    <div key={i} className="h-24 animate-pulse rounded-xl bg-slate-900 motion-reduce:animate-none" />
                  ))}
                </div>
              )}
              {!loading && entries.length === 0 && (
                <Empty title={EMPTY[stage].title}>{EMPTY[stage].text}</Empty>
              )}
              <ul className="space-y-2">
                {entries.map((e, i) => {
                  const on = e.id === entry?.id
                  const heading = e.group && e.group !== entries[i - 1]?.group
                  return (
                    <li key={e.id} id={e.id} className={`scroll-mt-4 ${heading && i > 0 ? 'pt-5' : ''}`}>
                      {heading && (
                        <h2 className="mb-2 text-sm font-semibold text-slate-300">
                          {e.group} <span className="font-normal text-slate-500">({entries.filter((x) => x.group === e.group).length})</span>
                        </h2>
                      )}
                      <button
                        type="button"
                        aria-expanded={wide ? undefined : on}
                        aria-current={wide && on ? 'true' : undefined}
                        onClick={() => setPicked(!wide && on ? null : { entry: e.id })}
                        className={`flex w-full items-center gap-4 rounded-xl border p-2.5 pr-4 text-left transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 ${
                          on ? 'border-cyan-300/70 bg-cyan-950/40' : 'border-slate-800 bg-slate-900/50 hover:border-slate-600'
                        }`}
                      >
                        <img src={thumbUrl(e.video)} alt="" loading="lazy" className="h-20 w-[45px] shrink-0 rounded-md bg-slate-800 object-cover" />
                        {stage === 'programados' && e.when && (
                          <span className="font-display w-14 shrink-0 text-lg font-semibold text-cyan-200 tabular-nums">{hour(e.when)}</span>
                        )}
                        <span className="min-w-0 flex-1 space-y-1.5">
                          <span className="block truncate font-medium text-slate-100">{e.video.title}</span>
                          <span className="flex flex-wrap items-center gap-1.5">
                            {e.posts.map((p) => (
                              <Destination key={p.id} post={p} />
                            ))}
                            {stage === 'prontos' && (
                              <span className="text-xs text-slate-400">
                                {e.video.duration ? `${Math.round(e.video.duration)} s, ` : ''}sem destino
                              </span>
                            )}
                            {stage === 'fazer' && e.when && (
                              <span className="text-xs text-slate-400">marcado para {e.posts[0].local_label.toLowerCase()}</span>
                            )}
                          </span>
                        </span>
                        {e.posts.some((p) => repeats.has(p.id)) && (
                          <span title="Repetido no mesmo perfil" className="text-amber-300">
                            <Icon name="warning" className="h-5 w-5" />
                            <span className="sr-only">Repetido no mesmo perfil</span>
                          </span>
                        )}
                        <Icon name="chevron" className={`h-4 w-4 text-slate-500 transition-transform ${!wide && on ? 'rotate-90' : ''}`} />
                      </button>
                      {!wide && on && <div className="mt-2">{inspector}</div>}
                    </li>
                  )
                })}
              </ul>

              {stage === 'postados' && cancelled.length > 0 && (
                <details className="mt-6 text-sm text-slate-400">
                  <summary className="cursor-pointer hover:text-slate-200">Cancelados ({cancelled.length})</summary>
                  <ul className="mt-2 divide-y divide-slate-800 border-y border-slate-800">
                    {cancelled.map((p) => (
                      <li key={p.id} className="flex items-center gap-3 py-2">
                        <PlatformIcon platform={p.platform} />
                        <span className="min-w-0 flex-1 truncate">
                          {p.clip_title} <span className="text-slate-500">· {p.local_label}</span>
                        </span>
                        <button
                          type="button"
                          onClick={() =>
                            void apiDelete(`/publishing/posts/${p.id}`).then(reload, (err: unknown) =>
                              setError(err instanceof ApiError ? err.message : 'Não foi possível apagar.'),
                            )
                          }
                          className={`${btn} text-slate-300 hover:bg-slate-800`}
                        >
                          Apagar do histórico
                        </button>
                      </li>
                    ))}
                  </ul>
                </details>
              )}
              {stage === 'prontos' && (
                <p className="mt-6 text-sm text-slate-400">
                  Criar mais:{' '}
                  <Link to="/studio" className="text-slate-200 underline underline-offset-2 hover:text-white">Studio IA</Link> ou{' '}
                  <Link to="/cortes" className="text-slate-200 underline underline-offset-2 hover:text-white">Motor de Cortes</Link>.
                </p>
              )}
            </div>
            {wide && <div className="sticky top-6 max-h-[calc(100vh-3rem)] overflow-y-auto">{inspector}</div>}
          </div>
        </>
      )}
    </section>
  )
}
