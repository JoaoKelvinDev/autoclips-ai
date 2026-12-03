import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ProjectStatusBadge } from '../components/cortes/ProjectStatusBadge'
import { ClipsPanel } from '../components/cortes/ClipsPanel'
import { TranscriptPanel } from '../components/cortes/TranscriptPanel'
import { RightsCheckbox, UploadBox } from '../components/cortes/UploadBox'
import { formatBytes, formatDuration, formatTime } from '../lib/format'
import { ApiError, apiDelete, apiGet, apiPost } from '../services/api'
import type { JobView, ProjectView, SourceCapabilities } from '../types/projects'

const POLL_MS = 1000

function Steps({ project, job }: { project: ProjectView; job: JobView }) {
  const steps = [
    { key: 'validating', label: 'Validando origem' },
    ...(project.source_type === 'url' ? [{ key: 'downloading', label: 'Obtendo mídia' }] : []),
    { key: 'inspecting', label: 'Extraindo metadados e miniatura' },
  ]
  const order = ['queued', 'downloading', 'inspecting', 'completed']
  const current = order.indexOf(job.status)
  return (
    <ol className="space-y-2">
      {steps.map((s) => {
        const idx = s.key === 'validating' ? 0 : order.indexOf(s.key)
        const done = s.key === 'validating' ? current >= 0 : current > idx
        const active = job.status === s.key
        return (
          <li key={s.key} className="flex items-center gap-3 text-sm">
            <span
              className={`grid h-5 w-5 place-items-center rounded-full text-[10px] ${
                done ? 'bg-emerald-500 text-slate-950' : active ? 'bg-sky-500 text-slate-950' : 'bg-slate-800 text-slate-500'
              }`}
              aria-hidden
            >
              {done ? '✓' : active ? '…' : ''}
            </span>
            <span className={active ? 'text-white' : done ? 'text-slate-300' : 'text-slate-500'}>{s.label}</span>
            {active && job.progress !== null && (
              <span className="text-xs text-slate-400 tabular-nums">{job.progress.toLocaleString('pt-BR')}%</span>
            )}
          </li>
        )
      })}
    </ol>
  )
}

