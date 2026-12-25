import type { Citation } from '../api/contracts'

// Allow the official hosts used by the frozen corpus. Keep the full returned URL.
const officialHosts = new Set(['old.iiitdm.ac.in', 'www.old.iiitdm.ac.in'])

export function officialSourceUrl(raw: string): string | undefined {
  if (!/^https:\/\//i.test(raw) || /[\s\\]/.test(raw)) return undefined
  try {
    const url = new URL(raw)
    if (url.protocol === 'https:' && officialHosts.has(url.hostname) && !url.username && !url.password && !url.port) return url.href
  } catch {
    return undefined
  }
}

export function CitationCard({ citation, mock }: { citation: Citation; mock: boolean }) {
  const url = mock ? undefined : officialSourceUrl(citation.source_url)
  const metadata = [
    ['Version', citation.version_label ?? 'Unspecified'],
    ['Programme', citation.programme ?? 'Unspecified'],
    ['Applicable batches', citation.applicable_batches?.length ? citation.applicable_batches.join(' · ') : 'Unspecified'],
    ['Physical PDF pages', citation.pages.join(', ')],
    ['Curriculum year', citation.curriculum_year], ['Academic term', citation.academic_term],
    ['Effective from', citation.effective_from], ['Effective to', citation.effective_to],
  ]

  return (
    <article className="citation-card" id={`citation-${citation.evidence_id}`} tabIndex={-1}>
      <div className="flex items-start gap-3">
        <span className="citation-tag shrink-0">{citation.evidence_id}</span>
        <h4 className="text-sm font-semibold leading-snug">{citation.title}</h4>
      </div>
      <dl className="citation-metadata">
        {metadata.filter(([, value]) => value !== null).map(([label, value]) => (
          <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
        ))}
      </dl>
      {citation.quotes && citation.quotes.length > 0 && (
        <div className="mt-3 space-y-2 border-l-2 border-current/20 pl-3 text-xs leading-relaxed text-muted" aria-label="Supporting quotes">
          {citation.quotes.map((quote, index) => <blockquote key={index}>“{quote}”</blockquote>)}
        </div>
      )}
      {citation.warnings.length > 0 && <ul className="source-notes" aria-label="Source warnings">
        {citation.warnings.map((warning, index) => <li key={index}>{warning}</li>)}
      </ul>}
      {url && <a className="source-link" href={url} target="_blank" rel="noopener noreferrer" aria-label={`Open official source for ${citation.title} (new tab)`}>
        Open official source <span aria-hidden="true">↗</span>
      </a>}
      {!url && !mock && <p className="mt-3 text-xs text-muted">Official source link unavailable.</p>}
    </article>
  )
}
