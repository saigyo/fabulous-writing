import { beforeEach, describe, expect, it, vi } from 'vitest'
import { useStore } from '../state/store'
import type { Domain } from '../types'

vi.mock('../api/client', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../api/client')>()),
  getDomains: vi.fn(),
  postLogout: vi.fn().mockResolvedValue(undefined),
}))
vi.mock('../documents/documents', () => ({
  invalidateDocumentWork: vi.fn(),
  clearLegacyText: vi.fn(),
}))

import { getDomains } from '../api/client'
import { logout } from '../auth/session'
import { refreshDomains } from './refreshDomains'

const A: Domain = { id: 1, name: 'A', description: '', is_global: false }
const B: Domain = { id: 2, name: 'B', description: '', is_global: false }

const tick = () => new Promise((resolve) => setTimeout(resolve, 0))
let answers: { resolve: (domains: Domain[]) => void; reject: (error: Error) => void }[]

beforeEach(() => {
  vi.clearAllMocks()
  answers = []
  vi.mocked(getDomains).mockImplementation(
    () => new Promise<Domain[]>((resolve, reject) => answers.push({ resolve, reject })),
  )
  useStore.setState({ domains: [], token: 'token' })
})

describe('refreshDomains', () => {
  it('applies only the answer to the latest request', async () => {
    const first = refreshDomains()
    const second = refreshDomains()
    answers[1].resolve([B])
    answers[0].resolve([A])
    await Promise.all([first, second])
    expect(useStore.getState().domains).toEqual([B])
  })

  it('settles an older request with the latest one', async () => {
    let settled = false
    const first = refreshDomains().then(() => {
      settled = true
    })
    const second = refreshDomains()
    answers[0].resolve([A])
    await tick()
    expect(settled).toBe(false)
    answers[1].resolve([B])
    await Promise.all([first, second])
    expect(useStore.getState().domains).toEqual([B])
  })

  it('does not report the failure of an older request', async () => {
    const first = refreshDomains()
    const second = refreshDomains()
    answers[0].reject(new Error('offline'))
    answers[1].resolve([B])
    await expect(Promise.all([first, second])).resolves.toBeDefined()
    expect(useStore.getState().domains).toEqual([B])
  })

  it('rejects and leaves the list alone when the latest request fails', async () => {
    useStore.setState({ domains: [A] })
    const request = refreshDomains()
    answers[0].reject(new Error('offline'))
    await expect(request).rejects.toThrow('offline')
    expect(useStore.getState().domains).toEqual([A])
  })

  it('drops an answer and a failure from an earlier session', async () => {
    const answered = refreshDomains()
    logout()
    answers[0].resolve([A])
    await answered
    expect(useStore.getState().domains).toEqual([])

    const failed = refreshDomains()
    logout()
    answers[1].reject(new Error('offline'))
    await expect(failed).resolves.toBeUndefined()
  })
})
