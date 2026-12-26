// @vitest-environment happy-dom
import { act, cleanup, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { postTermCheck } from '../api/client'
import type { TermCheckResult } from '../types'
import { newTerm, type TermDraft } from './conceptDraft'
import { useTermCheck } from './useTermCheck'

vi.mock('../api/client', () => ({ postTermCheck: vi.fn() }))
const post = vi.mocked(postTermCheck)

const answer = (baseForm: string): TermCheckResult => ({
  recognised: [],
  known: null,
  base_form: baseForm,
  example: null,
  needs_example: false,
  inflections: 'supported',
  compounds: 'supported',
  spellings: 'unsupported',
})
const term = (over: Partial<TermDraft> = {}): TermDraft => ({ ...newTerm('forbidden'), text: 'file', ...over })

function deferred() {
  let resolve!: (r: TermCheckResult) => void
  const promise = new Promise<TermCheckResult>((res) => {
    resolve = res
  })
  return { promise, resolve }
}

beforeEach(() => {
  vi.useFakeTimers()
  post.mockReset()
})
afterEach(() => {
  cleanup()
  vi.useRealTimers()
})

describe('useTermCheck', () => {
  it('makes no call while disabled', async () => {
    renderHook(() => useTermCheck('en', term(), false))
    await act(async () => vi.advanceTimersByTimeAsync(1000))
    expect(post).not.toHaveBeenCalled()
  })

  it('makes no call for a blank text', async () => {
    renderHook(() => useTermCheck('en', term({ text: '  ' }), true))
    await act(async () => vi.advanceTimersByTimeAsync(1000))
    expect(post).not.toHaveBeenCalled()
  })

  it('calls once, 400 ms after the last change', async () => {
    post.mockResolvedValue(answer('file'))
    const { result, rerender } = renderHook(({ t }) => useTermCheck('en', t, true), {
      initialProps: { t: term() },
    })
    await act(async () => vi.advanceTimersByTimeAsync(300))
    rerender({ t: term({ text: 'files' }) })
    await act(async () => vi.advanceTimersByTimeAsync(300))
    expect(post).not.toHaveBeenCalled()
    await act(async () => vi.advanceTimersByTimeAsync(100))
    expect(post).toHaveBeenCalledTimes(1)
    expect(post.mock.calls[0][0]).toMatchObject({ language: 'en', text: 'files', usage_status: 'forbidden' })
    expect(result.current.result).toEqual(answer('file'))
  })

  it.each([
    ['part of speech', { part_of_speech: 'verb' as const }],
    ['example', { context: 'We file it.' }],
    ['usage status', { usage_status: 'deprecated' as const }],
    ['inflection switch', { match_inflections: true }],
    ['compound switch', { match_compounds: true }],
    ['spelling switch', { match_spellings: true }],
  ])('calls again after a change of the %s', async (_name, change) => {
    post.mockResolvedValue(answer('file'))
    const { rerender } = renderHook(({ t }) => useTermCheck('de', t, true), { initialProps: { t: term() } })
    await act(async () => vi.advanceTimersByTimeAsync(400))
    rerender({ t: term(change) })
    await act(async () => vi.advanceTimersByTimeAsync(400))
    expect(post).toHaveBeenCalledTimes(2)
  })

  it('gives null for a failed call', async () => {
    post.mockRejectedValue(new Error('422'))
    const { result } = renderHook(() => useTermCheck('en', term(), true))
    await act(async () => vi.advanceTimersByTimeAsync(400))
    expect(post).toHaveBeenCalledTimes(1)
    expect(result.current.result).toBeNull()
  })

  it('returns only the answer of the latest request when an earlier one arrives late', async () => {
    const first = deferred()
    const second = deferred()
    post.mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise)
    const { result, rerender } = renderHook(({ t }) => useTermCheck('en', t, true), {
      initialProps: { t: term({ text: 'fil' }) },
    })
    await act(async () => vi.advanceTimersByTimeAsync(400))
    rerender({ t: term({ text: 'file' }) })
    await act(async () => vi.advanceTimersByTimeAsync(400))
    expect(post).toHaveBeenCalledTimes(2)
    expect(post.mock.calls[0][1]?.aborted).toBe(true)

    await act(async () => second.resolve(answer('file')))
    await act(async () => first.resolve(answer('fil')))
    expect(result.current.result).toEqual(answer('file'))
  })

  it('keeps the previous answer while the answer to a change is pending', async () => {
    const next = deferred()
    post.mockResolvedValueOnce(answer('fil')).mockReturnValueOnce(next.promise)
    const { result, rerender } = renderHook(({ t }) => useTermCheck('en', t, true), {
      initialProps: { t: term({ text: 'fil' }) },
    })
    await act(async () => vi.advanceTimersByTimeAsync(400))
    expect(result.current.result).toEqual(answer('fil'))
    expect(result.current.current).toBe(true)
    rerender({ t: term({ text: 'file' }) })
    expect(result.current.result).toEqual(answer('fil'))
    expect(result.current.current).toBe(false)
    await act(async () => vi.advanceTimersByTimeAsync(400))
    expect(result.current.result).toEqual(answer('fil'))
    expect(result.current.current).toBe(false)
    await act(async () => next.resolve(answer('file')))
    expect(result.current.result).toEqual(answer('file'))
    expect(result.current.current).toBe(true)
  })

  it('clears the answer when the request for a change fails', async () => {
    post.mockResolvedValueOnce(answer('fil')).mockRejectedValueOnce(new Error('422'))
    const { result, rerender } = renderHook(({ t }) => useTermCheck('en', t, true), {
      initialProps: { t: term({ text: 'fil' }) },
    })
    await act(async () => vi.advanceTimersByTimeAsync(400))
    expect(result.current.result).toEqual(answer('fil'))
    rerender({ t: term({ text: 'file' }) })
    await act(async () => vi.advanceTimersByTimeAsync(400))
    expect(result.current.result).toBeNull()
  })

  it('clears the answer when the hook is disabled and does not bring it back when enabled again', async () => {
    post.mockResolvedValueOnce(answer('file')).mockReturnValueOnce(deferred().promise)
    const { result, rerender } = renderHook(({ on }) => useTermCheck('en', term(), on), {
      initialProps: { on: true },
    })
    await act(async () => vi.advanceTimersByTimeAsync(400))
    expect(result.current.result).toEqual(answer('file'))
    rerender({ on: false })
    expect(result.current.result).toBeNull()
    rerender({ on: true })
    expect(result.current.result).toBeNull()
  })

  it('clears the answer when the text becomes blank', async () => {
    post.mockResolvedValue(answer('file'))
    const { result, rerender } = renderHook(({ t }) => useTermCheck('en', t, true), {
      initialProps: { t: term() },
    })
    await act(async () => vi.advanceTimersByTimeAsync(400))
    rerender({ t: term({ text: ' ' }) })
    expect(result.current.result).toBeNull()
  })

  it.each([
    ['term', { text: 'x'.repeat(201) }],
    ['example sentence', { context: 'x'.repeat(1001) }],
  ])('makes no call while the %s is too long', async (_name, over) => {
    renderHook(() => useTermCheck('en', term(over), true))
    await act(async () => vi.advanceTimersByTimeAsync(1000))
    expect(post).not.toHaveBeenCalled()
  })

  it('drops the last answer when the term becomes too long', async () => {
    post.mockResolvedValue(answer('file'))
    const { result, rerender } = renderHook(({ t }) => useTermCheck('en', t, true), {
      initialProps: { t: term() },
    })
    await act(async () => vi.advanceTimersByTimeAsync(400))
    expect(result.current.result).toEqual(answer('file'))
    rerender({ t: term({ text: 'x'.repeat(201) }) })
    expect(result.current.result).toBeNull()
  })

  it('makes no second call for a re-render with an equal draft', async () => {
    post.mockResolvedValue(answer('file'))
    const { rerender } = renderHook(({ t }) => useTermCheck('en', t, true), { initialProps: { t: term() } })
    await act(async () => vi.advanceTimersByTimeAsync(400))
    rerender({ t: { ...term(), key: 'other' } })
    await act(async () => vi.advanceTimersByTimeAsync(1000))
    expect(post).toHaveBeenCalledTimes(1)
  })

  it('makes no call when unmounted before the timer fires', async () => {
    const { unmount } = renderHook(() => useTermCheck('en', term(), true))
    await act(async () => vi.advanceTimersByTimeAsync(300))
    unmount()
    await act(async () => vi.advanceTimersByTimeAsync(1000))
    expect(post).not.toHaveBeenCalled()
  })

  it('aborts a running request when unmounted', async () => {
    post.mockReturnValue(deferred().promise)
    const { unmount } = renderHook(() => useTermCheck('en', term(), true))
    await act(async () => vi.advanceTimersByTimeAsync(400))
    expect(post.mock.calls[0][1]?.aborted).toBe(false)
    unmount()
    expect(post.mock.calls[0][1]?.aborted).toBe(true)
  })
})
