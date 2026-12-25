import type { MetadataFilters } from '../api/contracts'

// Literal values from the frozen manifest. Blank fields omit that predicate.
const programmes = [
  'B.Tech', 'B.Tech in Computer Science and Engineering',
  'B.Tech in Computer Science and Engineering with Major in Artificial Intelligence',
  'B.Tech in Computer Science and Engineering with specialization in Artificial Intelligence',
  'B.Tech in Design Engineering', 'B.Tech in Electronics and Communication Engineering',
  'B.Tech in Engineering Physics', 'B.Tech in Mechanical Engineering',
  'B.Tech in Smart Manufacturing', 'Dual Degree',
]

const fields = [
  { name: 'programme', label: 'Programme', any: 'All programmes', options: programmes },
  { name: 'cohort', label: 'Admitted batch', any: 'All batches', options: [
    'UG/DD 2026', 'All UG, DD and PG batches', 'All UG, DD and PG batches except UG/DD 2026',
  ] },
  { name: 'academic_term', label: 'Academic term', any: 'All terms', options: [
    'Jul-Nov 2026', 'Aug-Dec 2026', 'Jan-May 2026', 'Jul-Nov 2025',
  ] },
  { name: 'curriculum_year', label: 'Curriculum year', any: 'All years', options: ['2020', '2025'] },
  { name: 'version_label', label: 'Source version', any: 'All versions', options: ['2020', '2024', '2025', 'Revised (source filename)'] },
] as const

export function serializeFilters(form: FormData): MetadataFilters {
  const filters: MetadataFilters = {}
  for (const { name } of fields) {
    const value = form.get(name)
    if (typeof value !== 'string' || !value.trim()) continue
    if (name === 'curriculum_year') filters[name] = Number(value)
    else filters[name] = value.trim()
  }
  return filters
}

export function activeFilterEntries(filters: MetadataFilters): Array<[string, string]> {
  const labels: Record<keyof MetadataFilters, string> = {
    programme: 'Programme', cohort: 'Admitted batch', academic_term: 'Academic term',
    curriculum_year: 'Curriculum year', version_label: 'Source version',
  }
  return (Object.keys(labels) as Array<keyof MetadataFilters>)
    .filter((key) => filters[key] !== undefined && String(filters[key]).trim() !== '')
    .map((key) => [labels[key], String(filters[key])])
}

export function ScopeFilters({ filters, onChange }: {
  filters?: MetadataFilters
  onChange?(next: MetadataFilters): void
}) {
  const controlled = filters !== undefined && onChange !== undefined
  const activeCount = controlled ? activeFilterEntries(filters).length : 0

  function update(name: (typeof fields)[number]['name'], raw: string) {
    if (!controlled) return
    const next: MetadataFilters = { ...filters }
    if (!raw.trim()) delete next[name]
    else if (name === 'curriculum_year') next[name] = Number(raw)
    else next[name] = raw.trim()
    onChange(next)
  }

  return (
    <fieldset className="min-w-0">
      <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
        <legend className="text-sm font-semibold">Academic scope <span className="ml-1 font-normal text-muted">Optional</span></legend>
        {controlled && activeCount > 0 && (
          <button type="button" className="quiet text-xs" onClick={() => onChange({})}>Clear all</button>
        )}
      </div>
      <p className="mb-3 text-xs leading-relaxed text-muted" id="scope-help">Filters match recorded labels exactly. Shared and unknown scopes may be excluded. Cleared on page reload.</p>
      <div className="grid gap-3 sm:grid-cols-2">
        {fields.map(({ name, label, any, options }) => (
          <label key={name} className={name === 'programme' ? 'field sm:col-span-2' : 'field'}>
            <span>{label}</span>
            {controlled ? (
              <select name={name} value={filters[name] === undefined ? '' : String(filters[name])}
                onChange={(event) => update(name, event.target.value)} aria-describedby="scope-help">
                <option value="">{any}</option>
                {options.map((option) => <option key={option}>{option}</option>)}
              </select>
            ) : (
              <select name={name} defaultValue="" aria-describedby="scope-help">
                <option value="">{any}</option>
                {options.map((option) => <option key={option}>{option}</option>)}
              </select>
            )}
          </label>
        ))}
      </div>
    </fieldset>
  )
}
