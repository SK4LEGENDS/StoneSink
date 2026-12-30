import '@fontsource-variable/outfit/wght.css'
import './styles.css'
import { createRoot } from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'
import App from './App.jsx'
import { loadPage, loadRest } from './lib/pages.js'

await loadPage(location.pathname)
createRoot(document.getElementById('root')).render(<BrowserRouter><App /></BrowserRouter>)
loadRest()
