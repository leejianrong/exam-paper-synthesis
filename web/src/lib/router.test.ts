import { describe, it, expect } from 'vitest'
import { parseHash } from './router'

describe('parseHash', () => {
  it('routes the list, an editor id, the classic page, settings and the bank', () => {
    expect(parseHash('')).toEqual({ name: 'list' })
    expect(parseHash('#/')).toEqual({ name: 'list' })
    expect(parseHash('#/docs/9af63707-e84d')).toEqual({ name: 'editor', id: '9af63707-e84d' })
    expect(parseHash('#/classic')).toEqual({ name: 'classic' })
    expect(parseHash('#/settings')).toEqual({ name: 'settings' })
    expect(parseHash('#/bank')).toEqual({ name: 'bank' })
    expect(parseHash('#/requests')).toEqual({ name: 'requests' })
  })
  it('falls back to the list for anything else (no path injection)', () => {
    expect(parseHash('#/docs/../../x')).toEqual({ name: 'list' })
    expect(parseHash('#/docs/')).toEqual({ name: 'list' })
    expect(parseHash('#/nope')).toEqual({ name: 'list' })
  })
  it('routes the login page with its error', () => {
    expect(parseHash('#/login?error=denied')).toEqual({ name: 'login', error: 'denied' })
    expect(parseHash('#/login')).toEqual({ name: 'login', error: '' })
  })
})
