import { useEffect, useState } from 'react'
import type { ScheduledPost } from '../../types/publishing'
import { dayLabel, hour, profileName, stageOf, thumbUrl, type Entry } from './flow'
import { btn, PlatformIcon } from './ui'

const two = (n: number) => String(n).padStart(2, '0')

/** Relógio à parte: só ele redesenha a cada segundo. */
function Countdown({ to }: { to: number }) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [])
  const left = Math.max(0, Math.floor((to - now) / 1000))
  if (left === 0) return <p className="font-display text-3xl font-semibold text-cyan-200">Saindo agora</p>
  const days = Math.floor(left / 86_400)
  const parts: [string, string][] = [
    ...(days ? [[String(days), days === 1 ? 'dia' : 'dias'] as [string, string]] : []),
    [two(Math.floor((left % 86_400) / 3600)), 'horas'],
    [two(Math.floor((left % 3600) / 60)), 'min'],
    ...(days ? [] : [[two(left % 60), 'seg'] as [string, string]]),
  ]
  return (
    <div role="timer" aria-label="Tempo até a próxima saída" className="flex items-start gap-2 sm:gap-3">
      {parts.map(([value, unit], i) => (
        <div key={unit} className="flex items-start gap-2 sm:gap-3">
          {i > 0 && <span className="font-display pt-0.5 text-4xl leading-none font-medium text-cyan-300/40 sm:text-5xl">:</span>}
          <span className="text-center">
            <span className="font-display block min-w-[2ch] text-4xl leading-none font-semibold text-cyan-100 tabular-nums sm:text-5xl">{value}</span>
            <span className="mt-1.5 block text-xs text-slate-300">{unit}</span>
          </span>
        </div>
      ))}
    </div>
  )
}

/** O que sai a seguir, com a imagem do próprio vídeo iluminando o painel. */
export function NextUp({ entries, posts, todo, onPick, onReady, onTodo }: {
  entries: Entry[]
  posts: ScheduledPost[]
  todo: number
  onPick: (p: ScheduledPost) => void
  onReady: () => void
  onTodo: () => void
}) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 30_000)
    return () => window.clearInterval(timer)
  }, [])
  const at = (e: Entry) => new Date(e.posts[0].scheduled_at).getTime()
  const queue = entries.filter((e) => at(e) > now - 5 * 60_000)
  const first = queue[0]
  const date = new Date(now)
  const today = `${date.getFullYear()}-${two(date.getMonth() + 1)}-${two(date.getDate())}`
  const count = (stage: string) => posts.filter((p) => p.local_time.startsWith(today) && stageOf(p) === stage).length

  const summary = (
    <p className="text-sm text-slate-300">
      Hoje: <b className="font-semibold text-emerald-300 tabular-nums">{count('postados')}</b> no ar,{' '}
      <b className="font-semibold text-cyan-200 tabular-nums">{count('programados')}</b> por sair.
      {todo > 0 && (
        <>
          {' '}
          <button type="button" onClick={onTodo} className="font-semibold text-amber-300 underline underline-offset-4 hover:text-amber-200 focus-visible:outline-2 focus-visible:outline-cyan-300">
            {todo === 1 ? '1 vídeo espera' : `${todo} vídeos esperam`} por você
          </button>
        </>
      )}
    </p>
  )

  if (!first)
    return (
      <div className="flex flex-wrap items-center justify-between gap-4 p-6">
        <div>
          <p className="text-lg font-semibold text-slate-50">Nenhum vídeo programado</p>
          <div className="mt-1">{summary}</div>
        </div>
        <button type="button" onClick={onReady} className={`${btn} bg-cyan-300 text-slate-950 hover:bg-cyan-200`}>
          Escolher um vídeo pronto
        </button>
      </div>
    )

  const together = queue.filter((e) => e.when === first.when).slice(0, 3)
  return (
    <div className="relative isolate overflow-hidden rounded-t-2xl">
      <img
        src={thumbUrl(first.video)}
        alt=""
        className="absolute inset-0 -z-10 h-full w-full scale-125 object-cover opacity-45 blur-3xl saturate-150 [mask-image:linear-gradient(100deg,#000_10%,transparent_75%)]"
      />
      <div className="flex flex-wrap items-center gap-x-8 gap-y-6 p-5 sm:p-6">
        <div className="flex gap-2.5">
          {together.map((e) => (
            <button
              key={e.id}
              type="button"
              onClick={() => onPick(e.posts[0])}
              aria-label={`Abrir ${e.video.title}`}
              className="overflow-hidden rounded-xl shadow-[0_18px_36px_-14px_rgb(0_0_0/0.9)] transition-transform duration-200 hover:-translate-y-1 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-cyan-300 motion-reduce:transition-none"
            >
              <img src={thumbUrl(e.video)} alt="" className="h-36 w-[81px] object-cover sm:h-40 sm:w-[90px]" />
            </button>
          ))}
        </div>
        <div className="min-w-0 flex-1 basis-72 space-y-4">
          <ul className="space-y-3">
            {together.map((e) => (
              <li key={e.id}>
                <p className="text-lg leading-snug font-semibold text-balance text-slate-50">{e.video.title}</p>
                <p className="mt-1 flex flex-wrap gap-x-4 gap-y-1 text-sm text-slate-200">
                  {e.posts.map((p) => (
                    <span key={p.id} className="inline-flex items-center gap-1.5">
                      <PlatformIcon platform={p.platform} />
                      {profileName(p)}
                    </span>
                  ))}
                </p>
              </li>
            ))}
          </ul>
          {summary}
        </div>
        <div className="space-y-3">
          <p className="text-sm text-slate-200">
            {together.length > 1 ? 'Saem' : 'Sai'} {dayLabel(first.posts[0].local_time).toLowerCase()} às{' '}
            <b className="font-semibold text-slate-50 tabular-nums">{hour(first.posts[0].local_time)}</b>
          </p>
          <Countdown to={at(first)} />
        </div>
      </div>
    </div>
  )
}
