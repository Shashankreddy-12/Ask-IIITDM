import { ApiError, type AnswerClient } from './client'
import type { AnswerResult, Citation } from './contracts'

export const demoQuestions = {
  answer: 'How do I reserve a practice room in the demo?',
  conflict: 'When does the demo practice room close?',
  abstention: 'Can demo visitors reserve a practice room?',
  error: 'Demonstrate a service outage',
}

const handbook: Citation = {
  evidence_id: 'S1', document_id: 'demo-handbook', document_hash: 'a'.repeat(64),
  title: 'Practice Room Handbook (demo)', source_url: 'https://example.invalid/demo-handbook.pdf',
  chunk_id: 'b'.repeat(64), pages: [4], sources: [{ page: 4, segment: 0, start: 0, end: 76 }],
  programme: null, applicable_batches: null, version_label: 'Demo revision A', curriculum_year: null,
  academic_term: null, effective_from: null, effective_to: null,
  warnings: ['Synthetic document for interface demonstration.'], limitation_ids: [],
}

const notice: Citation = {
  ...handbook,
  evidence_id: 'S2', document_id: 'demo-notice', document_hash: 'c'.repeat(64),
  title: 'Practice Room Hours Notice (demo)', source_url: 'https://example.invalid/demo-notice.pdf',
  chunk_id: 'd'.repeat(64), pages: [1], sources: [{ page: 1, segment: 0, start: 0, end: 64 }],
  version_label: null,
}

const metadata = {
  snapshot_id: 'e'.repeat(64), embedding_configuration_id: 'f'.repeat(64), strategy: 'fixed',
  provider: 'synthetic', model: 'synthetic', returned_model: null,
  generation_settings: { reasoning_effort: 'low', temperature: 0, max_completion_tokens: 1024 },
  generation_attempts: 0, prompt_version: 'synthetic', estimated_input_tokens: 0, context_budget_tokens: 6500,
  retrieval_ms: 0, generation_ms: null, total_ms: 0, usage: null,
} as const

export const mockAnswers = {
  answer: {
    ...metadata, status: 'answered', retrieved_count: 1, admitted_count: 1,
    answer: 'The demo handbook says to reserve a practice room at the reception desk one day in advance [S1]. Bring your reservation confirmation when you arrive [S1].',
    citations: [handbook], qualifications: [],
  },
  conflict: {
    ...metadata, status: 'conflicting_evidence', retrieved_count: 2, admitted_count: 2,
    answer: 'The demo handbook lists a closing time of 6 p.m. [S1]. The demo hours notice lists 8 p.m. [S2]. The supplied records do not establish which hours apply.',
    citations: [handbook, notice],
    qualifications: [{ id: 'demo-unclear-version', detail: 'The hours notice has no recorded version or effective date.' }],
  },
  abstention: {
    ...metadata, status: 'insufficient_evidence', retrieved_count: 0, admitted_count: 0,
    answer: 'The available demo evidence does not establish an answer for this question and scope.',
    citations: [], qualifications: [],
  },
} satisfies Record<string, AnswerResult>

export const mockClient: AnswerClient = {
  mode: 'mock',
  async availability(signal) {
    signal.throwIfAborted()
    return 'available'
  },
  async answer(request, signal) {
    signal.throwIfAborted()
    if (request.query === demoQuestions.error) throw new ApiError('backend')
    if (Object.keys(request.filters).length > 0) return mockAnswers.abstention
    if (request.query === demoQuestions.answer) return mockAnswers.answer
    if (request.query === demoQuestions.conflict) return mockAnswers.conflict
    return mockAnswers.abstention
  },
}
