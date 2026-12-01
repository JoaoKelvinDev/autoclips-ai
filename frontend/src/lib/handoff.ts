// Encaminhamento Radar → Motor de Cortes. Guardado na sessão para sobreviver a um F5.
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
