import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { saveHandoff, saveStudioVideoHandoff } from '../../lib/handoff'
import { formatCompact, formatDuration, formatInteger, formatPercent, formatRelative, formatTime } from '../../lib/format'
import type { VideoCardData } from '../../types/trends'

const PLATFORM_LABEL: Record<string, string> = { youtube: 'YouTube', tiktok: 'TikTok', instagram: 'Instagram' }

const BADGE_STYLE: Record<string, string> = {
  'Crescimento observado': 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300',
  'Popular na fonte': 'border-sky-500/40 bg-sky-500/10 text-sky-300',
  'Popularidade observada': 'border-violet-500/40 bg-violet-500/10 text-violet-300',
}

async function copyText(text: string): Promise<void> {
  if (navigator.clipboard && window.isSecureContext) {
    await navigator.clipboard.writeText(text)
    return
  }
  // Alternativa para contextos sem Clipboard API (ex.: acesso por IP na rede local).
  const area = document.createElement('textarea')
  area.value = text
  area.setAttribute('readonly', '')
  area.style.position = 'fixed'
  area.style.opacity = '0'
  document.body.appendChild(area)
  area.select()
  const ok = document.execCommand('copy')
  area.remove()
  if (!ok) throw new Error('copy failed')
}

function Metric({ label, value, missingHint }: { label: string; value: string | null; missingHint: string }) {
  return (
    <div className="min-w-0">
      <dt className="text-[11px] tracking-wide text-slate-500 uppercase">{label}</dt>
      {value === null ? (
        <dd className="text-sm text-slate-500" title={missingHint}>
          indisponível
        </dd>
      ) : (
        <dd className="text-sm font-medium text-slate-200 tabular-nums">{value}</dd>
      )}
    </div>
  )
}

