import { isAnswerResult, isRecord, type AnswerRequest, type AnswerResult } from './contracts'

export type ServiceAvailability = 'available' | 'backend' | 'database' | 'unverified'
export type Failure = 'validation' | 'request_too_large' | 'rate_limited' | 'busy' | 'backend' |
  'daily_limit' | 'minute_limit' | 'generation_format' |
  'retrieval' | 'generation' | 'verification' | 'provider_request' | 'network' | 'timeout' | 'server_timeout' | 'malformed'

export class ApiError extends Error {
  constructor(readonly kind: Failure, options?: ErrorOptions) {
    super(kind, options)
    this.name = 'ApiError'
  }
}

export interface AnswerClient {
  mode: 'mock' | 'live'
  answer(request: AnswerRequest, signal: AbortSignal): Promise<AnswerResult>
  availability(signal: AbortSignal): Promise<ServiceAvailability>
}

function basePath(value: string): string {
  const path = value.replace(/\/$/, '')
  if (!/^\/(?:[a-z0-9_-]+\/)*[a-z0-9_-]+$/i.test(path)) {
    throw new Error('VITE_ASK_API_BASE must be a same-origin path such as /api.')
  }
  return path
}

function failureFor(status: number, body: unknown): Failure {
  const detail = isRecord(body) ? body.detail : null
  if (status === 422 || status === 400) return 'validation'
  // The answer route sends a structured code for GenerationError, including its 503s.
  if (isRecord(detail) && typeof detail.code === 'string' && typeof detail.message === 'string' &&
      [429, 502, 503, 504].includes(status)) {
    if (status === 429 && detail.code === 'generation_day_limit') return 'daily_limit'
    if (status === 429 && detail.code === 'generation_minute_limit') return 'minute_limit'
    if (status === 429) return 'rate_limited'
    if (status === 504) return 'server_timeout'
    if (detail.code === 'provider_request') return 'provider_request'
    if (['provider_schema_rejected', 'malformed_provider_output', 'model_output_truncated']
      .includes(detail.code)) return 'generation_format'
    if (['missing_inline_citation', 'quote_not_in_chunk', 'unknown_citation_id',
         'unsupported_number', 'unsupported_course_code'].includes(detail.code)) return 'verification'
    return 'generation'
  }
  if (status === 413) return 'request_too_large'
  if (status === 429) return 'rate_limited'
  if (status === 503 && detail === 'Staging API is busy.') return 'busy'
  if (status === 503 && detail === 'Retrieval dependencies are unavailable.') return 'retrieval'
  if (status === 504) return 'server_timeout'
  if (status >= 500 || status === 404) return 'backend'
  return 'malformed'
}

async function readJson(response: Response): Promise<unknown> {
  try {
    return await response.json()
  } catch {
    return undefined
  }
}

export function createLiveClient({ base = '/api', fetcher = fetch, answerTimeout = 45_000 } = {}): AnswerClient {
  const path = basePath(base)

  async function request(endpoint: string, init: RequestInit, outer: AbortSignal, ms: number) {
    const controller = new AbortController()
    const abort = () => controller.abort(outer.reason)
    if (outer.aborted) abort()
    else outer.addEventListener('abort', abort, { once: true })

    const timeoutError = new ApiError('timeout')
    const timer = setTimeout(() => controller.abort(timeoutError), ms)
    let onAbort: (() => void) | undefined
    const cancelled = new Promise<never>((_, reject) => {
      onAbort = () => reject(controller.signal.reason)
      if (controller.signal.aborted) onAbort()
      else controller.signal.addEventListener('abort', onAbort, { once: true })
    })

    try {
      const operation = async () => {
        const response = await fetcher(`${path}${endpoint}`, {
          ...init, signal: controller.signal, credentials: 'omit', redirect: 'error', cache: 'no-store',
        })
        const body = await readJson(response)
        return { response, body }
      }
      return await (outer.aborted ? cancelled : Promise.race([cancelled, operation()]))
    } catch (error) {
      if (controller.signal.aborted) throw controller.signal.reason
      throw new ApiError('network', { cause: error })
    } finally {
      clearTimeout(timer)
      outer.removeEventListener('abort', abort)
      if (onAbort) controller.signal.removeEventListener('abort', onAbort)
    }
  }

  async function probe(endpoint: string, signal: AbortSignal) {
    try {
      return await request(endpoint, { method: 'GET' }, signal, 8_000)
    } catch {
      return undefined
    }
  }

  return {
    mode: 'live',
    async answer(payload, signal) {
      const { response, body } = await request('/answer', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
      }, signal, answerTimeout)
      if (!response.ok) throw new ApiError(failureFor(response.status, body))
      if (!isAnswerResult(body)) throw new ApiError('malformed')
      return body
    },
    async availability(signal) {
      const [health, ready] = await Promise.all([probe('/health', signal), probe('/ready', signal)])
      if (!health?.response.ok || !isRecord(health.body) || health.body.status !== 'ok') return 'backend'
      if (ready?.response.status === 503 && isRecord(ready.body) && ready.body.status === 'not_ready') return 'database'
      if (ready?.response.ok && isRecord(ready.body) && ready.body.status === 'ready') return 'available'
      return 'unverified'
    },
  }
}
