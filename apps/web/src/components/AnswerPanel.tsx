import { inlineCitation, type AnswerRequest, type AnswerResult } from '../api/contracts'
import { CitationCard } from './CitationCard'

const headings = {
  answered: 'Answer', conflicting_evidence: 'Conflicting evidence',
  insufficient_evidence: 'Insufficient evidence', needs_clarification: 'Clarification needed',
}

const dispositionHeadings = {
  answer: 'Answer',
  clarify: 'Clarification needed',
  out_of_scope: 'Out of scope',
  not_found: 'Not found in indexed sources',
  conflict: 'Conflicting evidence',
}

function AnswerText({ result }: { result: AnswerResult }) {
  const ids = new Set(result.citations.map((citation) => citation.evidence_id))
  return (
    <div className="answer-text">
      {result.answer.split(/\n\s*\n/).map((paragraph, row) => (
        <p key={row}>{paragraph.split(inlineCitation).map((part, index) => (
          index % 2 === 1 && ids.has(part)
            ? <a className="inline-citation" href={`#citation-${part}`} key={index} aria-label={`Go to source ${part}`}>[{part}]</a>
            : index % 2 === 1 ? `[${part}]` : part
        ))}</p>
      ))}
    </div>
  )
}

export function AnswerPanel({ request, result, mock }: {
  request: AnswerRequest
  result: AnswerResult
  mock: boolean
}) {
  const heading = result.disposition ? dispositionHeadings[result.disposition] : headings[result.status]
  return (
    <section className="panel response-panel" aria-labelledby="response-title">
      <div className="response-main">
        <h1 className="submitted-question">{request.query}</h1>
        <h2 id="response-title" className={`response-title ${result.status}`}>{heading}</h2>
        <AnswerText result={result} />
        {result.qualifications.length > 0 && <aside className="qualifications" aria-label="Answer qualifications">
          <h3 className="text-sm font-semibold">Applicability notes</h3>
          <ul>{result.qualifications.map((item, index) => <li key={`${item.id}-${index}`}>{item.detail}</li>)}</ul>
        </aside>}
      </div>
      {result.citations.length > 0 && <div className="source-panel">
        <h3 className="text-lg font-semibold">Cited sources <span className="source-count">{result.citations.length}</span></h3>
        <p className="mb-4 mt-1 text-xs leading-relaxed text-muted">
          Page numbers count from the start of the PDF.
          {!mock && ' Check the document date and applicable batch.'}
        </p>
        <ul className="grid gap-3">{result.citations.map((citation) => (
          <li key={citation.evidence_id}><CitationCard citation={citation} mock={mock} /></li>
        ))}</ul>
      </div>}
    </section>
  )
}
