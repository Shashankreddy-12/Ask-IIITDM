import { afterEach, describe, expect, it, vi } from 'vitest'
import { createLiveClient } from './client'
import { mockAnswers } from './mock'
import { officialSourceUrl } from '../components/CitationCard'

const query = { query: 'A question', filters: {} }
const signal = () => new AbortController().signal
const json = (data: unknown) => new Response(JSON.stringify(data))
afterEach(() => vi.useRealTimers())

describe('live transport', () => {
  it.each([
    [502, 'provider_schema_rejected', 'generation_format'],
    [502, 'malformed_provider_output', 'generation_format'],
    [429, 'generation_day_limit', 'daily_limit'],
    [429, 'generation_minute_limit', 'minute_limit'],
    [429, 'provider_rate_limit', 'rate_limited'],
  ] as const)('distinguishes %s %s from missing evidence', async (status, code, kind) => {
    const body = JSON.stringify({ detail: { code, message: 'internal detail' } })
    const fetcher = vi.fn<typeof fetch>(async () => new Response(body, { status }))
    await expect(createLiveClient({ fetcher }).answer(query, signal())).rejects.toMatchObject({ kind })
    expect(fetcher).toHaveBeenCalledTimes(1)
  })

  it('accepts the complete wire shape', async () => {
    const fetcher = vi.fn<typeof fetch>(async () => json(mockAnswers.answer))
    await expect(createLiveClient({ fetcher }).answer(query, signal())).resolves.toEqual(mockAnswers.answer)
  })

  it.each([
    ['HTML', () => new Response('<body>Vite fallback</body>')],
    ['unknown answer status', () => json({ ...mockAnswers.answer, status: 'unknown' })],
    ['missing metadata', () => json({ ...mockAnswers.answer, snapshot_id: undefined })],
    ['unexpected citation', () => json({ ...mockAnswers.answer, answer: 'Text [S9]' })],
    ['citation from a different position', () => json({ ...mockAnswers.conflict, answer: 'Text [S2] [S1]' })],
    ['invalid page number', () => json({ ...mockAnswers.answer, citations: [{ ...mockAnswers.answer.citations[0], pages: [0] }] })],
    ['no citations on an answer', () => json({ ...mockAnswers.answer, answer: 'Claim without a source.', citations: [] })],
  ])('rejects %s without yielding an answer', async (_case, reply) => {
    const fetcher = vi.fn<typeof fetch>(async () => reply())
    await expect(createLiveClient({ fetcher }).answer(query, signal())).rejects.toMatchObject({ kind: 'malformed' })
    expect(fetcher).toHaveBeenCalledTimes(1)
  })

  it('bounds a stalled response body and aborts the fetch without a retry', async () => {
    vi.useFakeTimers()
    const stalled = new Response(new ReadableStream({ start() { /* no bytes arrive */ } }))
    const fetcher = vi.fn<typeof fetch>(async () => stalled)
    const client = createLiveClient({ fetcher, answerTimeout: 40 })
    const pending = expect(client.answer(query, signal())).rejects.toMatchObject({ kind: 'timeout' })
    await vi.advanceTimersByTimeAsync(40)
    await pending
    expect(fetcher).toHaveBeenCalledTimes(1)
    expect(fetcher.mock.calls[0][1]?.signal?.aborted).toBe(true)
  })

  it('distinguishes network failures from protocol errors', async () => {
    const fetcher = vi.fn<typeof fetch>().mockRejectedValue(new TypeError('failed to fetch'))
    await expect(createLiveClient({ fetcher }).answer(query, signal())).rejects.toMatchObject({ kind: 'network' })
    expect(fetcher).toHaveBeenCalledTimes(1)
  })

  it.each(['//external.example', 'https://external.example/api', '/api/../other', '/a?target=/api', '/api\\host'])('rejects unsafe API path %s', (base) => {
    expect(() => createLiveClient({ base })).toThrow()
  })
})

describe('source URL validation', () => {
  it.each([
    'javascript:alert(1)', 'data:text/html,test', '//old.iiitdm.ac.in/file.pdf',
    'http://old.iiitdm.ac.in/file.pdf', 'https://old.iiitdm.ac.in.example.org/file.pdf',
    'https://someone@old.iiitdm.ac.in/file.pdf', 'https://old.iiitdm.ac.in:8080/file.pdf',
    'https://old.iiitdm.ac.in\\@example.org/file.pdf',
  ])('rejects %s', (url) => expect(officialSourceUrl(url)).toBeUndefined())

  it('preserves the returned path and query of an approved source', () => {
    const url = 'https://www.old.iiitdm.ac.in/archive/file.pdf?v=2'
    expect(officialSourceUrl(url)).toBe(url)
  })
})
