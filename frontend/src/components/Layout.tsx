import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useLocation } from 'react-router-dom'
import { apiGet } from '../services/api'
import type { PostList } from '../types/publishing'

const NAV = [
  { to: '/radar', label: 'Radar de Tendências', hint: 'Vídeos e notícias em alta' },
  { to: '/cortes', label: 'Motor de Cortes', hint: 'Cortes verticais legendados' },
  { to: '/studio', label: 'Studio IA', hint: 'Vídeos animados explicativos' },
  { to: '/agenda', label: 'Agenda', hint: 'TikTok, Kwai e YouTube no horário' },
  { to: '/status', label: 'Status do sistema', hint: 'Saúde da API e dependências' },
]

// Olha a agenda a cada 30 s: quando chega a hora de um post, avisa em qualquer página (e no navegador).
function useDueCount(): { due: number; pending: number } {
  const [due, setDue] = useState(0)
  const [pending, setPending] = useState(0)
  const last = useRef(0)
  const lastPending = useRef(0)
  useEffect(() => {
    const check = () =>
      apiGet<PostList>('/publishing/posts')
        .then((res) => {
          if (res.due_count > last.current && 'Notification' in window && Notification.permission === 'granted') {
            const kwai = res.due_kwai ?? 0
            const tiktok = res.due_count - kwai
            new Notification(kwai > 0 ? 'AutoClips: hora de postar no Kwai' : 'AutoClips: hora de postar no TikTok', {
              body: [
                kwai > 0 ? `${kwai} vídeo(s) prontos para o Kwai` : '',
                tiktok > 0 ? `${tiktok} para o TikTok` : '',
              ]
                .filter(Boolean)
                .join(' e ') + '. Abra a Agenda.',
            })
          }
          const waiting = res.pending_count ?? 0
          if (waiting > lastPending.current && 'Notification' in window && Notification.permission === 'granted') {
            new Notification('AutoClips: vídeo esperando sua aprovação', {
              body: `${waiting} vídeo(s) prontos. Abra a Agenda e aprove para postar.`,
            })
          }
          lastPending.current = waiting
          setPending(waiting)
          last.current = res.due_count
          setDue(res.due_count)
        })
        .catch(() => undefined)
    void check()
    const timer = window.setInterval(() => void check(), 30_000)
    return () => window.clearInterval(timer)
  }, [])
  return { due, pending }
}

export function Layout() {
  const { due, pending } = useDueCount()
  const onAgenda = useLocation().pathname.startsWith('/agenda') // a própria página já mostra o que falta
  const [perm, setPerm] = useState(() => ('Notification' in window ? Notification.permission : 'denied'))
  return (
    <div className="flex min-h-full flex-col md:flex-row">
      <aside className="border-b border-slate-800 bg-slate-900/60 md:w-64 md:shrink-0 md:border-r md:border-b-0">
        <div className="flex items-center gap-2 px-5 py-5">
          <span className="grid h-8 w-8 place-items-center rounded-lg bg-rose-500 text-sm font-bold">▶</span>
          <span className="text-lg font-semibold tracking-tight">AutoClips AI</span>
        </div>
        <nav aria-label="Navegação principal" className="flex gap-1 overflow-x-auto px-3 pb-3 md:flex-col">
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              className={({ isActive }) =>
                `rounded-lg px-3 py-2 text-sm whitespace-nowrap transition-colors focus-visible:outline-2 focus-visible:outline-rose-400 ${
                  isActive ? 'bg-slate-800 text-white' : 'text-slate-400 hover:bg-slate-800/60 hover:text-slate-200'
                }`
              }
            >
              <span className="block font-medium">
                {item.label}
                {item.to === '/agenda' && due > 0 && (
                  <span className="ml-2 rounded-full bg-amber-500 px-1.5 text-xs font-bold text-slate-900">{due}</span>
                )}
                {item.to === '/agenda' && pending > 0 && (
                  <span
                    title={`${pending} aguardando aprovação`}
                    className="ml-2 rounded-full bg-rose-500 px-1.5 text-xs font-bold text-white"
                  >
                    {pending}
                  </span>
                )}
              </span>
              <span className="hidden text-xs text-slate-500 md:block">{item.hint}</span>
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="min-w-0 flex-1 px-5 py-8 md:px-10">
        {due > 0 && !onAgenda && (
          <div role="status" className="mb-6 flex flex-wrap items-center gap-3 rounded-xl border border-amber-400/60 bg-amber-500/10 px-4 py-3 text-sm text-amber-100">
            <span>Hora de postar: {due === 1 ? '1 post espera' : `${due} posts esperam`} você na Agenda.</span>
            <Link to="/agenda" className="rounded-lg bg-amber-500 px-3 py-1 text-xs font-semibold text-slate-900 hover:bg-amber-400">
              Abrir agenda
            </Link>
          </div>
        )}
        {perm === 'default' && (
          <div className="mb-6 flex flex-wrap items-center gap-3 rounded-xl border border-slate-800 bg-slate-900/60 px-4 py-2 text-xs text-slate-400">
            <span>Quer um aviso do navegador quando chegar a hora de postar?</span>
            <button
              type="button"
              onClick={() => void Notification.requestPermission().then(setPerm)}
              className="rounded-lg bg-slate-800 px-3 py-1 font-medium text-slate-200 hover:bg-slate-700"
            >
              Ativar avisos
            </button>
          </div>
        )}
        <Outlet />
      </main>
    </div>
  )
}
