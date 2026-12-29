import { useEffect, useRef, useState } from 'react'
import type { AnswerClient } from './api/client'
import { demoQuestions } from './api/mock'
import { AnswerPanel } from './components/AnswerPanel'
import { Icon } from './components/Icon'
import { QuestionInput } from './components/QuestionInput'
import { ServiceStatus } from './components/ServiceStatus'
import { StatusMessage } from './components/StatusMessage'
import { useAnswer } from './useAnswer'

const demos = [
  ['book', 'Answer with sources', demoQuestions.answer],
  ['calendar', 'Conflicting sources', demoQuestions.conflict],
  ['paper', 'Insufficient evidence', demoQuestions.abstention],
  ['error', 'Service outage', demoQuestions.error],
] as const

const examples = [
  ['calendar', 'When do end semester exams begin for Jan-May 2026?'],
  ['book', 'How many credits is Operating Systems in the 2025 CSE curriculum?'],
  ['paper', 'How many NPTEL credits can I transfer under the 2025 FAQ?'],
] as const

function About({ mock }: { mock: boolean }) {
  const dialog = useRef<HTMLDialogElement>(null)
  return <>
    <button className="about-link" type="button" onClick={() => dialog.current?.showModal()}>
      <Icon name="info" size={17} /> About
    </button>
    <dialog ref={dialog} aria-labelledby="about-title">
      <div className="row">
        <h2 id="about-title">About Ask IIITDM</h2>
        <button type="button" aria-label="Close" onClick={() => dialog.current?.close()}><Icon name="close" /></button>
      </div>
      {mock ? <p>This demo uses synthetic examples. No questions are sent to the API.</p> : <>
        <p>This student project searches 24 IIITDM Kancheepuram PDFs covering academic calendars, curricula, notices and regulations.</p>
        <p>Each question stands alone. Include your programme, batch or semester when it matters. For a clarification, edit your original question.</p>
        <p>Questions and relevant passages may be sent to Groq. Leave out your name, roll number and other personal details.</p>
        <p>Coverage is limited. Check the cited PDF and confirm important decisions with Academic Affairs.</p>
      </>}
    </dialog>
  </>
}

export function App({ client }: { client: AnswerClient }) {
  const [draft, setDraft] = useState('')
  const { state, submit, stopWaiting, reset } = useAnswer(client)
  const mock = client.mode === 'mock'
  const input = useRef<HTMLTextAreaElement>(null)
  const response = useRef<HTMLDivElement>(null)
  const focusDraft = useRef(false)
  const complete = state.kind === 'complete'

  useEffect(() => {
    if (complete) {
      response.current?.focus({ preventScroll: true })
      document.documentElement.scrollTop = 0
    }
    if (state.kind === 'idle' && focusDraft.current) {
      input.current?.focus({ preventScroll: true })
      document.documentElement.scrollTop = 0
      focusDraft.current = false
    }
  }, [state.kind, complete])

  function compose(value: string) {
    setDraft(value)
    focusDraft.current = true
    reset()
  }

  return (
    <>
      <header className="topbar">
        <div className="shell row">
          <div className="brand">
            <svg aria-hidden="true" width="37" height="36" viewBox="0 0 38 36" fill="currentColor">
              <path d="M1 6l8 3v19l9 4v3L1 29zm36 0-8 3v19l-9 4v3l17-6z" />
              <path d="M11 1l7 4v24l-7-4zm16 0-7 4v24l7-4z" />
            </svg>
            <span>Ask IIITDM</span>
          </div>
          <div className="tools"><ServiceStatus client={client} /><About mock={mock} /></div>
        </div>
      </header>
      <main className="page-width grow" id="main">
        {complete ? (
          <div className="result" ref={response} tabIndex={-1} aria-label="Question and response" role="region">
            <div className="row result-actions">
              <button type="button" className="quiet" onClick={() => compose(state.request.query)}>
                <Icon name="edit" size={16} /> Edit question
              </button>
              <button type="button" className="primary" onClick={() => compose('')}>
                <Icon name="plus" size={17} /> New question
              </button>
            </div>
            <AnswerPanel request={state.request} result={state.result} mock={mock} />
          </div>
        ) : (
          <>
            <section className="hero" aria-labelledby="page-title">
              <div className="campus" aria-hidden="true" />
              <div className="intro">
                <p className="eyebrow">IIITDM Kancheepuram</p>
                <h1 id="page-title">What would you<br /> like to know?</h1>
              </div>
            </section>
            <QuestionInput draft={draft} onDraft={setDraft} input={input} loading={state.kind === 'loading'}
              onSubmit={submit} onStop={stopWaiting} />
            {state.kind === 'loading' && <StatusMessage />}
            {state.kind === 'error' && <StatusMessage failure={state.failure} />}
            {state.kind === 'idle' && <section className="suggestions" aria-labelledby="examples-title">
              <h2 id="examples-title">{mock ? 'Try a demo scenario' : 'Try a question'}</h2>
              <ul>{(mock ? demos : examples).map(([icon, label, question]) => <li key={label}>
                <button type="button" onClick={() => {
                  setDraft(question ?? label)
                  input.current?.focus()
                }}>
                  <Icon name={icon} /><span>{label}</span><Icon name="fill" size={17} />
                </button>
              </li>)}</ul>
            </section>}
          </>
        )}
        <div aria-live="polite" aria-atomic="true" className="sr-only">
          {complete && (state.result.status === 'answered'
            ? 'Answer available.' : `${state.result.status.replaceAll('_', ' ')}.`)}
        </div>
      </main>
      <footer className="shell footer">
        {mock ? 'Synthetic demo · No requests leave this page.' :
          'Answers may be incomplete. Check the cited documents before making academic decisions.'}
      </footer>
    </>
  )
}
