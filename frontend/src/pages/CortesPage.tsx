import { useState } from 'react'
import { clearHandoff, loadHandoff } from '../lib/handoff'
import { ModulePending } from './ModulePending'

// O Motor de Cortes chega na Fase 1. Aqui já recebemos o vídeo enviado pelo Radar,
// sem iniciar download nem processamento.
export function CortesPage() {
  const [handoff, setHandoff] = useState(loadHandoff)

  return (
    <div className="space-y-6">
      {handoff && (
        <section className="max-w-3xl rounded-xl border border-rose-500/30 bg-rose-500/5 p-5">
          <p className="text-sm font-medium text-rose-300">Vídeo recebido do Radar de Tendências</p>
          <div className="mt-3 flex gap-4">
            {handoff.thumbnailUrl && (
              <img
                src={handoff.thumbnailUrl}
                alt=""
                referrerPolicy="no-referrer"
                className="h-20 w-36 shrink-0 rounded-lg object-cover"
              />
            )}
            <div className="min-w-0">
              <p className="line-clamp-2 font-medium">{handoff.title}</p>
              {handoff.creatorName && <p className="text-sm text-slate-400">{handoff.creatorName}</p>}
              <a
                href={handoff.sourceUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="mt-1 block truncate text-sm text-rose-300 hover:text-rose-200"
              >
                {handoff.sourceUrl}
              </a>
            </div>
          </div>
          <p className="mt-4 text-sm text-slate-300">
            O link já fica pré-preenchido para o Motor de Cortes. Nada foi baixado ou processado. Quando o motor estiver
            pronto (Fase 1), você confirma que tem direitos/autorização sobre o conteúdo antes de qualquer
            processamento.
          </p>
          <button
            type="button"
            onClick={() => {
              clearHandoff()
              setHandoff(null)
            }}
            className="mt-3 text-sm text-slate-400 hover:text-white"
          >
            Descartar vídeo selecionado
          </button>
        </section>
      )}
      <ModulePending
        title="Motor de Cortes"
        description="Envie um vídeo ou cole um link autorizado para gerar cortes verticais com legendas."
        phase="Fases 1 a 5"
        items={[
          'Upload/link com validação de segurança e confirmação de direitos',
          'Transcrição local com faster-whisper (CPU, sem custo)',
          'Seleção heurística dos melhores momentos, com justificativa',
          'Render 9:16 com FFmpeg, legendas SRT/ASS e editor de cortes',
        ]}
      />
    </div>
  )
}
