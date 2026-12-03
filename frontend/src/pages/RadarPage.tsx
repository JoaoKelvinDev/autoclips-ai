import { useSearchParams } from 'react-router-dom'
import { NewsPanel } from '../components/news/NewsPanel'
import { TrendsPage } from './TrendsPage'

const TABS = [
  { key: 'videos', label: 'Vídeos' },
  { key: 'noticias', label: 'Notícias' },
] as const

export function RadarPage() {
  const [params, setParams] = useSearchParams()
  const tab = params.get('aba') === 'noticias' ? 'noticias' : 'videos'

  return (
    <section className="mx-auto max-w-7xl">
      <h1 className="text-2xl font-semibold tracking-tight">Radar de Tendências</h1>
      <div role="tablist" aria-label="Tipo de conteúdo" className="mt-4 mb-6 flex gap-1 border-b border-slate-800">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={tab === t.key}
            onClick={() => setParams(t.key === 'videos' ? {} : { aba: t.key }, { replace: true })}
            className={`-mb-px border-b-2 px-4 py-2 text-sm font-medium transition-colors focus-visible:outline-2 focus-visible:outline-rose-400 ${
              tab === t.key ? 'border-rose-500 text-white' : 'border-transparent text-slate-400 hover:text-slate-200'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>
      <div role="tabpanel">{tab === 'videos' ? <TrendsPage /> : <NewsPanel />}</div>
    </section>
  )
}
