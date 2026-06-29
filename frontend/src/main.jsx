import { ViteReactSSG } from 'vite-react-ssg'
import { routes } from './App.jsx'
import './index.css'

// vite-react-ssg drives both static generation (Node) and client hydration.
export const createRoot = ViteReactSSG({ routes })
