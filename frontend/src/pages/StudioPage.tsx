import { useState } from 'react'
import { clearStudioHandoff, loadStudioHandoff } from '../lib/handoff'
import { formatTime } from '../lib/format'
import { ModulePending } from './ModulePending'

// O Studio IA chega na Fase 0.7. Aqui já recebemos o assunto enviado pelo Radar de
// Notícias com as fontes originais; nada é gerado nem cobrado.
export function StudioPage() {
  const [handoff, setHandoff] = useState(loadStudioHandoff)

  return (
    <div className="space-y-6">
      {handoff && (
        <section className="max-w-3xl rounded-xl border border-rose-500/30 bg-rose-500/5 p-5">
          <p className="text-sm font-medium text-rose-300">Assunto recebido do Radar de Notícias</p>
          <h2 className="mt-2 text-lg font-semibold">{handoff.topic}</h2>
          <p className="mt-1 text-xs text-slate-500">Capturado em {formatTime(handoff.capturedAt)}</p>
          <p className="mt-4 text-xs font-medium text-slate-400">Fontes que irão para o roteiro ({handoff.sources.length})</p>
          <ul className="mt-2 space-y-1.5">
            {handoff.sources.map((s) => (
              <li key={s.url} className="text-sm">
                <a href={s.url} target="_blank" rel="noopener noreferrer" className="text-slate-200 hover:text-rose-200">
                  {s.title}
                </a>
                <span className="text-xs text-slate-500">
                  {' '}
                  · {s.publisher}
                  {s.publishedAt && ` · ${formatTime(s.publishedAt)}`}
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-4 text-sm text-slate-300">
            O rascunho fica guardado aqui. Quando o Studio IA estiver pronto (Fase 0.7), o roteiro será montado só com
            essas fontes e precisará da sua aprovação antes de qualquer geração.
          </p>
          <button
            type="button"
            onClick={() => {
              clearStudioHandoff()
              setHandoff(null)
            }}
            className="mt-3 text-sm text-slate-400 hover:text-white"
          >
            Descartar assunto selecionado
          </button>
        </section>
      )}
      <ModulePending
        title="Studio IA"
        description="Transforme um tema ou notícia em vídeo explicativo animado original."
        phase="Fase 0.7"
        items={[
          'Roteiro e storyboard por templates locais (sem API paga)',
          'Motion graphics com FFmpeg, narração local (Piper TTS) e legendas',
          'Tela final com fontes/referências',
        ]}
      />
    </div>
  )
}
