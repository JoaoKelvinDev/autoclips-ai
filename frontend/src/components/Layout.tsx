import { NavLink, Outlet } from 'react-router-dom'

const NAV = [
  { to: '/radar', label: 'Radar de Tendências', hint: 'Vídeos e notícias em alta' },
  { to: '/cortes', label: 'Motor de Cortes', hint: 'Cortes verticais legendados' },
  { to: '/studio', label: 'Studio IA', hint: 'Vídeos animados explicativos' },
  { to: '/status', label: 'Status do sistema', hint: 'Saúde da API e dependências' },
]

export function Layout() {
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
              <span className="block font-medium">{item.label}</span>
              <span className="hidden text-xs text-slate-500 md:block">{item.hint}</span>
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="flex-1 px-5 py-8 md:px-10">
        <Outlet />
      </main>
    </div>
  )
}
