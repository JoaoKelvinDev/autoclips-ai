import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { ModulePending } from './pages/ModulePending'
import { CortesPage } from './pages/CortesPage'
import { StatusPage } from './pages/StatusPage'
import { TrendsPage } from './pages/TrendsPage'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Navigate to="/radar" replace />} />
          <Route path="/radar" element={<TrendsPage />} />
          <Route path="/trends" element={<Navigate to="/radar" replace />} />
          <Route path="/cortes" element={<CortesPage />} />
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
