import { useState } from 'react'
import type { AnswerClient } from './api/client'
import type { MetadataFilters } from './api/contracts'
import { demoQuestions } from './api/mock'
import { AnswerPanel } from './components/AnswerPanel'
import { QuestionInput } from './components/QuestionInput'
import { ServiceStatus } from './components/ServiceStatus'
import { StatusMessage } from './components/StatusMessage'
import { useAnswer } from './useAnswer'

const examples = [
  ['Answer with sources', demoQuestions.answer], ['Conflicting sources', demoQuestions.conflict],
  ['Insufficient evidence', demoQuestions.abstention], ['Service outage', demoQuestions.error],
]

export function App({ client }: { client: AnswerClient }) {
  const [draft, setDraft] = useState('')
  const [filters, setFilters] = useState<MetadataFilters>({})
  const { state, submit, stopWaiting } = useAnswer(client)
  const mock = client.mode === 'mock'

  return (
    <>
      <header className="topbar">
        <div className="page-width flex flex-wrap items-center justify-between gap-4 py-4">
          <div className="brand flex items-center gap-3">
            <span className="brand-mark" aria-hidden="true"><i /><i /><i /></span>
            <div><p>Ask <strong>IIITDM</strong></p><span>IIITDM Kancheepuram</span></div>
          </div>
          <ServiceStatus client={client} />
        </div>
      </header>
      <main className="page-width grow pb-12" id="main">
        <section className="hero" aria-labelledby="page-title">
          <h1 id="page-title">Academic knowledge<br className="hidden sm:block" /> assistant<span>.</span></h1>
          <p>Find answers in institute policies, curricula and academic notices. Follow citations back to the documents.</p>
        </section>
        <div className="workspace-grid">
          <QuestionInput draft={draft} onDraft={setDraft} filters={filters} onFilters={setFilters} loading={state.kind === 'loading'} onSubmit={submit} onStop={stopWaiting} />
          {state.kind !== 'idle' && <div className="results">
            {state.kind === 'loading' && <StatusMessage />}
            {state.kind === 'error' && <StatusMessage failure={state.failure} />}
            {state.kind === 'complete' && <AnswerPanel request={state.request} result={state.result} mock={mock} onClearFilters={() => setFilters({})} />}
          </div>}
          <aside className="workspace-aside">
            <section className="development-note" aria-labelledby="development-title">
              <h2 id="development-title">Development preview</h2>
              <p>{mock
                ? 'This preview uses synthetic questions and sources. It never contacts the API or an answer provider.'
                : 'The local corpus has coverage gaps. A cited policy may be historical or apply only to certain programmes or batches.'}</p>
              {mock && <p>The live corpus has known coverage and applicability limits.</p>}
            </section>
            {mock && <section className="demo-scenarios" aria-labelledby="demo-heading">
              <h2 id="demo-heading">Try a demo scenario</h2>
              <ul>{examples.map(([label, question]) => <li key={label}>
                <button type="button" onClick={() => { setDraft(question); document.getElementById('question')?.focus() }}>
                  {label}<span aria-hidden="true">↖</span>
                </button>
              </li>)}</ul>
            </section>}
          </aside>
        </div>
        <div aria-live="polite" aria-atomic="true" className="sr-only">
          {state.kind === 'complete' && (state.result.status === 'answered'
            ? 'Answer available.' : `${state.result.status.replaceAll('_', ' ')}.`)}
        </div>
      </main>
      <footer className="page-width footer"><span>Ask IIITDM</span><p>Single-question assistant · Public academic documents</p></footer>
    </>
  )
}
