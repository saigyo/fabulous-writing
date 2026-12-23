import { getDomains } from '../api/client'
import { sessionGeneration } from '../auth/session'
import { useStore } from '../state/store'

let latestId = 0
let latest: Promise<void> = Promise.resolve()

/** Fetches the domains into the store, for the header and the terminology
 * view. Only the latest request's answer is applied; a superseded call
 * settles with the latest one, so a caller that awaits it sees the list
 * applied or the failure. Domains are per user: an answer from an earlier
 * session is dropped. A failure leaves the list as it is. */
export function refreshDomains(): Promise<void> {
  const gen = sessionGeneration()
  const id = ++latestId
  const request: Promise<void> = getDomains().then(
    (domains) => {
      if (sessionGeneration() !== gen) return
      if (id !== latestId) return latest
      useStore.getState().setDomains(domains)
    },
    (error: unknown) => {
      if (sessionGeneration() !== gen) return
      if (id !== latestId) return latest
      throw error
    },
  )
  latest = request
  return request
}
