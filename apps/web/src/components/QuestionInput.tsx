import { useRef, useState, type FormEvent } from 'react'
import type { AnswerRequest, MetadataFilters } from '../api/contracts'
import { ScopeFilters, activeFilterEntries, serializeFilters } from './ScopeFilters'

const MAX_LENGTH = 8192

export function QuestionInput({ draft, onDraft, filters, onFilters, loading, onSubmit, onStop }: {
  draft: string
  onDraft(value: string): void
  filters?: MetadataFilters
  onFilters?(value: MetadataFilters): void
  loading: boolean
  onSubmit(request: AnswerRequest): void
  onStop(): void
}) {
  const [invalid, setInvalid] = useState(false)
  const input = useRef<HTMLTextAreaElement>(null)
  const activeCount = filters ? activeFilterEntries(filters).length : 0

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (loading) return
    const query = draft.trim()
    if (!query || query.length > MAX_LENGTH) {
      setInvalid(true)
      input.current?.focus()
      return
    }
    setInvalid(false)
    onSubmit({ query, filters: filters ? { ...filters } : serializeFilters(new FormData(event.currentTarget)) })
  }

  return (
    <form onSubmit={submit} className="panel p-5 sm:p-7" autoComplete="off" noValidate>
      <label htmlFor="question" className="block text-lg font-semibold">Ask a question</label>
      <p id="question-help" className="mb-3 mt-1 text-sm text-muted">Include the policy, programme or term you’re asking about.</p>
      <textarea id="question" ref={input} required maxLength={MAX_LENGTH} rows={3} value={draft}
        aria-invalid={invalid} aria-describedby={invalid ? 'question-help question-error' : 'question-help'}
        placeholder="What does the academic calendar say about registration?"
        onChange={(event) => { onDraft(event.target.value); setInvalid(false) }} />
      {invalid && <p id="question-error" role="alert" className="mt-2 text-sm text-error">Enter a question of up to 8,192 characters.</p>}
      <details className="scope mt-4">
        <summary>Filter by academic scope{activeCount > 0 ? ` (${activeCount} active)` : ''}</summary>
        <div className="px-3 pb-4 pt-2 sm:px-4"><ScopeFilters filters={filters} onChange={onFilters} /></div>
      </details>
      <div className="mt-5 flex flex-wrap items-center gap-3">
        <button type="submit" className="primary" disabled={loading}>{loading ? 'Waiting for answer…' : 'Ask IIITDM'}<span aria-hidden="true">→</span></button>
        {loading && <button type="button" className="quiet" onClick={onStop} title="The server may continue processing the request">Stop waiting</button>}
      </div>
    </form>
  )
}
