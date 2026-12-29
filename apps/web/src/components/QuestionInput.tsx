import { useState, type FormEvent, type RefObject } from 'react'
import type { AnswerRequest } from '../api/contracts'
import { Icon } from './Icon'

const MAX_LENGTH = 8192

export function QuestionInput({ draft, onDraft, input, loading, onSubmit, onStop }: {
  draft: string
  onDraft(value: string): void
  input: RefObject<HTMLTextAreaElement | null>
  loading: boolean
  onSubmit(request: AnswerRequest): void
  onStop(): void
}) {
  const [attempted, setAttempted] = useState(false)
  const query = draft.trim()
  const invalid = attempted && (!query || query.length > MAX_LENGTH)

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (loading) return
    if (!query || query.length > MAX_LENGTH) {
      setAttempted(true)
      input.current?.focus()
      return
    }
    setAttempted(false)
    onSubmit({ query, filters: {} })
  }

  return (
    <form onSubmit={submit} className="composer" autoComplete="off" noValidate>
      <label htmlFor="question" className="sr-only">Ask a question</label>
      <textarea id="question" ref={input} required readOnly={loading} maxLength={MAX_LENGTH} rows={2} value={draft}
        aria-invalid={invalid} aria-describedby={invalid ? 'question-error' : 'question-help'}
        placeholder="Ask about courses, academic rules or semester dates…"
        onKeyDown={(event) => {
          if (event.key === 'Enter' && (event.ctrlKey || event.metaKey) && !event.nativeEvent.isComposing) {
            event.preventDefault()
            event.currentTarget.form?.requestSubmit()
          }
        }}
        onChange={(event) => { onDraft(event.target.value); setAttempted(false) }} />
      <div className="row composer-actions">
        {invalid
          ? <p id="question-error" role="alert">Enter a question of up to 8,192 characters.</p>
          : <p id="question-help">Include your batch or term if relevant.</p>}
        <div className="buttons">
          {loading && <button type="button" className="quiet" onClick={onStop}
            title="The server may continue processing the request">Stop waiting</button>}
          <button type="submit" className="primary" disabled={loading} aria-keyshortcuts="Control+Enter Meta+Enter"
            title="Submit with Ctrl + Enter or ⌘ + Enter">
            {loading ? 'Waiting for answer…' : 'Ask IIITDM'}<Icon name="arrow" size={18} />
          </button>
        </div>
      </div>
    </form>
  )
}
