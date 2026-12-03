import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { saveStudioHandoff } from '../../lib/handoff'
import { formatRelative, formatTime } from '../../lib/format'
import { ApiError, apiGet, apiPost } from '../../services/api'
import type { ArticleView, ClusterCard, ClusterDetail } from '../../types/news'

const LABEL_STYLE: Record<string, string> = {
  'Cobertura em alta': 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300',
  'Cobertura em andamento': 'border-sky-500/40 bg-sky-500/10 text-sky-300',
  'Cobertura estável': 'border-slate-600 bg-slate-800/60 text-slate-300',
}

const VERIFICATION: Record<string, { text: string; cls: string }> = {
  multi_source: { text: 'Vários veículos', cls: 'text-emerald-300' },
  single_source: { text: 'Fonte única', cls: 'text-amber-300' },
  conflicting_reports: { text: 'Versões conflitantes', cls: 'text-rose-300' },
  reviewed: { text: 'Revisado', cls: 'text-emerald-300' },
  unreviewed: { text: 'Não revisado', cls: 'text-slate-400' },
}

const CONFIDENCE: Record<string, string> = {
  corroborated: 'confirmado por 2+ veículos',
  single_source: 'um único veículo',
  conflicting: 'versões conflitantes',
  unverified: 'não verificado',
}

function ArticleRow({
  article,
  onDetach,
  detaching,
}: {
  article: ArticleView
  onDetach?: (id: string) => void
  detaching?: boolean
}) {
  const when = article.published_at
    ? `publicado ${formatRelative(article.published_at)}`
    : `data de publicação não informada · coletado ${formatRelative(article.discovered_at)}`
  return (
    <li className="py-2">
      <a
        href={article.canonical_url}
        target="_blank"
        rel="noopener noreferrer"
        className="text-sm leading-snug text-slate-100 hover:text-rose-200 hover:underline"
      >
        {article.title}
      </a>
      <p className="mt-0.5 text-xs text-slate-500">
        <span className="text-slate-300">{article.publisher_name}</span> · {when} · via {article.collected_via}
        {article.is_republication && (
          <span className="ml-2 rounded border border-slate-600 px-1 text-[10px] text-slate-400">republicação</span>
        )}
      </p>
      {onDetach && (
        <button
          type="button"
          disabled={detaching}
          onClick={() => onDetach(article.id)}
          className="mt-1 text-[11px] text-slate-500 hover:text-rose-300 disabled:opacity-50"
          title="Use quando a matéria trata de outro assunto"
        >
          Separar: não é o mesmo assunto
        </button>
      )}
    </li>
  )
}

