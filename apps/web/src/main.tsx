import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import { configureClient } from './api/config'
import '@fontsource-variable/public-sans'
import './styles.css'

const root = createRoot(document.getElementById('root')!)

try {
  const client = configureClient(import.meta.env.VITE_ASK_MODE, import.meta.env.VITE_ASK_API_BASE)
  root.render(<StrictMode><App client={client} /></StrictMode>)
} catch {
  root.render(<main className="page-width py-10"><h1 className="text-2xl font-semibold">Assistant configuration error</h1>
    <p className="mt-2" role="alert">Check the application mode and API path before starting the assistant.</p></main>)
}
