import { i18n } from '@/i18n'

export class ApiError extends Error {
  status: number
  code: string
  detail: unknown

  constructor(status: number, code: string, message: string, detail?: unknown) {
    super(message)
    this.status = status
    this.code = code
    this.detail = detail
  }
}

const API_BASE = '/api/v1'

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (!(init.body instanceof FormData) && !headers.has('Content-Type') && init.body) {
    headers.set('Content-Type', 'application/json')
  }

  const resp = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    credentials: 'include',
  })

  if (!resp.ok) {
    let code = 'HTTP_ERROR'
    let message = i18n.global.t('common.state.requestFailed', { status: resp.status })
    let detail: unknown = null
    try {
      const body = await resp.json()
      if (body?.error) {
        code = body.error.code || code
        message = body.error.message || message
        detail = body.error.detail
      } else if (body?.detail) {
        message = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
      }
    } catch {
      // ignore non-JSON error
    }
    throw new ApiError(resp.status, code, message, detail)
  }

  if (resp.status === 204) {
    return undefined as T
  }
  return (await resp.json()) as T
}

// Localize known backend error codes; unknown codes keep the server's message.
export function apiErrorText(err: unknown): string {
  if (err instanceof ApiError) {
    const key = `errors.${err.code}`
    if (i18n.global.te(key)) {
      const params =
        err.detail && typeof err.detail === 'object' ? (err.detail as Record<string, unknown>) : {}
      return i18n.global.t(key, params)
    }
    return err.message
  }
  return err instanceof Error ? err.message : String(err)
}

export const api = {
  get: <T>(path: string) => request<T>(path, { method: 'GET' }),
  post: <T>(path: string, body?: unknown) =>
    request<T>(path, {
      method: 'POST',
      body: body instanceof FormData ? body : body !== undefined ? JSON.stringify(body) : undefined,
    }),
  patch: <T>(path: string, body?: unknown) =>
    request<T>(path, {
      method: 'PATCH',
      body: body !== undefined ? JSON.stringify(body) : undefined,
    }),
  put: <T>(path: string, body?: unknown) =>
    request<T>(path, {
      method: 'PUT',
      body: body !== undefined ? JSON.stringify(body) : undefined,
    }),
  delete: <T>(path: string) => request<T>(path, { method: 'DELETE' }),
}
