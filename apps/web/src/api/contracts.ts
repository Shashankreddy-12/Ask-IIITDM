// Wire types from answering/contracts.py, retrieval/service.py and preprocessing/models.py.
export interface MetadataFilters {
  programme?: string
  cohort?: string
  curriculum_year?: number
  academic_term?: string
  version_label?: string
}

export interface AnswerRequest {
  query: string
  filters: MetadataFilters
}

export type AnswerStatus = 'answered' | 'insufficient_evidence' | 'conflicting_evidence' | 'needs_clarification'
export type AnswerDisposition = 'answer' | 'clarify' | 'out_of_scope' | 'not_found' | 'conflict'

interface SourceSpan {
  page: number
  segment: number
  start: number
  end: number
}

export interface Citation {
  evidence_id: string
  document_id: string
  document_hash: string
  title: string
  source_url: string
  chunk_id: string
  pages: number[]
  sources: SourceSpan[]
  programme: string | null
  applicable_batches: string[] | null
  version_label: string | null
  curriculum_year: number | null
  academic_term: string | null
  effective_from: string | null
  effective_to: string | null
  warnings: string[]
  limitation_ids: string[]
  quotes?: string[]
}

interface Qualification {
  id: string
  detail: string
}

export interface AnswerResult {
  status: AnswerStatus
  disposition?: AnswerDisposition | null
  answer: string
  citations: Citation[]
  qualifications: Qualification[]
  snapshot_id: string
  embedding_configuration_id: string
  strategy: 'fixed' | 'structured'
  provider: string
  model: string
  returned_model: string | null
  generation_settings: { reasoning_effort: 'low'; temperature: 0; max_completion_tokens: number }
  generation_attempts: number
  prompt_version: string
  retrieved_count: number
  admitted_count: number
  estimated_input_tokens: number
  context_budget_tokens: number
  retrieval_ms: number
  generation_ms: number | null
  total_ms: number
  usage: {
    prompt_tokens: number | null
    completion_tokens: number | null
    total_tokens: number | null
    reasoning_tokens: number | null
  } | null
}

export const inlineCitation = /\[(S[1-9][0-9]*)\]/g

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

const string = (value: unknown): value is string => typeof value === 'string'
const integer = (value: unknown): value is number => typeof value === 'number' && Number.isSafeInteger(value)
const finite = (value: unknown): value is number => typeof value === 'number' && Number.isFinite(value)
const digest = (value: unknown) => string(value) && /^[a-f0-9]{64}$/.test(value)
const nullableString = (value: unknown) => value === null || string(value)
const nullableInteger = (value: unknown) => value === null || integer(value)
const strings = (value: unknown): value is string[] => Array.isArray(value) && value.every(string)
const page = (value: unknown) => integer(value) && value >= 1

function isSpan(value: unknown): value is SourceSpan {
  return isRecord(value) && page(value.page) && integer(value.segment) && value.segment >= 0 &&
    integer(value.start) && value.start >= 0 && integer(value.end) && value.end > value.start
}

function isCitation(value: unknown): value is Citation {
  if (!isRecord(value)) return false
  const { pages, sources } = value
  return string(value.evidence_id) && /^S[1-9][0-9]*$/.test(value.evidence_id) &&
    string(value.document_id) && digest(value.document_hash) && digest(value.chunk_id) &&
    string(value.title) && value.title.trim().length > 0 && string(value.source_url) &&
    Array.isArray(pages) && pages.length > 0 && pages.every(page) &&
    Array.isArray(sources) && sources.length > 0 && sources.every(isSpan) &&
    sources.every((span) => pages.includes(span.page)) && pages.every((p) => sources.some((span) => span.page === p)) &&
    (value.applicable_batches === null || strings(value.applicable_batches)) && nullableInteger(value.curriculum_year) &&
    [value.programme, value.version_label, value.academic_term, value.effective_from, value.effective_to].every(nullableString) &&
    strings(value.warnings) && strings(value.limitation_ids) &&
    (value.quotes === undefined || strings(value.quotes))
}

function isGenerationSettings(value: unknown) {
  return isRecord(value) && value.reasoning_effort === 'low' && value.temperature === 0 &&
    integer(value.max_completion_tokens) && value.max_completion_tokens >= 1 && value.max_completion_tokens <= 1024
}

function isUsage(value: unknown) {
  return value === null || (isRecord(value) &&
    [value.prompt_tokens, value.completion_tokens, value.total_tokens, value.reasoning_tokens].every(nullableInteger))
}

export function isAnswerResult(value: unknown): value is AnswerResult {
  if (!isRecord(value)) return false
  const { status, answer, citations, qualifications: notes } = value
  if (status !== 'answered' && status !== 'conflicting_evidence' &&
      status !== 'insufficient_evidence' && status !== 'needs_clarification') return false
  if (value.disposition !== undefined && value.disposition !== null &&
      value.disposition !== 'answer' && value.disposition !== 'clarify' &&
      value.disposition !== 'out_of_scope' && value.disposition !== 'not_found' &&
      value.disposition !== 'conflict') return false
  if (!string(answer) || !answer.trim() || !Array.isArray(citations) || !citations.every(isCitation)) return false

  const inlineIds = [...new Set(Array.from(answer.matchAll(inlineCitation), (match) => match[1]))]
  if (inlineIds.length !== citations.length || citations.some((citation, index) => citation.evidence_id !== inlineIds[index])) return false
  if (status === 'answered' && citations.length === 0) return false

  return Array.isArray(notes) && notes.every((note) => isRecord(note) && string(note.id) && string(note.detail)) &&
    digest(value.snapshot_id) && digest(value.embedding_configuration_id) &&
    (value.strategy === 'fixed' || value.strategy === 'structured') &&
    string(value.provider) && string(value.model) && nullableString(value.returned_model) &&
    isGenerationSettings(value.generation_settings) && isUsage(value.usage) && string(value.prompt_version) &&
    [value.generation_attempts, value.retrieved_count, value.admitted_count,
      value.estimated_input_tokens, value.context_budget_tokens].every(integer) &&
    finite(value.retrieval_ms) && finite(value.total_ms) && (value.generation_ms === null || finite(value.generation_ms))
}
