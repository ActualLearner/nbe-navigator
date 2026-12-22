import { createBrowserRouter } from 'react-router-dom'
import { ViteReactSSG } from 'vite-react-ssg'
import { routes } from './App.jsx'
import { mount } from './mount.jsx'
// One weight for the whole app, served by us: a page doesn't wait for another host.
import '@fontsource/dm-sans/400.css'
import '@fontsource/dm-sans/400-italic.css'
import '@fontsource/space-grotesk/500.css'
import '@fontsource/dm-mono/400.css'
import './index.css'

const root = typeof document === 'undefined' ? null : document.getElementById('root')

// Hydration needs HTML rendered for exactly this URL. Pages were prerendered
// without a query string, and index.html empties a root that belongs to
// another path (see vercel.json's rewrites).
const mountFresh = root && (!root.hasChildNodes() || window.location.search !== '')

// vite-react-ssg gives every route a loader that fetches a file listing all pages
// before the first click does anything. Pages here load what they need themselves.
const withoutLoaders = list => list.map(route => (
  { ...route, loader: undefined, children: route.children && withoutLoaders(route.children) }
))
const customCreateRouter = (list, options) => createBrowserRouter(withoutLoaders(list), options)

// vite-react-ssg calls the export in Node; in the browser it hydrates.
export const createRoot = mountFresh ? mount(root, routes) : ViteReactSSG({ routes, customCreateRouter })
