import type { Failure } from '../api/client'

const failures: Record<Failure, [string, string]> = {
  validation: ['Check the question', 'Try a shorter question and include the programme or term if relevant.'],
  request_too_large: ['Request too large', 'Shorten the question before submitting it again.'],
  rate_limited: ['Too many requests', 'The request limit has been reached. Please try again later.'],
  daily_limit: ['Daily AI limit reached', 'The demo has used its 24-hour AI allowance. You can still look up courses by programme, year and semester.'],
  minute_limit: ['AI requests paused', 'Wait a minute before asking again. Course lookups are still available.'],
  generation_format: ['Incomplete model response', 'The model returned an unusable answer. Please try again later or ask one part at a time.'],
  busy: ['Service busy', 'The assistant is handling other requests. Wait briefly before submitting again.'],
  backend: ['Service unavailable', 'The request could not be processed by the assistant service.'],
  retrieval: ['Retrieval unavailable', 'The document search is temporarily unavailable. Please try again later.'],
  generation: ['Answer generation failed', 'No verified answer was available. Try a shorter question or try again later.'],
  verification: ['Answer withheld', 'The draft failed a source check. Try asking for one rule at a time and include your batch or term.'],
  provider_request: ['Request declined', 'The model service rejected the request. Try one question at a time.'],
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
