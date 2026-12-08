// Requests for access from the public front page's form, as the site's owners see them
// (`GET` / `DELETE /access-requests`; the API answers 404 to anyone else).

import { fail } from './errors'
import { apiFetch } from './http'

const BASE: string = import.meta.env.VITE_API ?? 'http://localhost:8000'

export type AccessRole = 'teacher' | 'tutor' | 'parent' | 'other'

export interface AccessRequest {
  id: string
  email: string
  role: AccessRole
  first_requested_at: string
  last_requested_at: string
  /** How many times this address has asked. */
  count: number
}

export async function listAccessRequests(): Promise<AccessRequest[]> {
  const res = await apiFetch(`${BASE}/access-requests`)
  if (!res.ok) return fail(res)
  return (await res.json()) as AccessRequest[]
}

export async function deleteAccessRequest(id: string): Promise<void> {
  const res = await apiFetch(`${BASE}/access-requests/${encodeURIComponent(id)}`, { method: 'DELETE' })
  if (!res.ok) return fail(res)
}