export function VideoCard({ video }: { video: VideoCardData }) {
  const navigate = useNavigate()
  const [copyState, setCopyState] = useState<'idle' | 'ok' | 'error'>('idle')
  const duration = formatDuration(video.duration_seconds)
  const platform = PLATFORM_LABEL[video.platform] ?? video.platform

  const onCopy = async () => {
    try {
      await copyText(video.canonical_url)
      setCopyState('ok')
    } catch {
      setCopyState('error')
    }
    window.setTimeout(() => setCopyState('idle'), 2500)
  }

  const onGenerate = () => {
    saveHandoff({
      sourceUrl: video.canonical_url,
      title: video.title,
      platform: video.platform,
      creatorName: video.creator_name,
      thumbnailUrl: video.thumbnail_url,
      trendVideoId: video.id,
    })
    navigate('/cortes')
  }

  return (
    <article className="flex flex-col overflow-hidden rounded-xl border border-slate-800 bg-slate-900/50">
      <div className="relative aspect-video bg-slate-800">
        {video.thumbnail_url ? (
          <img
            src={video.thumbnail_url}
            alt=""
            loading="lazy"
            referrerPolicy="no-referrer"
            className="h-full w-full object-cover"
          />
        ) : (
          <div className="grid h-full place-items-center text-sm text-slate-500">Sem miniatura</div>
        )}
        <span className="absolute top-2 left-2 rounded-md bg-slate-950/80 px-2 py-0.5 text-xs font-medium text-white">
          {platform}
        </span>
        {video.live_now && (
          <span className="absolute top-2 right-2 rounded-md bg-rose-600 px-2 py-0.5 text-xs font-semibold">AO VIVO</span>
        )}
        {duration && (
          <span className="absolute right-2 bottom-2 rounded-md bg-slate-950/80 px-1.5 py-0.5 text-xs text-white tabular-nums">
            {duration}
          </span>
        )}
      </div>

      <div className="flex flex-1 flex-col gap-3 p-4">
        <div className="flex flex-wrap items-center gap-2">
          <span className={`rounded-full border px-2 py-0.5 text-xs font-medium ${BADGE_STYLE[video.badge] ?? ''}`}>
            {video.badge}
          </span>
          {video.trend_score !== null && (
            <span className="text-xs text-slate-400 tabular-nums" title="Score interno relativo a esta consulta">
              Score {video.trend_score.toFixed(0)}/100
            </span>
          )}
          {video.source_rank !== null && <span className="text-xs text-slate-500">#{video.source_rank} na fonte</span>}
        </div>

        <div>
          <h3 className="line-clamp-2 leading-snug font-medium text-slate-100" title={video.title}>
            {video.title}
          </h3>
          <p className="mt-1 truncate text-sm text-slate-400">
            {video.creator_name ?? 'Criador não informado'}
            {video.published_at && <> · publicado {formatRelative(video.published_at)}</>}
          </p>
        </div>

        <dl className="grid grid-cols-3 gap-2">
          <Metric label="Views" value={formatCompact(video.metrics.views)} missingHint="Não retornado pela fonte" />
          <Metric
            label="Curtidas"
            value={formatCompact(video.metrics.likes)}
            missingHint="Oculto pelo criador ou não retornado pela fonte"
          />
          <Metric
            label="Comentários"
            value={formatCompact(video.metrics.comments)}
            missingHint="Desativados pelo criador ou não retornados pela fonte"
          />
        </dl>

        {video.views_per_hour !== null ? (
          <p className="text-sm text-emerald-300">
            +{formatInteger(Math.round(video.views_per_hour))} views/hora entre coletas
            {video.relative_growth !== null && ` (${formatPercent(video.relative_growth)})`}
          </p>
        ) : (
          <p className="text-xs text-slate-500">
            Crescimento ainda não medido: precisa de pelo menos duas coletas ({video.snapshot_count} até agora).
          </p>
        )}

        {video.score_explanation && (
          <details className="text-xs text-slate-400">
            <summary className="cursor-pointer text-slate-300 hover:text-white">Como o score foi calculado</summary>
            <p className="mt-2">{video.score_explanation}</p>
            {video.engagement_rate !== null && (
              <p className="mt-1">Engajamento: {formatPercent(video.engagement_rate)} (curtidas + comentários / views).</p>
            )}
            {video.score_notes.length > 0 && (
              <ul className="mt-1 list-disc pl-4">
                {video.score_notes.map((n) => (
                  <li key={n}>{n}</li>
                ))}
              </ul>
            )}
          </details>
        )}

        <p className="text-xs text-slate-500">
          {video.discovery_origin && <>Origem: {video.discovery_origin} · </>}
          Dados coletados em {formatTime(video.last_metrics_at) ?? '—'}
        </p>

        <div className="mt-auto grid grid-cols-3 gap-2 pt-1">
          <button
            type="button"
            onClick={onCopy}
            className="rounded-lg bg-slate-800 px-2 py-2 text-xs font-medium hover:bg-slate-700 focus-visible:outline-2 focus-visible:outline-rose-400"
          >
            {copyState === 'ok' ? 'Link copiado!' : copyState === 'error' ? 'Falhou ao copiar' : 'Copiar link'}
          </button>
          <a
            href={video.canonical_url}
            target="_blank"
            rel="noopener noreferrer"
            className="rounded-lg bg-slate-800 px-2 py-2 text-center text-xs font-medium hover:bg-slate-700 focus-visible:outline-2 focus-visible:outline-rose-400"
          >
            Abrir no {platform}
          </a>
          <button
            type="button"
            onClick={onGenerate}
            className="rounded-lg bg-rose-600 px-2 py-2 text-xs font-semibold hover:bg-rose-500 focus-visible:outline-2 focus-visible:outline-rose-300"
          >
            Gerar cortes
          </button>
        </div>
        <button
          type="button"
          onClick={() => {
            saveStudioVideoHandoff({ trendVideoId: video.id, title: video.title, creatorName: video.creator_name })
            navigate('/studio')
          }}
          className="rounded-lg border border-slate-700 px-2 py-1.5 text-xs text-slate-300 hover:border-rose-400 hover:text-white"
        >
          Criar animação sobre este vídeo
        </button>
        <span className="sr-only" aria-live="polite">
          {copyState === 'ok' ? 'Link copiado para a área de transferência' : ''}
        </span>
      </div>
    </article>
  )
}
