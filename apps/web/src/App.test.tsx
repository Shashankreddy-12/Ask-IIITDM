import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { App } from './App'
import { ApiError, createLiveClient, type AnswerClient, type Failure } from './api/client'
import { configureClient } from './api/config'
import type { AnswerResult } from './api/contracts'
import { demoQuestions, mockAnswers } from './api/mock'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

const json = (payload: unknown, status = 200) => new Response(JSON.stringify(payload), { status })
const probe = (url: string) => url.endsWith('/health') ? json({ status: 'ok' }) : json({ status: 'ready' })
const fixture = (): AnswerResult => structuredClone(mockAnswers.answer)

function submit(query = 'How does this work?') {
  fireEvent.change(screen.getByLabelText('Ask a question'), { target: { value: query } })
  fireEvent.click(screen.getByRole('button', { name: /Ask IIITDM/ }))
}

function liveWith(reply: () => Response | Promise<Response>) {
  const fetcher = vi.fn<typeof fetch>(async (url) => String(url).endsWith('/answer') ? reply() : probe(String(url)))
  return { client: createLiveClient({ fetcher }), fetcher }
}

describe('single-turn question flow', () => {
  it('submits the question directly without manual scope controls or inherited filters', async () => {
    const { client, fetcher } = liveWith(() => json(fixture()))
    render(<App client={client} />)
    expect(screen.queryByRole('combobox')).toBeNull()
    expect(screen.queryByText(/academic scope/i)).toBeNull()
    submit('  A scoped question?  ')
    await screen.findByRole('heading', { name: 'Answer' })
    expect(fetcher).toHaveBeenCalledWith('/api/answer', expect.objectContaining({ method: 'POST', credentials: 'omit',
      body: JSON.stringify({ query: 'A scoped question?', filters: {} }),
    }))
    fireEvent.click(screen.getByRole('button', { name: 'New question' }))
    expect((screen.getByLabelText('Ask a question') as HTMLTextAreaElement).value).toBe('')
    expect(document.activeElement).toBe(screen.getByLabelText('Ask a question'))
    submit('Independent question?')
    await screen.findByText('Independent question?')
    const posts = fetcher.mock.calls.filter(([url]) => url === '/api/answer')
    expect(posts).toHaveLength(2)
    expect(JSON.parse(String(posts[1][1]?.body)).query).toBe('Independent question?')
    expect(String(posts[1][1]?.body)).not.toContain('A scoped question?')
  })

  it('lets students preview and edit an example before sending it', async () => {
    const { client, fetcher } = liveWith(() => json(fixture()))
    render(<App client={client} />)
    await screen.findByText('Service ready')
    const example = screen.getByRole('button', { name: /How many NPTEL credits/ })
    fireEvent.click(example)
    const input = screen.getByLabelText('Ask a question') as HTMLTextAreaElement
    expect(input.value).toBe(example.textContent)
    expect(document.activeElement).toBe(input)
    fireEvent.keyDown(input, { key: 'Enter' })
    expect(fetcher.mock.calls.some(([url]) => url === '/api/answer')).toBe(false)
    fireEvent.keyDown(input, { key: 'Enter', ctrlKey: true })
    await screen.findByRole('heading', { name: 'Answer' })
    expect(fetcher.mock.calls.filter(([url]) => url === '/api/answer')).toHaveLength(1)
  })

  it('preserves the original wording for a clarification without automatically resubmitting', async () => {
    const { client, fetcher } = liveWith(() => json({ ...mockAnswers.abstention, status: 'needs_clarification' }))
    render(<App client={client} />)
    submit('When are exams?')
    await screen.findByRole('heading', { name: 'Clarification needed' })
    fireEvent.click(screen.getByRole('button', { name: 'Edit question' }))
    expect((screen.getByLabelText('Ask a question') as HTMLTextAreaElement).value).toBe('When are exams?')
    expect(fetcher.mock.calls.filter(([url]) => url === '/api/answer')).toHaveLength(1)
  })

  it('validates blank input locally', async () => {
    const { client, fetcher } = liveWith(() => json(fixture()))
    render(<App client={client} />)
    await screen.findByText('Service ready')
    submit('  ')
    expect(screen.getByRole('alert').textContent).toContain('Enter a question')
    expect(fetcher.mock.calls.filter(([url]) => url === '/api/answer')).toHaveLength(0)
  })

  it('shows loading and suppresses duplicate submits while a request is pending', async () => {
    let finish!: (answer: AnswerResult) => void
    const answer = vi.fn(() => new Promise<AnswerResult>((resolve) => { finish = resolve }))
    const client: AnswerClient = { mode: 'mock', answer, availability: async () => 'available' }
    render(<App client={client} />)
    const form = screen.getByLabelText('Ask a question').closest('form')!
    fireEvent.change(screen.getByLabelText('Ask a question'), { target: { value: 'First question' } })
    act(() => { fireEvent.submit(form); fireEvent.submit(form) })
    expect(screen.getByRole('status').textContent).toContain('Waiting for a complete response')
    expect((screen.getByRole('button', { name: /Waiting for answer/ }) as HTMLButtonElement).disabled).toBe(true)
    expect(answer).toHaveBeenCalledTimes(1)
    await act(async () => finish(fixture()))
    expect(screen.getByRole('heading', { name: 'Answer' })).toBeTruthy()
  })

  it('ignores a cancelled response that arrives after a newer completion', async () => {
    let finish!: (answer: AnswerResult) => void
    const answer = vi.fn<AnswerClient['answer']>()
      .mockImplementationOnce(() => new Promise((resolve) => { finish = resolve }))
      .mockResolvedValueOnce(mockAnswers.conflict)
    render(<App client={{ mode: 'mock', answer, availability: async () => 'available' }} />)
    submit('Old question')
    fireEvent.click(screen.getByRole('button', { name: 'Stop waiting' }))
    expect(answer.mock.calls[0][1].aborted).toBe(true)
    submit('New question')
    await screen.findByRole('heading', { name: 'Conflicting evidence' })
    await act(async () => finish(fixture()))
    expect(screen.queryByText('Old question')).toBeNull()
    expect(screen.getByRole('heading', { name: 'Conflicting evidence' })).toBeTruthy()
  })
})

