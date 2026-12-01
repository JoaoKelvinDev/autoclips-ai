export interface ComponentCheck {
  name: string
  ok: boolean
  required: boolean
  detail: string
}

export interface ReadyResponse {
  status: 'ok' | 'degraded' | 'error'
  environment: string
  database: 'sqlite' | 'postgresql' | 'other'
  job_backend: string
  paid_generation_enabled: boolean
  checks: ComponentCheck[]
}