export function NewsCard({ cluster, onChanged }: { cluster: ClusterCard; onChanged: () => void }) {
  const navigate = useNavigate()
  const [detail, setDetail] = useState<ClusterDetail | null>(null)
  const [expanded, setExpanded] = useState(false)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const verification = VERIFICATION[cluster.verification_status] ?? VERIFICATION.unreviewed

  const toggle = async () => {
    if (expanded) {
      setExpanded(false)
      return
    }
    setBusy(true)
    try {
      setDetail(await apiGet<ClusterDetail>(`/trends/news/${cluster.id}`))
      setExpanded(true)
    } catch (err) {
      setMessage(err instanceof ApiError ? err.message : 'Não foi possível carregar as matérias.')
    } finally {
      setBusy(false)
    }
  }

  const detach = async (articleId: string) => {
    setBusy(true)
    setMessage(null)
    try {
      await apiPost(`/trends/news/articles/${articleId}/detach`, {})
      setExpanded(false)
      setDetail(null)
      onChanged()
    } catch (err) {
      setMessage(err instanceof ApiError ? err.message : 'Não foi possível separar a matéria.')
    } finally {
      setBusy(false)
    }
  }

  const toStudio = async () => {
    let full = detail
    if (!full) {
      try {
        full = await apiGet<ClusterDetail>(`/trends/news/${cluster.id}`)
      } catch {
        full = null
      }
    }
    const articles = full?.articles ?? cluster.articles
    saveStudioHandoff({
      clusterId: cluster.id,
      topic: cluster.canonical_topic,
      summary: cluster.summary,
      sources: articles
        .filter((a) => !a.is_republication)
        .map((a) => ({ title: a.title, publisher: a.publisher_name, url: a.canonical_url, publishedAt: a.published_at })),
      capturedAt: new Date().toISOString(),
    })
    navigate('/studio')
  }

  const articles = expanded && detail ? detail.articles : cluster.articles.slice(0, 3)

  return (
    <article className="rounded-xl border border-slate-800 bg-slate-900/50 p-5">
      <div className="flex flex-wrap items-center gap-2">
        <span className={`rounded-full border px-2 py-0.5 text-xs font-medium ${LABEL_STYLE[cluster.coverage_label] ?? ''}`}>
          {cluster.coverage_label}
        </span>
        <span className="text-xs text-slate-400 tabular-nums" title="Score interno de atenção editorial">
          Score {cluster.coverage_score.toFixed(0)}/100
        </span>
        <span className={`text-xs font-medium ${verification.cls}`}>● {verification.text}</span>
        <span className="text-xs text-slate-500">
          {cluster.publisher_count} veículo{cluster.publisher_count !== 1 && 's'} · {cluster.independent_article_count}{' '}
          matéria{cluster.independent_article_count !== 1 && 's'}
          {cluster.republication_count > 0 && ` · ${cluster.republication_count} republicação(ões)`}
        </span>
      </div>

      <h3 className="mt-3 text-lg leading-snug font-semibold text-slate-100">{cluster.canonical_topic}</h3>
      <p className="mt-1 text-xs text-slate-500">
        Primeira matéria {formatRelative(cluster.first_seen_at)} · última {formatRelative(cluster.last_seen_at)} (
        {formatTime(cluster.last_seen_at)})
      </p>

      {cluster.summary && cluster.summary.key_claims.length > 0 && (
        <div className="mt-4 rounded-lg border border-slate-800 bg-slate-950/40 p-3">
          <p className="text-xs font-medium text-slate-400">O que os veículos noticiaram (resumo extrativo)</p>
          <ul className="mt-2 space-y-1.5">
            {cluster.summary.key_claims.map((c) => (
              <li key={c.claim} className="text-sm text-slate-300">
                {c.claim}{' '}
                <span
                  className={`text-xs ${c.confidence_label === 'corroborated' ? 'text-emerald-400' : 'text-amber-400'}`}
                >
                  ({CONFIDENCE[c.confidence_label]})
                </span>
              </li>
            ))}
          </ul>
          {cluster.summary.known_unknowns.length > 0 && (
            <ul className="mt-2 space-y-0.5 text-[11px] text-slate-500">
              {cluster.summary.known_unknowns.map((u) => (
                <li key={u}>⚠ {u}</li>
              ))}
            </ul>
          )}
        </div>
      )}

      <div className="mt-4">
        <p className="text-xs font-medium text-slate-400">
          Matérias {expanded ? `(${articles.length})` : `(mostrando ${articles.length} de ${cluster.article_count})`}
        </p>
        <ul className="divide-y divide-slate-800">
          {articles.map((a) => (
            <ArticleRow
              key={a.id}
              article={a}
              detaching={busy}
              onDetach={expanded && (detail?.articles.length ?? 0) > 1 ? detach : undefined}
            />
          ))}
        </ul>
      </div>

      <details className="mt-2 text-xs text-slate-400">
        <summary className="cursor-pointer text-slate-300 hover:text-white">Por que este assunto aparece aqui</summary>
        <p className="mt-2">{cluster.coverage_explanation}</p>
      </details>

      {message && (
        <p role="alert" className="mt-3 text-sm text-rose-300">
          {message}
        </p>
      )}

      <div className="mt-4 flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => void toggle()}
          disabled={busy}
          className="rounded-lg bg-slate-800 px-3 py-2 text-xs font-medium hover:bg-slate-700 disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-rose-400"
        >
          {expanded ? 'Mostrar menos' : `Ver todas as ${cluster.article_count} matérias`}
        </button>
        <a
          href={cluster.articles[0]?.canonical_url}
          target="_blank"
          rel="noopener noreferrer"
          className="rounded-lg bg-slate-800 px-3 py-2 text-xs font-medium hover:bg-slate-700 focus-visible:outline-2 focus-visible:outline-rose-400"
        >
          Abrir fonte original ↗
        </a>
        <button
          type="button"
          onClick={() => void toStudio()}
          className="rounded-lg bg-rose-600 px-3 py-2 text-xs font-semibold hover:bg-rose-500 focus-visible:outline-2 focus-visible:outline-rose-300"
        >
          Criar vídeo animado
        </button>
      </div>
    </article>
  )
}
