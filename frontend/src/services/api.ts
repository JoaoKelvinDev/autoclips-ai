// Cliente HTTP do backend. Todas as chamadas usam o prefixo /api/v1 (proxy do Vite em dev).

export class ApiError extends Error {
  readonly code: string
  readonly status: number

  constructor(code: string, message: string, status: number) {
    super(message)
    this.code = code
    this.status = status
  }
}

const BASE = '/api/v1'

export async function apiGet<T>(path: string, signal?: AbortSignal): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, { signal, headers: { Accept: 'application/json' } })
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') throw err
    throw new ApiError('network_error', 'Não foi possível conectar à API. Ela está rodando?', 0)
  }
  const body = await res.json().catch(() => null)
  if (!res.ok) {
    const code = body?.error?.code ?? `http_${res.status}`
    const message = body?.error?.message ?? 'Erro inesperado na API.'
    throw new ApiError(code, message, res.status)
  }
  return body as T
}
