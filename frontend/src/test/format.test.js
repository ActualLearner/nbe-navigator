import { afterEach, expect, test, vi } from 'vitest'

import { formatDay } from '../lib/format'

afterEach(() => vi.unstubAllEnvs())

test.each(['UTC', 'Africa/Addis_Ababa', 'America/Los_Angeles'])('a day is the Ethiopian one in %s', (zone) => {
  vi.stubEnv('TZ', zone)
  expect(formatDay('2026-12-22T21:30:00Z')).toBe('Dec 23, 2026')
  expect(formatDay('2026-12-22T21:30:00Z', { month: 'short', year: 'numeric' })).toBe('Dec 2026')
})

test('a missing or broken date is a dash', () => {
  expect([formatDay(null), formatDay(''), formatDay('soon')]).toEqual(['—', '—', '—'])
})
