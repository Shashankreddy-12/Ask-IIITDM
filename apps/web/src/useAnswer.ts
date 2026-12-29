import { useEffect, useRef, useState } from 'react'
import { ApiError, type AnswerClient, type Failure } from './api/client'
import type { AnswerRequest, AnswerResult } from './api/contracts'

type AnswerState = { kind: 'idle' } |
  { kind: 'loading'; request: AnswerRequest } |
  { kind: 'error'; request: AnswerRequest; failure: Failure } |
  { kind: 'complete'; request: AnswerRequest; result: AnswerResult }

export function useAnswer(client: AnswerClient) {
  const active = useRef<AbortController | null>(null)
  const [state, setState] = useState<AnswerState>({ kind: 'idle' })

  useEffect(() => () => {
    const controller = active.current
    active.current = null
    controller?.abort()
  }, [client])

  async function submit(request: AnswerRequest) {
    if (active.current) return
    const controller = new AbortController()
    active.current = controller
    setState({ kind: 'loading', request })
    try {
      const result = await client.answer(request, controller.signal)
      if (active.current === controller) setState({ kind: 'complete', request, result })
    } catch (error) {
      if (active.current === controller) {
        setState({ kind: 'error', request, failure: error instanceof ApiError ? error.kind : 'network' })
      }
    } finally {
      if (active.current === controller) active.current = null
    }
  }

  function stopWaiting() {
    const controller = active.current
    if (!controller) return
    active.current = null
    controller.abort()
    setState({ kind: 'idle' })
  }

  function reset() {
    if (!active.current) setState({ kind: 'idle' })
  }

  return { state, submit, stopWaiting, reset }
}
