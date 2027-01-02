import { useEffect, useMemo, useRef, useState } from 'react'
import { apiGet } from '../../services/api'
import type { PublishingSettings, ScheduledPost, YouTubeSettings } from '../../types/publishing'
import { hour, profileName, profileOf, stageOf, thumbUrl, videoId } from './flow'
import { Icon, PlatformIcon } from './ui'

export interface BoardProfile {
  key: string
  platform: string
  name: string
}

const CARD = 2.05 // largura de um cartão, em horas da régua
const ORDER = ['tiktok', 'kwai', 'youtube']
const WEEKDAY = new Intl.DateTimeFormat('pt-BR', { weekday: 'short' })
const LONG = new Intl.DateTimeFormat('pt-BR', { weekday: 'long', day: 'numeric', month: 'long' })
const two = (n: number) => String(n).padStart(2, '0')
const isoOf = (d: Date) => `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`
const shift = (days: number) => {
  const d = new Date()
  return new Date(d.getFullYear(), d.getMonth(), d.getDate() + days)
}
const hours = (text: string) => Number(text.slice(0, 2)) + Number(text.slice(3, 5)) / 60

type Look = 'out' | 'set' | 'you' | 'bad'
const lookOf = (p: ScheduledPost): Look =>
  p.status === 'failed' ? 'bad' : stageOf(p) === 'postados' ? 'out' : stageOf(p) === 'fazer' ? 'you' : 'set'
const LOOKS: Record<Look, { label: string; card: string; time: string; dot: string }> = {
  out: { label: 'No ar', card: 'border-emerald-400/35 bg-[#0a1c1f] hover:border-emerald-300', time: 'text-emerald-300', dot: 'bg-emerald-400' },
  set: { label: 'Programado', card: 'border-cyan-400/45 bg-[#0a1d2e] hover:border-cyan-200', time: 'text-cyan-200', dot: 'bg-cyan-300' },
  you: { label: 'Com você', card: 'border-amber-400/50 bg-[#221b10] hover:border-amber-200', time: 'text-amber-200', dot: 'bg-amber-400' },
  bad: { label: 'Com erro', card: 'border-rose-400/60 bg-[#260f1a] hover:border-rose-200', time: 'text-rose-200', dot: 'bg-rose-400' },
}

/** Cartões que se encostariam descem para outra linha da mesma faixa. */
function lanes(posts: ScheduledPost[]): { post: ScheduledPost; lane: number }[] {
  const ends: number[] = []
  return posts.map((post) => {
    const start = hours(hour(post.local_time))
    let lane = ends.findIndex((end) => end <= start)
    if (lane < 0) lane = ends.length
    ends[lane] = start + CARD
    return { post, lane }
  })
}

