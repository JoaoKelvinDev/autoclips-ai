import type { ReactNode } from 'react'
import type { ScheduledPost } from '../../types/publishing'
import { profileName } from './flow'

/** Peças visuais da Agenda: um só botão, um só traço de ícone e uma cor por situação. */

export const btn =
  'rounded-lg px-3 py-2 text-xs font-medium transition-colors disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300'

const PATHS = {
  tiktok: 'M14 4v10.5a3.5 3.5 0 1 1-3.5-3.5M14 4c.3 2.6 2 4.3 4.5 4.5',
  kwai: 'M4 10.5h11v8H4zM15 13.5l5-2.5v7l-5-2.5M7 7.5a2 2 0 1 0 0-4 2 2 0 0 0 0 4M12.5 7.5a2 2 0 1 0 0-4 2 2 0 0 0 0 4',
  youtube: 'M5 6.5h14a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2M10.5 9.5v5l4-2.5z',
  board: 'M4 5h16v14H4zM9 5v14M12 9.5h5M14 14.5h3',
  sliders: 'M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4',
  chevron: 'm9 5 7 7-7 7',
  close: 'm6 6 12 12M18 6 6 18',
  plus: 'M12 5v14M5 12h14',
  external: 'M14 5h5v5M19 5l-8 8M17 14v5H5V7h5',
  warning: 'M12 4 3 19.5h18zM12 10v4M12 17h.01',
} as const

export function Icon({ name, className = 'h-4 w-4' }: { name: keyof typeof PATHS; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className={`shrink-0 ${className}`}>
      <path d={PATHS[name]} />
    </svg>
  )
}

const PLATFORM_TINT: Record<string, string> = { tiktok: 'text-slate-100', kwai: 'text-orange-300', youtube: 'text-red-400' }

export function PlatformIcon({ platform, className }: { platform: string; className?: string }) {
  const name = platform === 'kwai' || platform === 'youtube' ? platform : 'tiktok'
  return (
    <span className={PLATFORM_TINT[name]}>
      <Icon name={name} className={className} />
    </span>
  )
}

/** Âmbar: depende de você. Ciano: marcado. Verde: saiu. Rosa: deu erro. */
export function tone(post: ScheduledPost): string {
  if (post.status === 'failed') return 'text-rose-300'
  if (post.status === 'published') return 'text-emerald-300'
  if (post.status === 'cancelled') return 'text-slate-400'
  if (['pending', 'due', 'phone'].includes(post.status) || (post.status === 'sent' && post.mode !== 'direct')) return 'text-amber-300'
  return 'text-cyan-300'
}

export function Destination({ post }: { post: ScheduledPost }) {
  return (
    <span className="inline-flex max-w-full items-center gap-1.5 rounded-md bg-slate-800/70 px-2 py-1 text-xs text-slate-200">
      <PlatformIcon platform={post.platform} className="h-3.5 w-3.5" />
      <span className="truncate">{profileName(post)}</span>
      <span className="sr-only">({post.platform_label})</span>
    </span>
  )
}

export function Empty({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="rounded-xl border border-dashed border-slate-700 px-6 py-10 text-center">
      <p className="font-medium text-slate-100">{title}</p>
      <p className="mx-auto mt-1 max-w-md text-sm text-slate-400">{children}</p>
    </div>
  )
}
