import { useEffect, useState } from 'react'
import { dayLabel, hour, until, type Entry } from './flow'
import { PlatformIcon } from './ui'

const H = 3_600_000
const at = (e: Entry) => new Date(e.posts[0].scheduled_at).getTime()

/** As próximas saídas numa régua de tempo: de agora até o último vídeo marcado (no máximo 3 dias). */
export function Timeline({ entries, narrow, activeId, onPick }: {
  entries: Entry[]
  narrow: boolean
  activeId: string | null
  onPick: (e: Entry) => void
}) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 30_000)
    return () => window.clearInterval(timer)
  }, [])

  const next = entries.filter((e) => at(e) > now - 10 * 60_000)
  if (!next.length)
    return <p className="text-sm text-slate-400">Nenhum vídeo marcado. Escolha um em Prontos para montar a programação.</p>

  const span = Math.min(72 * H, Math.max(6 * H, (at(next[next.length - 1]) - now) * 1.06))
  const pos = (t: number) => Math.min(100, Math.max(0, ((t - now) / span) * 100))
  // horários muito próximos viram um marcador só, para os rótulos não se atropelarem
  const near = narrow ? 26 : 6
  const marks: { x: number; items: Entry[] }[] = []
  for (const e of next) {
    const x = pos(at(e))
    const last = marks[marks.length - 1]
    if (last && x - last.x < near) last.items.push(e)
    else marks.push({ x, items: [e] })
  }
  const days: { x: number; label: string }[] = []
  const d = new Date(now)
  for (let i = 1; i <= 3; i++) {
    const midnight = new Date(d.getFullYear(), d.getMonth(), d.getDate() + i)
    if (midnight.getTime() < now + span) days.push({ x: pos(midnight.getTime()), label: dayLabel(`${midnight.getFullYear()}-${String(midnight.getMonth() + 1).padStart(2, '0')}-${String(midnight.getDate()).padStart(2, '0')}T00:00`) })
  }
  const first = next[0]

  return (
    <div>
      <p className="text-sm text-slate-300">
        <span className="font-display text-xl font-semibold text-cyan-200 tabular-nums">{until(first.posts[0].scheduled_at, now)}</span>
        <span className="ml-2">
          sai <b className="font-medium text-slate-100">{first.video.title}</b>, {dayLabel(first.posts[0].local_time).toLowerCase()} às{' '}
          {hour(first.posts[0].local_time)}
        </span>
      </p>
      <div className="relative mr-10 ml-10 mt-4 h-20 sm:mx-6">
        <div className="absolute inset-x-0 top-8 h-px bg-slate-700" />
        <div className="absolute top-8 left-0 h-px bg-cyan-300" style={{ width: `${marks[0].x}%` }} />
        <div className="absolute top-8 left-0 -translate-x-1/2 -translate-y-1/2">
          <span className="block h-2.5 w-2.5 rounded-full bg-cyan-300" />
          {marks[0].x >= near && (
            <span className="absolute top-5 left-1/2 -translate-x-1/2 text-[11px] text-slate-400">agora</span>
          )}
        </div>
        {days.map((day) => (
          <div key={day.label} className="absolute top-0 h-8 border-l border-slate-600 pl-1.5" style={{ left: `${day.x}%` }}>
            <span className="text-[11px] whitespace-nowrap text-slate-400">{day.label}</span>
          </div>
        ))}
        {marks.map(({ x, items }) => {
          const from = hour(items[0].posts[0].local_time)
          const to = hour(items[items.length - 1].posts[0].local_time)
          const names = [...new Set(items.map((e) => e.video.title))].join(', ')
          const platforms = [...new Set(items.flatMap((e) => e.posts.map((p) => p.platform)))]
          const active = items.some((e) => e.id === activeId)
          return (
            <button
              key={items[0].id}
              type="button"
              title={names}
              aria-label={`${dayLabel(items[0].posts[0].local_time)}, ${from}: ${names}`}
              onClick={() => onPick(items[0])}
              style={{ left: `${x}%` }}
              className="group absolute top-8 -translate-x-1/2 -translate-y-1/2 rounded-full focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-cyan-300"
            >
              <span
                className={`flex h-8 items-center gap-0.5 rounded-full border px-2 transition-colors ${
                  active ? 'border-cyan-300 bg-cyan-950' : 'border-slate-600 bg-slate-900 group-hover:border-cyan-300'
                }`}
              >
                {platforms.map((p) => (
                  <PlatformIcon key={p} platform={p} className="h-4 w-4" />
                ))}
              </span>
              <span className="font-display absolute top-9 left-1/2 -translate-x-1/2 text-xs font-medium whitespace-nowrap text-slate-200 tabular-nums">
                {from === to ? from : `${from} a ${to}`}
              </span>
            </button>
          )
        })}
      </div>
    </div>
  )
}
