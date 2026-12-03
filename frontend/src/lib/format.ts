// Formatação pt-BR. Valor ausente vira null para a UI decidir como explicar (nunca "0").

const compact = new Intl.NumberFormat('pt-BR', { notation: 'compact', maximumFractionDigits: 1 })
const integer = new Intl.NumberFormat('pt-BR')
const percent = new Intl.NumberFormat('pt-BR', { style: 'percent', maximumFractionDigits: 1 })

export function formatCompact(value: number | null): string | null {
  return value === null ? null : compact.format(value)
}

export function formatInteger(value: number | null): string | null {
  return value === null ? null : integer.format(value)
}

export function formatPercent(value: number | null): string | null {
  return value === null ? null : percent.format(value)
}

export function formatDuration(seconds: number | null): string | null {
  if (seconds === null) return null
  const s = Math.round(seconds)
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = s % 60
  const pad = (n: number) => String(n).padStart(2, '0')
  return h > 0 ? `${h}:${pad(m)}:${pad(sec)}` : `${m}:${pad(sec)}`
}

export function formatRelative(iso: string | null, now: number = Date.now()): string | null {
  if (!iso) return null
  const diff = Math.round((now - new Date(iso).getTime()) / 1000)
  if (diff < 60) return 'agora há pouco'
  const min = Math.round(diff / 60)
  if (min < 60) return `há ${min} min`
  const h = Math.round(min / 60)
  if (h < 48) return `há ${h} h`
  const d = Math.round(h / 24)
  return `há ${d} dias`
}

export function formatTime(iso: string | null): string | null {
  if (!iso) return null
  return new Date(iso).toLocaleString('pt-BR', { dateStyle: 'short', timeStyle: 'short' })
}

export function formatBytes(bytes: number | null | undefined): string | null {
  if (bytes === null || bytes === undefined) return null
  const units = ['B', 'KB', 'MB', 'GB']
  let value = bytes
  let i = 0
  while (value >= 1024 && i < units.length - 1) {
    value /= 1024
    i++
  }
  return `${value.toLocaleString('pt-BR', { maximumFractionDigits: i === 0 ? 0 : 1 })} ${units[i]}`
}
