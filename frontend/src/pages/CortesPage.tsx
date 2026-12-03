import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ProjectStatusBadge } from '../components/cortes/ProjectStatusBadge'
import { RightsCheckbox, UploadBox } from '../components/cortes/UploadBox'
import { formatBytes, formatDuration, formatRelative } from '../lib/format'
import { clearHandoff, loadHandoff } from '../lib/handoff'
import { ApiError, apiGet, apiPost } from '../services/api'
import type { ProjectList, ProjectView, SourceCapabilities, SourceValidation } from '../types/projects'

export function CortesPage() {
  const navigate = useNavigate()
  const [handoff, setHandoff] = useState(loadHandoff)
  const [caps, setCaps] = useState<SourceCapabilities | null>(null)
  const [projects, setProjects] = useState<ProjectList | null>(null)
  const [tab, setTab] = useState<'upload' | 'link'>('upload')
  const [url, setUrl] = useState('')
  const [check, setCheck] = useState<SourceValidation | null>(null)
  const [linkRights, setLinkRights] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    apiGet<SourceCapabilities>('/sources/capabilities').then(setCaps).catch(() => setCaps(null))
    apiGet<ProjectList>('/projects?page_size=50').then(setProjects).catch(() => setProjects(null))
  }, [])

  const fromRadar = async () => {
    if (!handoff) return
    setBusy(true)
    setError(null)
    try {
      const p = await apiPost<ProjectView>(`/trends/videos/${handoff.trendVideoId}/create-project`, {})
      clearHandoff()
      navigate(`/cortes/${p.id}`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível criar o projeto.')
    } finally {
      setBusy(false)
    }
  }

  const validate = async () => {
    setBusy(true)
    setCheck(null)
    setError(null)
    try {
      setCheck(await apiPost<SourceValidation>('/sources/validate', { url }))
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível verificar o link.')
    } finally {
      setBusy(false)
    }
  }

  const createFromLink = async () => {
    setBusy(true)
    setError(null)
    try {
      const p = await apiPost<ProjectView>('/projects', {
        source_type: 'url',
        source_url: url,
        rights_confirmed: linkRights,
        title: check?.title ?? null,
      })
      navigate(`/cortes/${p.id}`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Não foi possível criar o projeto.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="mx-auto max-w-5xl space-y-8">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Motor de Cortes</h1>
        <p className="mt-1 text-sm text-slate-400">
          Envie um vídeo (ou um link autorizado). Nesta etapa o vídeo é validado e preparado; transcrição, escolha dos
          melhores trechos e cortes com legenda chegam nas próximas fases.
        </p>
      </div>

      {handoff && (
        <div className="rounded-xl border border-rose-500/30 bg-rose-500/5 p-5">
          <p className="text-sm font-medium text-rose-300">Vídeo selecionado no Radar</p>
          <div className="mt-3 flex gap-4">
            {handoff.thumbnailUrl && (
              <img src={handoff.thumbnailUrl} alt="" referrerPolicy="no-referrer" className="h-20 w-36 shrink-0 rounded-lg object-cover" />
            )}
            <div className="min-w-0">
              <p className="line-clamp-2 font-medium">{handoff.title}</p>
              {handoff.creatorName && <p className="text-sm text-slate-400">{handoff.creatorName}</p>}
              <p className="truncate text-xs text-slate-500">{handoff.sourceUrl}</p>
            </div>
          </div>
          {error && <p role="alert" className="mt-3 text-sm text-rose-300">{error}</p>}
          <div className="mt-4 flex flex-wrap gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => void fromRadar()}
              className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-semibold hover:bg-rose-500 disabled:opacity-50"
            >
              Criar projeto com este vídeo
            </button>
            <button
              type="button"
              onClick={() => {
                clearHandoff()
                setHandoff(null)
              }}
              className="rounded-lg px-3 py-2 text-sm text-slate-400 hover:text-white"
            >
              Descartar
            </button>
          </div>
          <p className="mt-2 text-xs text-slate-500">Nada é baixado até você confirmar os direitos na próxima tela.</p>
        </div>
      )}

      <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-5">
        <div role="tablist" className="mb-5 flex gap-1 border-b border-slate-800">
          {(
            [
              ['upload', 'Enviar arquivo'],
              ['link', 'Colar link'],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              role="tab"
              aria-selected={tab === key}
              onClick={() => setTab(key)}
              className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium ${
                tab === key ? 'border-rose-500 text-white' : 'border-transparent text-slate-400 hover:text-slate-200'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        {tab === 'upload' && (
          <UploadBox
            maxSizeMb={caps?.max_upload_size_mb ?? 2048}
            resolveProject={async (file) => {
              const title = file.name.replace(/\.[^.]+$/, '')
              const p = await apiPost<ProjectView>('/projects', { source_type: 'upload', title, rights_confirmed: true })
              return p.id
            }}
            onUploaded={(id) => navigate(`/cortes/${id}`)}
          />
        )}

        {tab === 'link' && (
          <div className="space-y-4">
            <div className="flex flex-col gap-2 sm:flex-row">
              <label className="sr-only" htmlFor="source-url">
                Link do vídeo
              </label>
              <input
                id="source-url"
                type="url"
                value={url}
                onChange={(e) => {
                  setUrl(e.target.value)
                  setCheck(null)
                }}
                placeholder="https://exemplo.com/video.mp4"
                className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm placeholder:text-slate-500 focus-visible:outline-2 focus-visible:outline-rose-400"
              />
              <button
                type="button"
                disabled={busy || url.trim().length < 8}
                onClick={() => void validate()}
                className="rounded-lg bg-slate-800 px-4 py-2 text-sm font-medium hover:bg-slate-700 disabled:opacity-50"
              >
                Verificar link
              </button>
            </div>
            <p className="text-xs text-slate-500">
              Aceita link direto para arquivo de vídeo (MP4, MOV, MKV, WebM).{' '}
              {caps?.platform_links
                ? `Links de ${caps.platform_links_domains.join(', ')} estão habilitados.`
                : 'Links do YouTube estão desligados (termos de uso da plataforma); envie o arquivo do vídeo.'}
            </p>
            {check && (
              <div
                className={`rounded-lg border p-3 text-sm ${
                  check.supported
                    ? 'border-emerald-500/30 bg-emerald-500/5 text-emerald-200'
                    : 'border-amber-500/30 bg-amber-500/5 text-amber-200'
                }`}
              >
                {check.supported ? (
                  <>
                    Link compatível ({check.adapter === 'direct' ? 'arquivo direto' : 'plataforma'}).
                    {check.title && <> Título: {check.title}.</>}
                    {check.size_bytes != null && <> Tamanho: {formatBytes(check.size_bytes)}.</>}
                    {check.duration_seconds != null && <> Duração: {formatDuration(check.duration_seconds)}.</>}
                  </>
                ) : (
                  check.message
                )}
              </div>
            )}
            {check?.supported && (
              <>
                <RightsCheckbox checked={linkRights} onChange={setLinkRights} />
                <button
                  type="button"
                  disabled={busy || !linkRights}
                  onClick={() => void createFromLink()}
                  className="rounded-lg bg-rose-600 px-4 py-2 text-sm font-semibold hover:bg-rose-500 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  Baixar e preparar vídeo
                </button>
              </>
            )}
            {error && !handoff && (
              <p role="alert" className="text-sm text-rose-300">
                {error}
              </p>
            )}
          </div>
        )}
      </div>

      <div>
        <h2 className="text-lg font-semibold">Meus projetos</h2>
        {!projects && <p className="mt-2 text-sm text-slate-400">Carregando…</p>}
        {projects && projects.total === 0 && <p className="mt-2 text-sm text-slate-400">Nenhum projeto ainda.</p>}
        <ul className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {projects?.items.map((p) => (
            <li key={p.id}>
              <Link
                to={`/cortes/${p.id}`}
                className="block overflow-hidden rounded-xl border border-slate-800 bg-slate-900/50 hover:border-slate-600 focus-visible:outline-2 focus-visible:outline-rose-400"
              >
                <div className="aspect-video bg-slate-800">
                  {p.has_thumbnail ? (
                    <img src={`/api/v1/projects/${p.id}/thumbnail`} alt="" loading="lazy" className="h-full w-full object-cover" />
                  ) : (
                    <div className="grid h-full place-items-center text-xs text-slate-500">Sem prévia</div>
                  )}
                </div>
                <div className="p-3">
                  <p className="line-clamp-2 text-sm font-medium">{p.title}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <ProjectStatusBadge status={p.status} />
                    {p.media?.duration_seconds != null && (
                      <span className="text-xs text-slate-400 tabular-nums">{formatDuration(p.media.duration_seconds)}</span>
                    )}
                    <span className="text-xs text-slate-500">{formatRelative(p.created_at)}</span>
                  </div>
                </div>
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </section>
  )
}
