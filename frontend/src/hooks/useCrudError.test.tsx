// @vitest-environment happy-dom
import { act, cleanup, renderHook } from '@testing-library/react'
import { afterEach, describe, expect, it } from 'vitest'
import { useCrudError } from './useCrudError'

const format = (message: string) => `failed: ${message}`

function pendingAction() {
  let resolve!: () => void
  let reject!: (error: Error) => void
  const promise = new Promise<void>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { action: () => promise, resolve, reject }
}

function setup() {
  const { result } = renderHook(() => useCrudError(format))
  const start = () => {
    const { action, resolve, reject } = pendingAction()
    let run!: Promise<void>
    act(() => {
      run = result.current.run(action)
    })
    return {
      succeed: () => act(async () => { resolve(); await run }),
      fail: (message: string) => act(async () => { reject(new Error(message)); await run }),
    }
  }
  return { result, start }
}

afterEach(() => {
  cleanup()
})

describe('useCrudError', () => {
  it('keeps a failure when an action started earlier succeeds later', async () => {
    const { result, start } = setup()
    const a = start()
    const b = start()
    await b.fail('b')
    await a.succeed()
    expect(result.current.error).toBe('failed: b')
  })

  it('keeps a failure when an action started later succeeds', async () => {
    const { result, start } = setup()
    const a = start()
    const b = start()
    await a.fail('a')
    await b.succeed()
    expect(result.current.error).toBe('failed: a')
  })

  it('clears a failure when a retry succeeds', async () => {
    const { result, start } = setup()
    await start().fail('a')
    expect(result.current.error).toBe('failed: a')
    await start().succeed()
    expect(result.current.error).toBeNull()
  })

  it('keeps a message set by `fail` while an action was under way', async () => {
    const { result, start } = setup()
    const a = start()
    act(() => result.current.fail('load'))
    await a.succeed()
    expect(result.current.error).toBe('load')
  })

  it('formats a failure with the formatter given to `run`', async () => {
    const { result } = setup()
    await act(() => result.current.run(() => Promise.reject(new Error('x')), (e) => `load: ${e}`))
    expect(result.current.error).toBe('load: x')
  })
})