export function ProjectPage() {
  const { projectId = '' } = useParams()
  const navigate = useNavigate()
  const [project, setProject] = useState<ProjectView | null>(null)
  const [caps, setCaps] = useState<SourceCapabilities | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [rights, setRights] = useState(false)
  const [busy, setBusy] = useState(false)
  const [reloadKey, setReloadKey] = useState(0)
  const [language, setLanguage] = useState('auto')
  const videoRef = useRef<HTMLVideoElement | null>(null)
  const reload = useCallback(() => setReloadKey((k) => k + 1), [])

  useEffect(() => {
    apiGet<SourceCapabilities>('/sources/capabilities').then(setCaps).catch(() => setCaps(null))
  }, [])

  useEffect(() => {
    const ctrl = new AbortController()
    let timer: number | undefined
    apiGet<ProjectView>(`/projects/${projectId}`, ctrl.signal)
      .then((p) => {
        setProject(p)
        setError(null)
        if (['ingesting', 'transcribing', 'analyzing', 'rendering'].includes(p.status))
          timer = window.setTimeout(reload, POLL_MS)
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(err instanceof ApiError ? err.message : 'Erro inesperado.')
      })
    return () => {
      ctrl.abort()
      if (timer) window.clearTimeout(timer)
    }
  }, [projectId, reloadKey, reload])

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true)
    setActionError(null)
    try {
      await fn()
      reload()
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : 'Ação não concluída.')
    } finally {
      setBusy(false)
    }
  }

  if (error) {
    return (
      <section className="mx-auto max-w-4xl">
        <p role="alert" className="text-rose-300">
          {error}
        </p>
        <Link to="/cortes" className="mt-4 inline-block text-sm text-rose-300 hover:text-rose-200">
          ← Voltar ao Motor de Cortes
        </Link>
      </section>
    )
  }
  if (!project) return <p className="text-sm text-slate-400">Carregando…</p>

  const job = project.latest_job
  const media = project.media
  const canUpload = ['awaiting_upload', 'awaiting_confirmation', 'failed', 'cancelled'].includes(project.status)
  const canConfirmLink =
    project.source_type === 'url' && ['awaiting_confirmation', 'failed', 'cancelled'].includes(project.status)
  const linkBlocked = project.source_adapter === 'ytdlp' && caps?.platform_links === false
  const unsupportedLink = project.source_type === 'url' && project.source_adapter === null

  return (
    <section className="mx-auto max-w-4xl space-y-6">
      <Link to="/cortes" className="text-sm text-slate-400 hover:text-white">
        ← Motor de Cortes
      </Link>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-2xl font-semibold tracking-tight break-words">{project.title}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-500">
            <ProjectStatusBadge status={project.status} />
            <span>{project.source_type === 'upload' ? 'Arquivo enviado' : 'Link'}</span>
            {project.origin === 'radar' && <span>· veio do Radar</span>}
            <span>· criado em {formatTime(project.created_at)}</span>
          </div>
          {project.source_url && (
            <a
              href={project.source_url}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-1 block truncate text-xs text-rose-300 hover:text-rose-200"
            >
              {project.source_url}
            </a>
          )}
        </div>
        <button
          type="button"
          disabled={busy || ['ingesting', 'transcribing', 'analyzing', 'rendering'].includes(project.status)}
          onClick={() => {
            if (window.confirm('Excluir este projeto e os arquivos dele? Esta ação não pode ser desfeita.')) {
              void act(async () => {
                await apiDelete(`/projects/${project.id}`)
                navigate('/cortes')
              })
            }
          }}
          className="rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-300 hover:border-rose-500 hover:text-rose-300 disabled:opacity-40"
        >
          Excluir projeto
        </button>
      </div>

      {actionError && (
        <p role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/5 p-3 text-sm text-rose-200">
          {actionError}
        </p>
      )}

      {job && (job.status === 'failed' || job.status === 'cancelled') && (
        <div role="alert" className="rounded-xl border border-rose-500/30 bg-rose-500/5 p-4 text-sm text-rose-200">
          <p className="font-medium">
            {job.job_type === 'process'
              ? job.status === 'cancelled'
                ? 'Transcrição cancelada.'
                : 'A transcrição falhou. O vídeo continua disponível para tentar de novo.'
              : job.status === 'cancelled'
                ? 'Preparação cancelada.'
                : 'Não foi possível preparar o vídeo.'}
          </p>
          {job.error_message && <p className="mt-1">{job.error_message}</p>}
        </div>
      )}

      {project.status === 'ingesting' && job && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5">
          <p className="mb-3 text-sm font-medium text-slate-300">Preparando o vídeo</p>
          <Steps project={project} job={job} />
          {job.status === 'downloading' && job.progress !== null && (
            <div className="mt-3 h-2 overflow-hidden rounded-full bg-slate-800">
              <div className="h-full bg-sky-500 transition-[width]" style={{ width: `${job.progress}%` }} />
            </div>
          )}
          <button
            type="button"
            disabled={busy || job.cancel_requested}
            onClick={() => void act(() => apiPost(`/jobs/${job.id}/cancel`, {}))}
            className="mt-4 rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-300 hover:text-white disabled:opacity-50"
          >
            {job.cancel_requested ? 'Cancelando…' : 'Cancelar'}
          </button>
        </div>
      )}

      {canConfirmLink && !linkBlocked && !unsupportedLink && (
        <div className="space-y-3 rounded-xl border border-slate-800 bg-slate-900/40 p-5">
          <p className="text-sm font-medium text-slate-300">Baixar o vídeo deste link</p>
          <RightsCheckbox checked={rights} onChange={setRights} />
          <button
            type="button"
            disabled={busy || !rights}
            onClick={() => void act(() => apiPost(`/projects/${project.id}/ingest`, { rights_confirmed: true }))}
            className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-semibold hover:bg-rose-500 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Confirmar e baixar
          </button>
        </div>
      )}

      {canUpload && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5">
          <p className="text-sm font-medium text-slate-300">
            {project.source_type === 'url' ? 'Enviar o arquivo deste vídeo' : 'Enviar o vídeo'}
          </p>
          {(linkBlocked || unsupportedLink) && (
            <p className="mt-1 text-sm text-amber-300/90">
              {linkBlocked
                ? 'Baixar do YouTube está desligado (termos de uso da plataforma). Se o vídeo é seu ou você tem autorização, envie o arquivo aqui. Para ligar o download por link, defina SOURCE_YTDLP_ENABLED=true no .env e instale o extra: uv sync --extra links.'
                : 'Este link não pode ser baixado automaticamente. Envie o arquivo do vídeo.'}
            </p>
          )}
          <div className="mt-4">
            <UploadBox
              maxSizeMb={caps?.max_upload_size_mb ?? 2048}
              resolveProject={async () => project.id}
              onUploaded={reload}
              submitLabel="Enviar arquivo"
            />
          </div>
        </div>
      )}

      {['ready', 'transcribing', 'transcribed', 'analyzing', 'clips_ready', 'rendering'].includes(project.status) &&
        media && (
        <div className="space-y-4">
          <video
            ref={videoRef}
            controls
            preload="metadata"
            poster={project.has_thumbnail ? `/api/v1/projects/${project.id}/thumbnail` : undefined}
            src={`/api/v1/projects/${project.id}/source`}
            className="max-h-[60vh] w-full rounded-xl bg-black"
          />
          <dl className="grid grid-cols-2 gap-3 rounded-xl border border-slate-800 bg-slate-900/40 p-4 text-sm sm:grid-cols-4">
            {[
              ['Duração', formatDuration(media.duration_seconds)],
              ['Resolução', media.width && media.height ? `${media.width}×${media.height}` : null],
              ['Quadros/s', media.fps != null ? media.fps.toLocaleString('pt-BR') : null],
              ['Tamanho', formatBytes(media.size_bytes)],
              ['Vídeo', media.video_codec],
              ['Áudio', media.has_audio ? media.audio_codec : 'sem áudio'],
              ['Origem', project.source_type === 'upload' ? project.source_filename : 'link'],
              ['Direitos', project.rights_confirmed ? `confirmados ${formatTime(project.rights_confirmed_at)}` : 'não confirmados'],
            ].map(([label, value]) => (
              <div key={label} className="min-w-0">
                <dt className="text-xs text-slate-500">{label}</dt>
                <dd className="truncate text-slate-200" title={value ?? undefined}>
                  {value ?? '—'}
                </dd>
              </div>
            ))}
          </dl>
          {media.has_audio === false && (
            <p className="text-sm text-amber-300/90">
              Este vídeo não tem áudio: a transcrição e a legenda automática não serão possíveis.
            </p>
          )}
          {(project.status === 'transcribing' || (project.status === 'analyzing' && job?.job_type === 'process')) &&
          job ? (
            <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5">
              <p className="mb-3 text-sm font-medium text-slate-300">Transcrevendo no seu computador</p>
              <ol className="space-y-2 text-sm">
                {[
                  ['extracting_audio', 'Extraindo áudio'],
                  ['transcribing', 'Transcrevendo a fala'],
                  ['analyzing', 'Escolhendo os melhores trechos'],
                ].map(([key, label]) => {
                  const order = ['queued', 'extracting_audio', 'transcribing', 'analyzing', 'completed']
                  const cur = order.indexOf(job.current_stage ?? 'queued')
                  const idx = order.indexOf(key)
                  const active = cur === idx
                  const done = cur > idx
                  return (
                    <li key={key} className="flex items-center gap-3">
                      <span
                        aria-hidden
                        className={`grid h-5 w-5 place-items-center rounded-full text-[10px] ${
                          done ? 'bg-emerald-500 text-slate-950' : active ? 'bg-sky-500 text-slate-950' : 'bg-slate-800'
                        }`}
                      >
                        {done ? '✓' : active ? '…' : ''}
                      </span>
                      <span className={active ? 'text-white' : done ? 'text-slate-300' : 'text-slate-500'}>{label}</span>
                      {active && job.progress !== null && (
                        <span className="text-xs text-slate-400 tabular-nums">{job.progress.toLocaleString('pt-BR')}%</span>
                      )}
                    </li>
                  )
                })}
              </ol>
              {job.current_stage === 'transcribing' && job.progress !== null && (
                <div className="mt-3 h-2 overflow-hidden rounded-full bg-slate-800">
                  <div className="h-full bg-sky-500 transition-[width]" style={{ width: `${job.progress}%` }} />
                </div>
              )}
              <p className="mt-3 text-xs text-slate-500">
                Na primeira vez o modelo de transcrição é baixado (cerca de 500 MB) e depois funciona offline. No
                processador, leva aproximadamente de metade a todo o tempo do vídeo.
              </p>
              <button
                type="button"
                disabled={busy || job.cancel_requested}
                onClick={() => void act(() => apiPost(`/jobs/${job.id}/cancel`, {}))}
                className="mt-3 rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-300 hover:text-white disabled:opacity-50"
              >
                {job.cancel_requested ? 'Cancelando…' : 'Cancelar'}
              </button>
            </div>
          ) : (
            media.has_audio !== false && (
              <div className="flex flex-wrap items-end gap-3 rounded-xl border border-slate-800 bg-slate-900/40 p-4">
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium text-slate-300">
                    {project.transcript ? 'Transcrever de novo' : 'Transcrever o vídeo'}
                  </p>
                  <p className="text-xs text-slate-500">
                    Transcrição local e gratuita (Whisper), com o tempo de cada palavra — base da escolha dos melhores
                    trechos e da legenda automática.
                  </p>
                </div>
                <label className="text-xs text-slate-400">
                  Idioma
                  <select
                    value={language}
                    onChange={(e) => setLanguage(e.target.value)}
                    className="mt-1 block rounded-lg border border-slate-700 bg-slate-900 px-2 py-1.5 text-sm text-slate-100"
                  >
                    <option value="auto">Detectar automaticamente</option>
                    <option value="pt">Português</option>
                    <option value="en">Inglês</option>
                    <option value="es">Espanhol</option>
                  </select>
                </label>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void act(() => apiPost(`/projects/${project.id}/process`, { language }))}
                  className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-semibold hover:bg-rose-500 disabled:opacity-50"
                >
                  {project.transcript ? 'Transcrever de novo' : 'Transcrever'}
                </button>
              </div>
            )
          )}
          {project.status === 'rendering' && job && (
            <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-4">
              <div className="flex items-center justify-between text-sm">
                <span className="text-sky-300">Gerando os vídeos dos cortes…</span>
                {job.progress !== null && (
                  <span className="text-xs text-slate-400 tabular-nums">{job.progress.toLocaleString('pt-BR')}%</span>
                )}
              </div>
              <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-800">
                <div className="h-full bg-sky-500 transition-[width]" style={{ width: `${job.progress ?? 0}%` }} />
              </div>
              <button
                type="button"
                disabled={busy || job.cancel_requested}
                onClick={() => void act(() => apiPost(`/jobs/${job.id}/cancel`, {}))}
                className="mt-3 rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-300 hover:text-white disabled:opacity-50"
              >
                {job.cancel_requested ? 'Cancelando…' : 'Cancelar'}
              </button>
            </div>
          )}
          {project.status === 'analyzing' && job?.job_type === 'select' && (
            <p className="rounded-xl border border-slate-800 bg-slate-900/40 p-4 text-sm text-sky-300">
              Escolhendo os melhores trechos…
            </p>
          )}
          {project.transcript && project.status !== 'transcribing' && (
            <ClipsPanel
              projectId={project.id}
              version={`${project.clip_count}-${job?.id ?? ''}-${job?.status ?? ''}`}
              busy={busy || project.status === 'analyzing' || project.status === 'rendering'}
              videoRef={videoRef}
              onStarted={reload}
            />
          )}
          {project.transcript && (
            <TranscriptPanel projectId={project.id} transcriptId={project.transcript.id} videoRef={videoRef} />
          )}
          <p className="text-xs text-slate-500">
            Próxima fase: ajustar início/fim e editar a legenda de cada corte (Fase 5).
          </p>
        </div>
      )}
    </section>
  )
}
