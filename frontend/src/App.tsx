import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { AgendaPage } from './pages/AgendaPage'
import { AnimationPage } from './pages/AnimationPage'
import { CortesPage } from './pages/CortesPage'
import { ProjectPage } from './pages/ProjectPage'
import { RadarPage } from './pages/RadarPage'
import { StatusPage } from './pages/StatusPage'
import { StudioPage } from './pages/StudioPage'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Navigate to="/radar" replace />} />
          <Route path="/radar" element={<RadarPage />} />
          <Route path="/trends" element={<Navigate to="/radar" replace />} />
          <Route path="/cortes" element={<CortesPage />} />
          <Route path="/cortes/:projectId" element={<ProjectPage />} />
          <Route path="/studio" element={<StudioPage />} />
          <Route path="/studio/:animationId" element={<AnimationPage />} />
          <Route path="/agenda" element={<AgendaPage />} />
          <Route path="/status" element={<StatusPage />} />
          <Route path="*" element={<Navigate to="/status" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
