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

export function apiGet<T>(path: string, signal?: AbortSignal): Promise<T> {
  return request<T>(path, { signal, headers: { Accept: 'application/json' } })
}

export function apiPost<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  return request<T>(path, {
    method: 'POST',
    signal,
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

async function request<T>(path: string, init: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, init)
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