/** Grade de programação: uma faixa por perfil e cada vídeo no seu horário. */
export function ProgramBoard({ posts, profiles, activeId, onPick }: {
  posts: ScheduledPost[]
  profiles: BoardProfile[]
  activeId: string | null
  onPick: (p: ScheduledPost) => void
}) {
  const [now, setNow] = useState(() => new Date())
  const [first, setFirst] = useState(-2)
  const [day, setDay] = useState(() => isoOf(new Date()))
  const [rules, setRules] = useState<PublishingSettings | null>(null)
  const [youtube, setYoutube] = useState<YouTubeSettings | null>(null)
  const scroller = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 30_000)
    apiGet<PublishingSettings>('/publishing/settings').then(setRules).catch(() => undefined)
    apiGet<YouTubeSettings>('/publishing/youtube/settings').then(setYoutube).catch(() => undefined)
    return () => window.clearInterval(timer)
  }, [])

  const byDay = useMemo(() => {
    const out = new Map<string, ScheduledPost[]>()
    for (const p of [...posts].sort((a, b) => a.local_time.localeCompare(b.local_time))) {
      const key = p.local_time.slice(0, 10)
      out.set(key, [...(out.get(key) ?? []), p])
    }
    return out
  }, [posts])

  const shown = byDay.get(day) ?? []
  const rows = useMemo(() => {
    const all = new Map(profiles.map((p) => [p.key, p]))
    for (const p of posts) if (!all.has(profileOf(p))) all.set(profileOf(p), { key: profileOf(p), platform: p.platform, name: profileName(p) })
    return [...all.values()].sort((a, b) => ORDER.indexOf(a.platform) - ORDER.indexOf(b.platform) || a.name.localeCompare(b.name))
  }, [profiles, posts])

  const today = isoOf(now)
  const clock = now.getHours() + now.getMinutes() / 60
  const from = Math.min(9, ...shown.map((p) => Math.floor(hours(hour(p.local_time)))))
  const to = 24
  const x = (h: number) => `${((h - from) / (to - from)) * 100}%`
  const ticks = Array.from({ length: to - from }, (_, i) => from + i)
  const selected = new Date(`${day}T12:00`)

  /** Horários da sua configuração que ainda estão vagos nesta faixa. */
  const freeSlots = (row: BoardProfile, mine: ScheduledPost[]): string[] => {
    const config = row.platform === 'youtube' ? youtube : rules
    if (!config || day < today) return []
    const live = mine.filter((p) => p.status !== 'failed')
    const gap = (rules?.min_gap_minutes ?? 120) / 60
    return (config.windows[String((selected.getDay() + 6) % 7)] ?? [])
      .filter((s) => (day > today || hours(s) > clock) && live.every((p) => Math.abs(hours(hour(p.local_time)) - hours(s)) >= Math.max(gap, CARD)))
      .slice(0, Math.max(0, config.max_per_day - live.length))
  }

  // em tela estreita a grade rola: começa perto de agora
  const focus = day === today ? clock : 11
  useEffect(() => {
    const el = scroller.current
    if (el) el.scrollLeft = ((focus - from) / (to - from)) * el.scrollWidth - el.clientWidth / 2
    // eslint-disable-next-line react-hooks/exhaustive-deps -- só ao trocar de dia
  }, [day])

  return (
    <div>
      <div className="flex items-center gap-1 border-y border-slate-800 bg-slate-950/50 px-2 py-2 sm:px-4">
        <button type="button" aria-label="Dias anteriores" onClick={() => setFirst(first - 7)} className="grid h-10 w-8 shrink-0 place-items-center rounded-lg text-slate-400 hover:bg-slate-800 hover:text-slate-100 focus-visible:outline-2 focus-visible:outline-cyan-300">
          <Icon name="chevron" className="h-4 w-4 rotate-180" />
        </button>
        <div className="grid min-w-0 flex-1 grid-cols-7 gap-1">
          {Array.from({ length: 7 }, (_, i) => shift(first + i)).map((d) => {
            const iso = isoOf(d)
            const on = iso === day
            const list = byDay.get(iso) ?? []
            const label = LONG.format(d)
            return (
              <button
                key={iso}
                type="button"
                aria-pressed={on}
                aria-label={`${label}, ${list.length} ${list.length === 1 ? 'post' : 'posts'}`}
                onClick={() => setDay(iso)}
                className={`flex min-w-0 flex-col items-center rounded-lg py-1.5 transition-colors focus-visible:outline-2 focus-visible:outline-cyan-300 ${
                  on ? 'bg-cyan-300/15 text-cyan-50' : 'text-slate-300 hover:bg-slate-800/70'
                }`}
              >
                <span className={`max-w-full truncate text-xs ${iso === today ? 'font-semibold text-cyan-200' : 'text-slate-400'}`}>
                  {iso === today ? 'hoje' : WEEKDAY.format(d).replace('.', '')}
                </span>
                <span className="font-display text-lg leading-tight font-semibold tabular-nums">{two(d.getDate())}</span>
                <span className="mt-1 flex h-1.5 items-center gap-0.5" aria-hidden="true">
                  {list.slice(0, 8).map((p) => (
                    <span key={p.id} className={`h-1 w-1 rounded-full sm:w-2 ${LOOKS[lookOf(p)].dot}`} />
                  ))}
                </span>
              </button>
            )
          })}
        </div>
        <button type="button" aria-label="Próximos dias" onClick={() => setFirst(first + 7)} className="grid h-10 w-8 shrink-0 place-items-center rounded-lg text-slate-400 hover:bg-slate-800 hover:text-slate-100 focus-visible:outline-2 focus-visible:outline-cyan-300">
          <Icon name="chevron" />
        </button>
      </div>

      <div ref={scroller} className="overflow-x-auto [scrollbar-color:#334155_transparent]">
        <div className="min-w-[940px] pr-4 pb-3">
          <div className="flex">
            <div className="sticky left-0 z-20 w-4 shrink-0 bg-[#070c1a] sm:w-44" />
            <div className="relative h-9 flex-1">
              {ticks.filter((h) => (h - from) % 2 === 0).map((h) => (
                <span key={h} className="font-display absolute bottom-1.5 -translate-x-1/2 text-xs text-slate-400 tabular-nums first:translate-x-0" style={{ left: x(h) }}>
                  {two(h)}h
                </span>
              ))}
              {day === today && clock >= from && (
                <span className="font-display absolute bottom-1 z-10 -translate-x-1/2 rounded-md bg-cyan-300 px-1.5 py-0.5 text-xs font-semibold text-slate-950 tabular-nums" style={{ left: x(clock) }}>
                  {two(now.getHours())}:{two(now.getMinutes())}
                </span>
              )}
            </div>
          </div>

          {rows.map((row) => {
            const mine = shown.filter((p) => profileOf(p) === row.key)
            const placed = lanes(mine)
            const depth = Math.max(1, ...placed.map((p) => p.lane + 1))
            return (
              <div key={row.key} className="border-t border-slate-800/80 sm:flex">
                <div className="sticky left-0 z-20 flex w-fit shrink-0 items-center gap-2 bg-[#070c1a] px-4 pt-2.5 sm:w-44 sm:gap-2.5 sm:py-0 sm:pr-0 sm:pl-5" title={row.name}>
                  <PlatformIcon platform={row.platform} className="h-5 w-5" />
                  <span className="flex min-w-0 items-baseline gap-2 sm:block">
                    <span className="block truncate text-sm font-medium text-slate-100">{row.name}</span>
                    <span className="block text-xs text-slate-400">
                      {mine.length === 0 ? 'nada neste dia' : mine.length === 1 ? '1 vídeo' : `${mine.length} vídeos`}
                    </span>
                  </span>
                </div>
                <div key={day} className="board-in relative flex-1 max-sm:ml-4" style={{ height: depth * 66 + 10 }}>
                  {ticks.map((h) => (
                    <span key={h} className={`absolute inset-y-0 w-px ${(h - from) % 2 ? 'bg-slate-800/40' : 'bg-slate-800/80'}`} style={{ left: x(h) }} />
                  ))}
                  {day === today && clock > from && <span className="absolute inset-y-0 left-0 bg-slate-950/50" style={{ width: x(clock) }} />}
                  {freeSlots(row, mine).map((s) => (
                    <span
                      key={s}
                      title="Horário livre neste perfil"
                      className="absolute top-2 flex h-14 items-center justify-center rounded-lg border border-dashed border-slate-700 text-xs text-slate-400 tabular-nums"
                      style={{ left: x(hours(s)), width: `${(CARD / (to - from)) * 100}%` }}
                    >
                      {s} livre
                    </span>
                  ))}
                  {placed.map(({ post, lane }) => {
                    const look = LOOKS[lookOf(post)]
                    const start = Math.min(hours(hour(post.local_time)), to - CARD)
                    return (
                      <button
                        key={post.id}
                        type="button"
                        onClick={() => onPick(post)}
                        title={`${post.clip_title}\n${hour(post.local_time)} · ${post.status_label}`}
                        className={`absolute z-[1] flex h-14 items-center gap-2 overflow-hidden rounded-lg border pr-1.5 text-left transition-[border-color,translate] duration-150 hover:z-[5] hover:-translate-y-0.5 focus-visible:z-[5] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 motion-reduce:transition-none ${look.card} ${
                          activeId === post.id ? 'outline-2 outline-offset-1 outline-cyan-200' : ''
                        }`}
                        style={{ left: x(start), width: `${(CARD / (to - from)) * 100}%`, top: lane * 66 + 8 }}
                      >
                        <img
                          src={thumbUrl({ kind: post.kind, id: videoId(post) })}
                          alt=""
                          loading="lazy"
                          className="h-full w-8 shrink-0 bg-slate-800 object-cover"
                        />
                        <span className="min-w-0 flex-1">
                          <span className={`font-display block text-sm leading-tight font-semibold tabular-nums ${look.time}`}>{hour(post.local_time)}</span>
                          <span className="line-clamp-2 text-[11px] leading-tight text-slate-200">{post.clip_title}</span>
                          <span className="sr-only">
                            , {look.label}, {row.name}
                          </span>
                        </span>
                      </button>
                    )
                  })}
                  {day === today && clock >= from && <span className="pointer-events-none absolute inset-y-0 z-[3] w-px bg-cyan-300" style={{ left: x(clock) }} />}
                </div>
              </div>
            )
          })}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-slate-800 px-5 py-3 text-xs text-slate-300">
        <span className="mr-auto text-slate-400 first-letter:uppercase">{LONG.format(selected)}</span>
        {(Object.keys(LOOKS) as Look[])
          .filter((k) => k !== 'bad' || shown.some((p) => lookOf(p) === 'bad'))
          .map((k) => (
            <span key={k} className="inline-flex items-center gap-1.5">
              <span className={`h-2 w-2 rounded-full ${LOOKS[k].dot}`} />
              {LOOKS[k].label}
            </span>
          ))}
      </div>
    </div>
  )
}
