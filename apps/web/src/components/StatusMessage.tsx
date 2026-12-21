import type { Failure } from '../api/client'

const failures: Record<Failure, [string, string]> = {
  validation: ['Check the question or filters', 'The server rejected the request. Check the selected labels and try a shorter question.'],
  request_too_large: ['Request too large', 'Shorten the question before submitting it again.'],
  rate_limited: ['Too many requests', 'Wait briefly before submitting another question.'],
  busy: ['Service busy', 'The assistant is handling other requests. Wait briefly before submitting again.'],
  backend: ['Service unavailable', 'The request could not be processed by the assistant service.'],
  retrieval: ['Retrieval unavailable', 'The server could not access the corpus snapshot, database or local embedding model.'],
  generation: ['Answer generation failed', 'The generation service could not return a validated answer.'],
  network: ['Network connection failed', 'Your browser could not complete the request to the assistant.'],
  timeout: ['Request timed out', 'The browser stopped waiting for the response. The server may still be processing it.'],
  server_timeout: ['Service timed out', 'The service reached its time limit. It may still be processing the request.'],
  malformed: ['Unexpected server response', 'The response could not be verified against the answer format.'],
}

export function StatusMessage({ failure }: { failure?: Failure }) {
  if (failure) {
    const [title, description] = failures[failure]
    return <section role="alert" className="panel outcome outcome-error"><h2>{title}</h2><p>{description}</p></section>
  }
  return (
    <div role="status" className="panel outcome flex items-center gap-3">
      <span className="spinner" aria-hidden="true" /> <span>Waiting for a complete response…</span>
    </div>
  )
}