describe('answer rendering and provenance', () => {
  it('keeps source pages visible and expands the associated passage on demand', async () => {
    const result = fixture()
    result.citations[0].quotes = ['A passage on the cited page.']
    const { client } = liveWith(() => json(result))
    render(<App client={client} />)
    submit()
    const summary = await screen.findByText('View cited text')
    const details = summary.closest('details')!
    expect(details.open).toBe(false)
    expect(details.contains(screen.getByText('Physical PDF pages'))).toBe(false)
    fireEvent.click(summary)
    expect(details.open).toBe(true)
    expect(within(details).getByText(/A passage on the cited page/)).toBeTruthy()
  })

  it('associates every returned ID with its own document and renders warnings and physical pages', async () => {
    const { client } = liveWith(() => json(mockAnswers.conflict))
    render(<App client={client} />)
    submit()
    await screen.findByRole('heading', { name: 'Conflicting evidence' })
    const link = screen.getByRole('link', { name: 'Go to source S2' })
    expect(link.getAttribute('href')).toBe('#citation-S2')
    const card = document.getElementById('citation-S2')!
    expect(within(card).getByText('Practice Room Hours Notice (demo)')).toBeTruthy()
    expect(within(card).getByText('Physical PDF pages')).toBeTruthy()
    expect(within(card).getByText('1')).toBeTruthy()
    expect(within(card).getByText('Synthetic document for interface demonstration.')).toBeTruthy()
    expect(screen.getByText('The hours notice has no recorded version or effective date.')).toBeTruthy()
  })

  it.each([
    ['insufficient_evidence', 'Insufficient evidence'], ['needs_clarification', 'Clarification needed'],
  ] as const)('renders %s as a complete semantic outcome without sources', async (status, heading) => {
    const { client } = liveWith(() => json({ ...mockAnswers.abstention, status }))
    render(<App client={client} />)
    submit()
    await screen.findByRole('heading', { name: heading })
    expect(screen.queryByRole('heading', { name: /Cited sources/ })).toBeNull()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('uses text nodes for untrusted content and opens only approved official URLs', async () => {
    const result = structuredClone(mockAnswers.conflict)
    result.answer = '<img src=x onerror=alert(1)> [S1]. **Plain text** [S2].'
    result.citations[0].source_url = 'javascript:alert(1)'
    result.citations[1].source_url = 'https://old.iiitdm.ac.in/test-only.pdf'
    const { client } = liveWith(() => json(result))
    const { container } = render(<App client={client} />)
    submit()
    await screen.findByText(/<img src=x/)
    expect(container.querySelector('img')).toBeNull()
    const external = screen.getByRole('link', { name: /Open official source/ })
    expect(external.getAttribute('href')).toBe('https://old.iiitdm.ac.in/test-only.pdf')
    expect(external.getAttribute('rel')).toBe('noopener noreferrer')
    expect(screen.getAllByRole('link')).toHaveLength(3)
  })
})

describe('error states and mode isolation', () => {
  it.each([
    [422, { detail: [{ msg: 'example', input: 'do not print' }] }, 'Check the question'],
    [413, { detail: 'Request body is too large.' }, 'Request too large'],
    [429, { detail: 'Staging request limit exceeded.' }, 'Too many requests'],
    [503, { detail: 'Staging API is busy.' }, 'Service busy'],
    [502, { detail: 'Staging API is unavailable.' }, 'Service unavailable'],
    [504, { detail: 'Staging API timed out.' }, 'Service timed out'],
    [503, { detail: 'Retrieval dependencies are unavailable.' }, 'Retrieval unavailable'],
    [503, { detail: 'unavailable' }, 'Service unavailable'],
    [503, { detail: { code: 'provider_unavailable', message: 'internal provider detail' } }, 'Answer generation failed'],
    [502, { detail: { code: 'invalid_model_output', message: 'internal provider detail' } }, 'Answer generation failed'],
    [504, { detail: { code: 'provider_timeout', message: 'internal provider detail' } }, 'Service timed out'],
    [429, { detail: { code: 'provider_rate_limit', message: 'internal provider detail' } }, 'Too many requests'],
    [502, { detail: { code: 'quote_not_in_chunk', message: 'internal provider detail' } }, 'Answer withheld'],
    [502, { detail: { code: 'provider_request', message: 'internal provider detail' } }, 'Request declined'],
  ])('renders HTTP %d safely without retrying', async (status, body, heading) => {
    const { client, fetcher } = liveWith(() => json(body, status))
    render(<App client={client} />)
    submit()
    const error = await screen.findByRole('alert')
    expect(error.textContent).toContain(heading)
    expect(error.textContent).not.toMatch(/do not print|internal provider detail/)
    expect(screen.queryByText('Insufficient evidence')).toBeNull()
    expect(fetcher.mock.calls.filter(([url]) => url === '/api/answer')).toHaveLength(1)
  })

  it.each([
    ['network', 'Network connection failed'], ['timeout', 'Request timed out'], ['malformed', 'Unexpected server response'],
  ] as const)('shows %s without a semantic answer', async (kind: Failure, label) => {
    const answer = vi.fn().mockRejectedValue(new ApiError(kind))
    render(<App client={{ mode: 'live', answer, availability: async () => 'available' }} />)
    submit()
    expect((await screen.findByRole('alert')).textContent).toContain(label)
    expect(screen.queryByRole('heading', { name: 'Insufficient evidence' })).toBeNull()
  })

  it('distinguishes healthy FastAPI with unavailable PostgreSQL or pgvector', async () => {
    const fetcher = vi.fn<typeof fetch>(async (url) => String(url).endsWith('/health')
      ? json({ status: 'ok' }) : json({ status: 'not_ready' }, 503))
    render(<App client={createLiveClient({ fetcher })} />)
    await screen.findByText('Database or pgvector unavailable')
    expect(fetcher.mock.calls.map(([url]) => url)).toEqual(['/api/health', '/api/ready'])
  })

  it('separates mock and live clients with no fallback or network traffic from mock mode', async () => {
    const fetcher = vi.fn().mockRejectedValue(new TypeError('offline'))
    vi.stubGlobal('fetch', fetcher)
    const app = render(<App client={configureClient('mock')} />)
    expect(screen.getByText('Mock mode')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Answer with sources' }))
    expect((screen.getByLabelText('Ask a question') as HTMLTextAreaElement).value).toBe(demoQuestions.answer)
    fireEvent.click(screen.getByRole('button', { name: 'Ask IIITDM' }))
    await screen.findByRole('heading', { name: 'Answer' })
    expect(fetcher).not.toHaveBeenCalled()
    app.unmount()
    render(<App client={configureClient('live', '/backend')} />)
    await screen.findByText('Backend unavailable')
    submit(demoQuestions.answer)
    expect((await screen.findByRole('alert')).textContent).toContain('Network connection failed')
    expect(fetcher.mock.calls.map(([url]) => url)).toEqual(['/backend/health', '/backend/ready', '/backend/answer'])
    expect(screen.queryByText('Mock mode')).toBeNull()
  })
})
