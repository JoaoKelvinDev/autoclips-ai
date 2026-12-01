import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { ModulePending } from './pages/ModulePending'
import { StatusPage } from './pages/StatusPage'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Navigate to="/status" replace />} />
          <Route
            path="/radar"
            element={
              <ModulePending
                title="Radar de Tendências"
                description="Descubra vídeos e notícias em alta nas fontes habilitadas e encaminhe ao Motor de Cortes ou ao Studio IA."
                phase="Fase 0.5 (vídeos) e Fase 0.6 (notícias)"
                items={[
                  'Cards de vídeos do YouTube (YouTube Data API — chave gratuita com quota diária)',
                  'Filtros por região, tema, período e ordenação por tendência explicável',
                  'Ações Copiar link, Abrir na plataforma e Gerar cortes',
                  'Aba Notícias em alta com fontes gratuitas (GDELT/RSS), agrupadas por assunto',
                ]}
              />
            }
          />
          <Route
            path="/cortes"
            element={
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
            }
          />
          <Route
            path="/studio"
            element={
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
            }
          />
          <Route path="/status" element={<StatusPage />} />
          <Route path="*" element={<Navigate to="/status" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
