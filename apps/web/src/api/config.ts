import { createLiveClient } from './client'
import { mockClient } from './mock'

export function configureClient(mode: string | undefined, base?: string) {
  if (mode === undefined || mode === 'mock') return mockClient
  if (mode === 'live') return createLiveClient({ base })
  throw new Error('VITE_ASK_MODE must be mock or live.')
}
