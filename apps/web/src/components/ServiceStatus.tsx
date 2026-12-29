import { useEffect, useState } from 'react'
import type { AnswerClient, ServiceAvailability } from '../api/client'

const labels = {
  checking: 'Checking service', available: 'Service ready', backend: 'Backend unavailable',
  database: 'Database or pgvector unavailable', unverified: 'Readiness unverified',
}

export function ServiceStatus({ client }: { client: AnswerClient }) {
  const [status, setStatus] = useState<ServiceAvailability | 'checking'>('checking')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (client.mode === 'mock') return
    const controller = new AbortController()
    void client.availability(controller.signal).then((availability) => {
      if (!controller.signal.aborted) setStatus(availability)
    }).catch(() => {
      if (!controller.signal.aborted) setStatus('unverified')
    })
    return () => controller.abort()
  }, [client, attempt])

  if (client.mode === 'mock') return <div className="service-pill demo"><span className="status-dot" />Mock mode</div>

  return (
    <div className="flex flex-wrap items-center gap-2">
      <span role="status" className={`service-pill ${status}`}><span className="status-dot" />{labels[status]}</span>
      {status !== 'available' && <button className="quiet service-refresh" type="button" disabled={status === 'checking'} onClick={() => {
        setStatus('checking')
        setAttempt((previous) => previous + 1)
      }}>Check again</button>}
    </div>
  )
}
