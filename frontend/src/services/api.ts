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

export function apiSend<T>(method: 'PUT' | 'PATCH', path: string, body: unknown): Promise<T> {
  return request<T>(path, {
    method,
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export async function request<T>(path: string, init: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, init)
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') throw err
    throw new ApiError('network_error', 'Não foi possível conectar à API. Ela está rodando?', 0)
  }
  const body = res.status === 204 ? null : await res.json().catch(() => null)
  if (!res.ok) {
    const code = body?.error?.code ?? `http_${res.status}`
    const message = body?.error?.message ?? 'Erro inesperado na API.'
    throw new ApiError(code, message, res.status)
  }
  return body as T
}

export async function apiDelete(path: string): Promise<void> {
  await request<unknown>(path, { method: 'DELETE', headers: { Accept: 'application/json' } })
}

// Upload binário com progresso real (fetch ainda não informa progresso de envio).
export function uploadFile<T>(
  path: string,
  file: File,
  onProgress: (percent: number) => void,
  signal?: AbortSignal,
): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('PUT', `${BASE}${path}`)
    xhr.setRequestHeader('Content-Type', 'application/octet-stream')
    xhr.setRequestHeader('Accept', 'application/json')
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 1000) / 10)
    }
    xhr.onload = () => {
      let body: { error?: { code?: string; message?: string } } | null = null
      try {
        body = JSON.parse(xhr.responseText)
      } catch {
        body = null
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(body as T)
      else
        reject(
          new ApiError(
            body?.error?.code ?? `http_${xhr.status}`,
            body?.error?.message ?? 'Falha no envio do arquivo.',
            xhr.status,
          ),
        )
    }
    xhr.onerror = () => reject(new ApiError('network_error', 'Conexão perdida durante o envio.', 0))
    xhr.onabort = () => reject(new DOMException('Envio cancelado', 'AbortError'))
    signal?.addEventListener('abort', () => xhr.abort())
    xhr.send(file)
  })
}
