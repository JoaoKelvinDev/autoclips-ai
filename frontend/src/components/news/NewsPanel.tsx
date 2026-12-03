import { useCallback, useEffect, useRef, useState } from 'react'
import { formatRelative, formatTime } from '../../lib/format'
import { ApiError, apiGet, apiPost } from '../../services/api'
import type { NewsListResponse, NewsSourceView } from '../../types/news'
import { NewsCard } from './NewsCard'

const PAGE_SIZE = 20
const POLL_MS = 1500

const STATUS: Record<NewsSourceView['status'], { label: string; cls: string }> = {
  active: { label: 'ativa', cls: 'text-emerald-300' },
  rate_limited: { label: 'em espera (limite)', cls: 'text-amber-300' },
  error: { label: 'com erro', cls: 'text-rose-300' },
  disabled: { label: 'desativada', cls: 'text-slate-500' },
  restricted: { label: 'restrita', cls: 'text-slate-400' },
  needs_credentials: { label: 'precisa de chave', cls: 'text-amber-300' },
}

const selectCls =
  'w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100 focus-visible:outline-2 focus-visible:outline-rose-400'

export function NewsPanel() {
  const [period, setPeriod] = useState('24h')
  const [sort, setSort] = useState('coverage')
  const [minSources, setMinSources] = useState(1)
  const [q, setQ] = useState('')
  const [qInput, setQInput] = useState('')
  const [page, setPage] = useState(1)
  const [data, setData] = useState<NewsListResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [refreshing, setRefreshing] = useState(false)
  const [reloadKey, setReloadKey] = useState(0)
  const autoTried = useRef(false)

  const reload = useCallback(() => setReloadKey((k) => k + 1), [])

  const refresh = useCallback(async () => {
    setRefreshing(true)
    setNotice(null)
    try {
      await apiPost('/trends/news/refresh', {})
    } catch (err) {
      setNotice(err instanceof ApiError ? err.message : 'Não foi possível atualizar agora.')
    } finally {
      setRefreshing(false)
      reload()
    }
  }, [reload])

  useEffect(() => {
    const ctrl = new AbortController()
    let timer: number | undefined
    const params = new URLSearchParams({
      period,
      sort,
      min_sources: String(minSources),
      page: String(page),
      page_size: String(PAGE_SIZE),
    })
    if (q.trim()) params.set('q', q.trim())
    apiGet<NewsListResponse>(`/trends/news?${params}`, ctrl.signal)
      .then((res) => {
        setData(res)
        setError(null)
        if (res.run.status === 'running') timer = window.setTimeout(reload, POLL_MS)
        // Primeira abertura (ou dados vencidos): coleta automaticamente uma vez.
        const r = res.run
        if (!autoTried.current && (r.status === 'never' || (r.is_stale && r.status !== 'running'))) {
          autoTried.current = true
          void refresh()
        }
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(err instanceof ApiError ? err.message : 'Erro inesperado.')
      })
    return () => {
      ctrl.abort()
      if (timer) window.clearTimeout(timer)
    }
  }, [period, sort, minSources, q, page, reloadKey, reload, refresh])

  const run = data?.run
  const running = run?.status === 'running' || refreshing
  const activeCount = data?.sources.filter((s) => s.status === 'active').length ?? 0
  const failing = data?.sources.filter((s) => s.status !== 'active' && s.status !== 'disabled') ?? []
  const totalPages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1

  return (
    <div>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold tracking-tight">Notícias em alta</h2>
          <p className="mt-1 max-w-2xl text-sm text-slate-400">
            Assuntos com mais cobertura jornalística recente, agrupados a partir de feeds públicos de veículos. O score
            mede atenção editorial, não veracidade nem audiência.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void refresh()}
          disabled={running}
          className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-semibold hover:bg-rose-500 disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-rose-300"
        >
          {running ? 'Atualizando…' : 'Atualizar notícias'}
        </button>
      </div>

      <div className="mt-6 grid gap-3 sm:grid-cols-3">
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4">
          <p className="text-xs text-slate-500">Assuntos no período</p>
          <p className="mt-1 text-2xl font-semibold tabular-nums">{data ? data.total : '—'}</p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4">
          <p className="text-xs text-slate-500">Fontes ativas</p>
          <p className="mt-1 text-2xl font-semibold tabular-nums">
            {data ? `${activeCount} de ${data.sources.filter((s) => s.status !== 'disabled').length}` : '—'}
          </p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4">
          <p className="text-xs text-slate-500">Última coleta concluída</p>
          <p className="mt-1 text-lg font-semibold">
            {data?.last_success_at ? formatRelative(data.last_success_at) : 'nunca'}
            {run?.is_stale && data?.last_success_at && (
              <span className="ml-2 rounded-full border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 align-middle text-xs font-medium text-amber-300">
                dados antigos
              </span>
            )}
          </p>
          {data?.last_success_at && <p className="text-xs text-slate-500">{formatTime(data.last_success_at)}</p>}
        </div>
      </div>

      {data && (
        <details className="mt-4 rounded-xl border border-slate-800 bg-slate-900/40 p-4 text-sm">
          <summary className="cursor-pointer text-slate-300">
            Fontes ({activeCount} ativas{failing.length > 0 && `, ${failing.length} com problema`})
          </summary>
          <ul className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {data.sources.map((s) => (
              <li key={s.key} className="rounded-lg border border-slate-800 p-3">
                <p className="flex items-center justify-between gap-2">
                  <span className="font-medium">{s.publisher_name}</span>
                  <span className={`text-xs ${STATUS[s.status].cls}`}>{STATUS[s.status].label}</span>
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  {s.source_kind === 'rss' ? 'Feed RSS público' : 'Agregador GDELT (opcional)'}
                  {s.last_sync_at && ` · lido ${formatRelative(s.last_sync_at)}`}
                </p>
                {s.last_error_message && <p className="mt-1 text-xs text-amber-300/90">{s.last_error_message}</p>}
                {s.blocked_until && (
                  <p className="mt-1 text-xs text-slate-500">Nova tentativa após {formatTime(s.blocked_until)}</p>
                )}
                {!s.terms_checked_at && (
                  <p className="mt-1 text-[11px] text-slate-600">Termos de uso ainda não revisados para uso comercial.</p>
                )}
              </li>
            ))}
          </ul>
        </details>
      )}

      <div className="mt-4 rounded-xl border border-slate-800 bg-slate-900/40 p-4">
        <form
          className="flex flex-col gap-2 sm:flex-row"
          onSubmit={(e) => {
            e.preventDefault()
            setPage(1)
            setQ(qInput)
          }}
        >
          <label className="sr-only" htmlFor="news-search">
            Filtrar assuntos por palavra
          </label>
          <input
            id="news-search"
            type="search"
            value={qInput}
            maxLength={200}
            onChange={(e) => setQInput(e.target.value)}
            placeholder="Filtrar assuntos por palavra (ex.: Aneel, Copa, inflação)"
            className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm placeholder:text-slate-500 focus-visible:outline-2 focus-visible:outline-rose-400"
          />
          <button
            type="submit"
            className="rounded-lg bg-slate-800 px-4 py-2 text-sm font-medium hover:bg-slate-700 focus-visible:outline-2 focus-visible:outline-rose-400"
          >
            Filtrar
          </button>
        </form>
        <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
          <label className="block">
            <span className="mb-1 block text-xs font-medium text-slate-400">Período</span>
            <select className={selectCls} value={period} onChange={(e) => {
                setPage(1)
                setPeriod(e.target.value)
              }}>
              <option value="6h">Últimas 6 horas</option>
              <option value="24h">Últimas 24 horas</option>
              <option value="72h">Últimas 72 horas</option>
            </select>
          </label>
          <label className="block">
            <span className="mb-1 block text-xs font-medium text-slate-400">Mínimo de veículos</span>
            <select
              className={selectCls}
              value={minSources}
              onChange={(e) => {
                setPage(1)
                setMinSources(Number(e.target.value))
              }}
            >
              <option value={1}>1 ou mais</option>
              <option value={2}>2 ou mais</option>
              <option value={3}>3 ou mais</option>
            </select>
          </label>
          <label className="block">
            <span className="mb-1 block text-xs font-medium text-slate-400">Ordenar por</span>
            <select className={selectCls} value={sort} onChange={(e) => {
                setPage(1)
                setSort(e.target.value)
              }}>
              <option value="coverage">Cobertura (score)</option>
              <option value="sources">Mais veículos</option>
              <option value="recent">Mais recentes</option>
            </select>
          </label>
        </div>
      </div>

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
      {run && (run.status === 'error' || run.status === 'interrupted') && (
        <div role="alert" className="mt-4 rounded-xl border border-rose-500/30 bg-rose-500/5 p-4 text-sm text-rose-200">
          {run.status === 'interrupted'
            ? 'A última coleta foi interrompida. Tente atualizar de novo.'
            : 'A última coleta falhou em todas as fontes. Mostrando o que já estava salvo.'}
        </div>
      )}
      {run?.status === 'partial' && (
        <p className="mt-4 text-xs text-amber-300/90">
          Coleta parcial: {Object.keys(run.errors).length} fonte(s) não responderam na última atualização (detalhes em
          “Fontes”).
        </p>
      )}

      <div className="mt-6 space-y-4" aria-busy={running}>
        {!data && !error && <p className="text-sm text-slate-400">Carregando…</p>}
        {running && data?.total === 0 && <p className="text-sm text-slate-400">Lendo os feeds dos veículos…</p>}
        {data && data.total === 0 && !running && run?.status !== 'never' && (
          <p className="text-sm text-slate-400">Nenhum assunto encontrado com estes filtros.</p>
        )}
        {data?.items.map((c) => (
          <NewsCard key={c.id} cluster={c} onChanged={reload} />
        ))}
        {totalPages > 1 && (
          <nav className="flex items-center justify-center gap-3 pt-2" aria-label="Paginação de notícias">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
              className="rounded-lg bg-slate-800 px-3 py-1.5 text-sm hover:bg-slate-700 disabled:opacity-40"
            >
              Anterior
            </button>
            <span className="text-sm text-slate-400 tabular-nums">
              Página {page} de {totalPages}
            </span>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
              className="rounded-lg bg-slate-800 px-3 py-1.5 text-sm hover:bg-slate-700 disabled:opacity-40"
            >
              Próxima
            </button>
          </nav>
        )}
      </div>

      <details className="mt-8 text-xs text-slate-500">
        <summary className="cursor-pointer text-slate-400 hover:text-slate-200">Como funciona e limitações</summary>
        <ul className="mt-2 list-disc space-y-1 pl-5">
          <li>Fontes: feeds RSS públicos de veículos brasileiros; o GDELT é opcional e costuma limitar o acesso.</li>
          <li>Matérias parecidas são agrupadas por termos em comum nas manchetes. Se errar, use “Separar”.</li>
          <li>Republicações do mesmo texto não contam como veículo independente.</li>
          <li>O resumo usa apenas manchetes reais com atribuição; as matérias completas não são lidas.</li>
          <li>Não há verificação de fatos automática: “fonte única” significa que só um veículo noticiou.</li>
        </ul>
      </details>
    </div>
  )
}
