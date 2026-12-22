import { ViteReactSSG } from 'vite-react-ssg'
import { routes } from './App.jsx'
import { mount } from './mount.jsx'
import './index.css'

const root = typeof document === 'undefined' ? null : document.getElementById('root')

// Hydration needs HTML rendered for exactly this URL. Pages were prerendered
// without a query string, and index.html empties a root that belongs to
// another path (see vercel.json's rewrites).
const mountFresh = root && (!root.hasChildNodes() || window.location.search !== '')

// vite-react-ssg calls the export in Node; in the browser it hydrates.
export const createRoot = mountFresh ? mount(root, routes) : ViteReactSSG({ routes })
