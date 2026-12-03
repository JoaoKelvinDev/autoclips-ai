import type { ProjectStatus } from '../../types/projects'

const STYLE: Record<ProjectStatus, { label: string; cls: string }> = {
  awaiting_confirmation: { label: 'Aguardando confirmação', cls: 'border-amber-500/40 bg-amber-500/10 text-amber-300' },
  awaiting_upload: { label: 'Aguardando arquivo', cls: 'border-amber-500/40 bg-amber-500/10 text-amber-300' },
  ingesting: { label: 'Preparando vídeo', cls: 'border-sky-500/40 bg-sky-500/10 text-sky-300' },
  ready: { label: 'Vídeo pronto', cls: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300' },
  transcribing: { label: 'Transcrevendo', cls: 'border-sky-500/40 bg-sky-500/10 text-sky-300' },
  transcribed: { label: 'Transcrito', cls: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300' },
  analyzing: { label: 'Escolhendo trechos', cls: 'border-sky-500/40 bg-sky-500/10 text-sky-300' },
  clips_ready: { label: 'Cortes sugeridos', cls: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300' },
  rendering: { label: 'Gerando vídeos', cls: 'border-sky-500/40 bg-sky-500/10 text-sky-300' },
  failed: { label: 'Falhou', cls: 'border-rose-500/40 bg-rose-500/10 text-rose-300' },
  cancelled: { label: 'Cancelado', cls: 'border-slate-600 bg-slate-800/60 text-slate-300' },
}

export function ProjectStatusBadge({ status }: { status: ProjectStatus }) {
  const s = STYLE[status] ?? STYLE.failed
  return <span className={`rounded-full border px-2 py-0.5 text-xs font-medium ${s.cls}`}>{s.label}</span>
}
