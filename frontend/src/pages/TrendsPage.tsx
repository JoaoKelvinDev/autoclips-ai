import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { VideoCard } from '../components/trends/VideoCard'
import { formatRelative, formatTime } from '../lib/format'
import { ApiError, apiGet, apiPost } from '../services/api'
import type { SourcesResponse, SourceView, TrendFilters, VideosResponse } from '../types/trends'

const PAGE_SIZE = 24
const POLL_MS = 1500
// Sugestões de temas para a busca (editáveis aqui).
const SUGGESTED_TOPICS = ['inteligência artificial', 'futebol', 'finanças pessoais', 'receitas', 'curiosidades']

const DEFAULT_FILTERS: TrendFilters = {
  platform: 'youtube',
  region: 'BR',
  niche: 'all',
  q: '',
  period: '7d',
  language: 'pt',
  sort: 'trend',
  page: 1,
}

const SOURCE_STATUS: Record<SourceView['status'], { label: string; cls: string }> = {
  active: { label: 'Ativa', cls: 'text-emerald-300 border-emerald-500/40 bg-emerald-500/10' },
  needs_credentials: { label: 'Precisa de chave', cls: 'text-amber-300 border-amber-500/40 bg-amber-500/10' },
  quota_exceeded: { label: 'Quota esgotada', cls: 'text-amber-300 border-amber-500/40 bg-amber-500/10' },
  restricted: { label: 'Acesso pendente', cls: 'text-slate-300 border-slate-600 bg-slate-800/60' },
  disabled: { label: 'Desativada', cls: 'text-slate-400 border-slate-700 bg-slate-800/60' },
  error: { label: 'Com erro', cls: 'text-rose-300 border-rose-500/40 bg-rose-500/10' },
}

function toQuery(f: TrendFilters): string {
  const p = new URLSearchParams({
    platform: f.platform,
    region: f.region,
    niche: f.niche,
    period: f.period,
    sort: f.sort,
    page: String(f.page),
    page_size: String(PAGE_SIZE),
  })
  if (f.q.trim()) p.set('q', f.q.trim())
  if (f.language) p.set('language', f.language)
  return p.toString()
}

function refreshBody(f: TrendFilters) {
  return {
    platform: f.platform,
    region: f.region,
    niche: f.niche,
    q: f.q.trim() || null,
    period: f.period,
    language: f.language || null,
  }
}

const selectCls =
  'w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100 focus-visible:outline-2 focus-visible:outline-rose-400 disabled:cursor-not-allowed disabled:opacity-50'

function Field({ label, hint, children }: { label: string; hint?: string; children: React.ReactNode }) {
  return (
    <label className="block min-w-0">
      <span className="mb-1 block text-xs font-medium text-slate-400">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-[11px] text-slate-500">{hint}</span>}
    </label>
  )
}

