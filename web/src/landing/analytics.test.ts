import { describe, expect, it } from 'vitest'
import { shouldCount } from './analytics'

describe('shouldCount', () => {
  it('counts a production build on the real host', () => {
    expect(shouldCount(true, 'examsmith.app')).toBe(true)
  })
  it('never counts a dev build', () => {
    expect(shouldCount(false, 'examsmith.app')).toBe(false)
  })
  it('never counts a local preview or e2e run', () => {
    for (const host of ['localhost', '127.0.0.1', '[::1]', '0.0.0.0']) {
      expect(shouldCount(true, host)).toBe(false)
    }
  })
})
