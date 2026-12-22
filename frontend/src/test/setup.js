import '@testing-library/jest-dom/vitest'
import { configure } from '@testing-library/react'

// Opening a drawer imports its code. On a busy machine that takes over a second.
configure({ asyncUtilTimeout: 5000 })