export function TrendsPage() {
  const [sources, setSources] = useState<SourcesResponse | null>(null)
  const [filters, setFilters] = useState<TrendFilters>(DEFAULT_FILTERS)
  const [searchInput, setSearchInput] = useState('')
  const [data, setData] = useState<VideosResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [refreshing, setRefreshing] = useState(false)
  const [reloadKey, setReloadKey] = useState(0)
  const autoTried = useRef(new Set<string>())

  const loadSources = useCallback(() => {
    apiGet<SourcesResponse>('/trends/sources')
      .then((res) => {
        setSources(res)
        setFilters((f) => (f === DEFAULT_FILTERS ? { ...f, region: res.default_region } : f))
      })
      .catch(() => setSources(null))
  }, [])

  useEffect(loadSources, [loadSources])

  const youtube = sources?.sources.find((s) => s.platform === 'youtube') ?? null
  const queryKey = useMemo(() => JSON.stringify(refreshBody(filters)), [filters])

  const triggerRefresh = useCallback(async () => {
    setRefreshing(true)
    setNotice(null)
    try {
      await apiPost('/trends/refresh', refreshBody(filters))
    } catch (err) {
      setNotice(err instanceof ApiError ? err.message : 'Não foi possível atualizar agora.')
      loadSources()
    } finally {
      setRefreshing(false)
      setReloadKey((k) => k + 1)
    }
  }, [filters, loadSources])

  // Carrega o cache da consulta atual; acompanha a atualização enquanto estiver rodando.
  useEffect(() => {
    const ctrl = new AbortController()
    let timer: number | undefined
    apiGet<VideosResponse>(`/trends/videos?${toQuery(filters)}`, ctrl.signal)
      .then((res) => {
        setData(res)
        setError(null)
        setLoading(false)
        if (res.query.status === 'running') {
          timer = window.setTimeout(() => setReloadKey((k) => k + 1), POLL_MS)
        }
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(err instanceof ApiError ? err.message : 'Erro inesperado.')
        setLoading(false)
      })
    return () => {
      ctrl.abort()
      if (timer) window.clearTimeout(timer)
    }
  }, [filters, reloadKey])

  // Atualiza fontes/quota quando uma coleta termina.
  const lastStatus = useRef<string | null>(null)
  useEffect(() => {
    const status = data?.query.status ?? null
    if (lastStatus.current === 'running' && status !== 'running') loadSources()
    lastStatus.current = status
  }, [data?.query.status, loadSources])

  // Primeira visita a uma consulta (ou cache vencido): busca na fonte automaticamente, uma vez.
  useEffect(() => {
    if (!data || youtube?.status !== 'active' || filters.platform !== 'youtube') return
    const q = data.query
    const needs = q.status === 'never' || (q.status === 'ok' && q.is_stale)
    if (needs && !autoTried.current.has(queryKey)) {
      autoTried.current.add(queryKey)
      void triggerRefresh()
    }
  }, [data, youtube?.status, filters.platform, queryKey, triggerRefresh])

  const update = (patch: Partial<TrendFilters>) => setFilters((f) => ({ ...f, page: 1, ...patch }))

  const query = data?.query
  const isChart = query?.mode === 'chart'
  const running = query?.status === 'running' || refreshing
  const activeSources = sources?.sources.filter((s) => s.status === 'active').length ?? 0
  const totalPages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1
  const canRefresh = filters.platform === 'youtube' && youtube?.status === 'active' && !running

  return (
    <section className="mx-auto max-w-7xl">
      {/* Cabeçalho */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Radar de Tendências</h1>
          <p className="mt-1 max-w-2xl text-sm text-slate-400">
            Vídeos com sinais de popularidade nas fontes habilitadas. O score é interno e relativo a cada consulta,
            não uma classificação oficial da plataforma.
          </p>
        </div>
        <div className="flex flex-col items-end gap-1">
          <button
            type="button"
            onClick={() => void triggerRefresh()}
            disabled={!canRefresh}
            className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-semibold hover:bg-rose-500 disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-rose-300"
          >
            {running ? 'Atualizando…' : 'Atualizar'}
          </button>
          {query && (
            <span className="text-xs text-slate-500">
              Custo estimado: {query.estimated_quota_cost} unidade{query.estimated_quota_cost > 1 ? 's' : ''} da quota
            </span>
          )}
        </div>
      </div>

      {/* Resumo */}
      <div className="mt-6 grid gap-3 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4">
          <p className="text-xs text-slate-500">Vídeos nesta consulta</p>
          <p className="mt-1 text-2xl font-semibold tabular-nums">{data ? data.total : '—'}</p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4">
          <p className="text-xs text-slate-500">Fontes ativas</p>
          <p className="mt-1 text-2xl font-semibold tabular-nums">
            {sources ? `${activeSources} de ${sources.sources.length}` : '—'}
          </p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4">
          <p className="text-xs text-slate-500">Última sincronização desta consulta</p>
          <p className="mt-1 text-lg font-semibold">
            {query?.fetched_at ? formatRelative(query.fetched_at) : 'nunca'}
            {query?.fetched_at && query.is_stale && (
              <span className="ml-2 rounded-full border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 align-middle text-xs font-medium text-amber-300">
                cache antigo
              </span>
            )}
          </p>
          {query?.fetched_at && <p className="text-xs text-slate-500">{formatTime(query.fetched_at)}</p>}
        </div>
      </div>

      {/* Estado das fontes */}
      {sources && (
        <ul className="mt-4 grid gap-3 md:grid-cols-3" aria-label="Estado das fontes">
          {sources.sources.map((s) => (
            <li key={s.platform} className="rounded-xl border border-slate-800 bg-slate-900/40 p-4">
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium">
                  {sources.platforms.find((p) => p.value === s.platform)?.label ?? s.platform}
                </span>
                <span className={`rounded-full border px-2 py-0.5 text-xs font-medium ${SOURCE_STATUS[s.status].cls}`}>
                  {SOURCE_STATUS[s.status].label}
                </span>
              </div>
              <p className="mt-2 text-xs text-slate-400">{s.message}</p>
              {s.quota && (
                <p className="mt-2 text-xs text-slate-500">
                  Quota hoje (estimativa local): {s.quota.units_used_today.toLocaleString('pt-BR')} de{' '}
                  {s.quota.daily_limit.toLocaleString('pt-BR')} unidades
                </p>
              )}
              {s.external_url && (
                <a
                  href={s.external_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="mt-2 inline-block text-xs font-medium text-rose-300 hover:text-rose-200"
                >
                  Abrir página oficial externa ↗
                </a>
              )}
            </li>
          ))}
        </ul>
      )}

      {/* Filtros */}
      <div className="mt-6 rounded-xl border border-slate-800 bg-slate-900/40 p-4">
        <form
          className="flex flex-col gap-2 sm:flex-row"
          onSubmit={(e) => {
            e.preventDefault()
            update({ q: searchInput })
          }}
        >
          <label className="sr-only" htmlFor="trend-search">
            Buscar tema ou palavra-chave
          </label>
          <input
            id="trend-search"
            type="search"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            maxLength={200}
            placeholder="Buscar tema ou palavra-chave (ex.: inteligência artificial)"
            className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm placeholder:text-slate-500 focus-visible:outline-2 focus-visible:outline-rose-400"
          />
          <button
            type="submit"
            className="rounded-lg bg-slate-800 px-4 py-2 text-sm font-medium hover:bg-slate-700 focus-visible:outline-2 focus-visible:outline-rose-400"
          >
            Buscar
          </button>
          {filters.q && (
            <button
              type="button"
              onClick={() => {
                setSearchInput('')
                update({ q: '' })
              }}
              className="rounded-lg px-3 py-2 text-sm text-slate-400 hover:text-white"
            >
              Limpar busca
            </button>
          )}
        </form>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <span className="text-xs text-slate-500">Sugestões:</span>
          {SUGGESTED_TOPICS.map((t) => (
            <button
              key={t}
              type="button"
              onClick={() => {
                setSearchInput(t)
                update({ q: t })
              }}
              className="rounded-full border border-slate-700 px-3 py-1 text-xs text-slate-300 hover:border-slate-500 hover:text-white"
            >
              {t}
            </button>
          ))}
          <span className="text-[11px] text-slate-500">Cada busca nova consome 101 unidades da quota diária gratuita.</span>
        </div>

        <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
          <Field label="Plataforma">
            <select className={selectCls} value={filters.platform} onChange={(e) => update({ platform: e.target.value })}>
              {(sources?.platforms ?? [{ value: 'youtube', label: 'YouTube' }]).map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Região">
            <select className={selectCls} value={filters.region} onChange={(e) => update({ region: e.target.value })}>
              {(sources?.regions ?? [{ value: 'BR', label: 'Brasil' }]).map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Nicho">
            <select className={selectCls} value={filters.niche} onChange={(e) => update({ niche: e.target.value })}>
              {(sources?.niches ?? [{ value: 'all', label: 'Todos' }]).map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Período" hint={isChart ? 'Não se aplica ao gráfico Populares' : undefined}>
            <select
              className={selectCls}
              value={filters.period}
              disabled={isChart}
              onChange={(e) => update({ period: e.target.value })}
            >
              {(sources?.periods ?? []).map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Idioma" hint={isChart ? 'Só vale para buscas por tema' : undefined}>
            <select
              className={selectCls}
              value={filters.language}
              disabled={isChart}
              onChange={(e) => update({ language: e.target.value })}
            >
              <option value="">Qualquer</option>
              {(sources?.languages ?? []).map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Ordenar por">
            <select className={selectCls} value={filters.sort} onChange={(e) => update({ sort: e.target.value })}>
              {(sources?.sorts ?? []).map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          </Field>
        </div>

        {query && query.notes.length > 0 && (
          <ul className="mt-3 space-y-1 text-xs text-slate-400">
            {query.notes.map((n) => (
              <li key={n}>ⓘ {n}</li>
            ))}
          </ul>
        )}
      </div>

      {/* Mensagens */}
      {notice && (
        <div role="status" className="mt-4 rounded-xl border border-amber-500/30 bg-amber-500/5 p-4 text-sm text-amber-200">
          {notice}
        </div>
      )}
      {error && (
        <div role="alert" className="mt-4 rounded-xl border border-rose-500/30 bg-rose-500/5 p-4 text-sm text-rose-200">
          {error}
        </div>
      )}
      {query && (query.status === 'error' || query.status === 'interrupted') && (
        <div role="alert" className="mt-4 rounded-xl border border-rose-500/30 bg-rose-500/5 p-4 text-sm text-rose-200">
          <p className="font-medium">A última atualização falhou.</p>
          <p className="mt-1">{query.error_message}</p>
          {data && data.total > 0 && <p className="mt-1 text-rose-300/80">Mostrando os dados da coleta anterior.</p>}
        </div>
      )}
      {query?.status === 'source_unavailable' && (
        <div className="mt-4 rounded-xl border border-slate-700 bg-slate-900/40 p-4 text-sm text-slate-300">
          <p className="font-medium">Sem coleta automática para esta plataforma.</p>
          <p className="mt-1 text-slate-400">{query.error_message}</p>
          <p className="mt-1 text-slate-400">
            Você pode explorar pela página oficial e colar o link do vídeo no Motor de Cortes.
          </p>
        </div>
      )}
      {filters.platform === 'youtube' && youtube?.status === 'needs_credentials' && (
        <div className="mt-4 rounded-xl border border-amber-500/30 bg-amber-500/5 p-4 text-sm text-amber-200">
          {youtube.message}
        </div>
      )}

      {/* Feed */}
      <div className="mt-6" aria-busy={running || loading}>
        {loading && !data && <p className="text-sm text-slate-400">Carregando…</p>}
        {running && data?.total === 0 && (
          <p className="text-sm text-slate-400">Consultando o YouTube… isso leva alguns segundos.</p>
        )}
        {data && data.total === 0 && !running && query?.status === 'ok' && (
          <p className="text-sm text-slate-400">A fonte não retornou vídeos para estes filtros.</p>
        )}
        {data && data.items.length > 0 && (
          <>
            {running && <p className="mb-3 text-xs text-slate-400">Atualizando em segundo plano…</p>}
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3 2xl:grid-cols-4">
              {data.items.map((v) => (
                <VideoCard key={v.id} video={v} />
              ))}
            </div>
            {totalPages > 1 && (
              <nav className="mt-6 flex items-center justify-center gap-3" aria-label="Paginação">
                <button
                  type="button"
                  disabled={filters.page <= 1}
                  onClick={() => setFilters((f) => ({ ...f, page: f.page - 1 }))}
                  className="rounded-lg bg-slate-800 px-3 py-1.5 text-sm hover:bg-slate-700 disabled:opacity-40"
                >
                  Anterior
                </button>
                <span className="text-sm text-slate-400 tabular-nums">
                  Página {filters.page} de {totalPages}
                </span>
                <button
                  type="button"
                  disabled={filters.page >= totalPages}
                  onClick={() => setFilters((f) => ({ ...f, page: f.page + 1 }))}
                  className="rounded-lg bg-slate-800 px-3 py-1.5 text-sm hover:bg-slate-700 disabled:opacity-40"
                >
                  Próxima
                </button>
              </nav>
            )}
          </>
        )}
      </div>

      {sources && (
        <details className="mt-8 text-xs text-slate-500">
          <summary className="cursor-pointer text-slate-400 hover:text-slate-200">Limitações das fontes</summary>
          <ul className="mt-2 list-disc space-y-1 pl-5">
            {sources.youtube_capabilities.notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
            <li>O crescimento só aparece depois de duas coletas com pelo menos 15 minutos de intervalo.</li>
          </ul>
        </details>
      )}
    </section>
  )
}
