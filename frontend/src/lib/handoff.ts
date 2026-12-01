// Encaminhamento Radar → Motor de Cortes. Guardado na sessão para sobreviver a um F5.
import type { StudioHandoff } from '../types/news'
import type { ClipSourceHandoff } from '../types/trends'

const KEY = 'autoclips.clipSource'

export function saveHandoff(value: ClipSourceHandoff): void {
  sessionStorage.setItem(KEY, JSON.stringify(value))
}

export function loadHandoff(): ClipSourceHandoff | null {
  try {
    const raw = sessionStorage.getItem(KEY)
    return raw ? (JSON.parse(raw) as ClipSourceHandoff) : null
  } catch {
    return null
  }
}

export function clearHandoff(): void {
  sessionStorage.removeItem(KEY)
}

// Encaminhamento Radar de Notícias → Studio IA.
const STUDIO_KEY = 'autoclips.studioSource'

export function saveStudioHandoff(value: StudioHandoff): void {
  sessionStorage.setItem(STUDIO_KEY, JSON.stringify(value))
}

export function loadStudioHandoff(): StudioHandoff | null {
  try {
    const raw = sessionStorage.getItem(STUDIO_KEY)
    return raw ? (JSON.parse(raw) as StudioHandoff) : null
  } catch {
    return null
  }
}

export function clearStudioHandoff(): void {
  sessionStorage.removeItem(STUDIO_KEY)
}
