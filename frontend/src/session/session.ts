import { createClient } from '../api/client'
import type { Scope } from '../api/client'

export async function validateSession(token: string, scope: Scope, signal: AbortSignal) {
  const probe = createClient(token)
  if (scope === 'audit') await probe.audit('0', signal, 1)
  else await probe.alerts('0', false, signal, 1)
}
