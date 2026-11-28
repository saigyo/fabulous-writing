// @vitest-environment happy-dom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { DocumentPort } from '../checking/documentPort'
import { setDocumentPort } from '../checking/documentPort'
import type { TrackedFinding } from '../editor/findings'
import { en } from '../i18n/en'
import { useStore } from '../state/store'
import type { Finding } from '../types'
import { Sidebar } from './Sidebar'

const fetchSuggestions = vi.hoisted(() => vi.fn())
vi.mock('../checking/suggest', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../checking/suggest')>()),
  fetchSuggestions,
}))

function finding(
  id: string,
  suggestions: string[],
  baseForm?: boolean,
): Finding {
  return {
    id,
    category: 'terminology',
    severity: 'warning',
    source: 'terminology',
    rule_id: null,
    message: 'Use "Dokument".',
    span: { start: 0, end: 7, text: 'Dateien' },
    suggestions,
    suggestions_base_form: baseForm,
    advice: [],
  }
}

function open(f: Finding, applied: string[] = []) {
  const port = {
    hasDocument: () => true,
    getText: () => 'Dateien sind hier.',
    setDocument: () => {},
    currentFinding: () => null,
    serverSpan: () => null,
    mergeFindings: () => {},
    selectFinding: () => {},
    applySuggestion: (_id: string, text: string) => {
      applied.push(text)
      return Promise.resolve('ok' as const)
    },
    applyRewrite: () => Promise.resolve('ok' as const),
  } as unknown as DocumentPort
  setDocumentPort(port)
  const t: TrackedFinding = { finding: f, from: 0, to: 7 }
  useStore.setState({ tracked: [t], selectedId: f.id })
  render(<Sidebar />)
}

afterEach(() => {
  cleanup()
  fetchSuggestions.mockReset()
})

beforeEach(() => {
  useStore.setState({
    uiLocale: 'en',
    tracked: [],
    selectedId: null,
    checkPhase: 'idle',
    severityFilter: null,
    sourceFilter: null,
    user: null,
    docChars: 0,
    extraSuggestions: {},
    suggestPendingId: null,
    suggestErrors: {},
    suggestHeldBack: {},
    suggestAdvice: {},
    rewrites: {},
    rewritePendingId: null,
  })
})

describe('base-form suggestions in the sidebar', () => {
  it('shows the suggestion, the note and Suggest fix for a flagged finding', async () => {
    open(finding('f1', ['Dokument'], true))

    expect(await screen.findByText('Dokument')).toBeTruthy()
    expect(screen.getByText(en.baseFormSuggestionNote)).toBeTruthy()
    expect(screen.getByText(new RegExp(en.suggestFix))).toBeTruthy()
  })

  it('shows neither note nor Suggest fix without the flag', async () => {
    open(finding('f2', ['Dokument']))

    expect(await screen.findByText('Dokument')).toBeTruthy()
    expect(screen.queryByText(en.baseFormSuggestionNote)).toBeNull()
    expect(screen.queryByText(new RegExp(en.suggestFix))).toBeNull()
  })

  it('shows fetched replacements after the own one and hides Suggest fix', async () => {
    const f = finding('f3', ['Dokument'], true)
    fetchSuggestions.mockImplementation((id: string) => {
      useStore.getState().setExtraSuggestions(id, ['Dokumente'])
      return Promise.resolve()
    })
    const applied: string[] = []
    open(f, applied)

    fireEvent.click(await screen.findByText(new RegExp(en.suggestFix)))

    const replacement = await screen.findByText('Dokumente')
    expect(screen.getByText('Dokument')).toBeTruthy()
    expect(screen.queryByText(new RegExp(en.suggestFix))).toBeNull()
    expect(screen.getByText(en.baseFormSuggestionNote)).toBeTruthy()

    fireEvent.click(replacement)
    await waitFor(() => expect(applied).toEqual(['Dokumente']))
  })

  it('says so when the fetch found no replacement', async () => {
    fetchSuggestions.mockImplementation((id: string) => {
      useStore.getState().setExtraSuggestions(id, [])
      return Promise.resolve()
    })
    open(finding('f7', ['Dokument'], true))

    fireEvent.click(await screen.findByText(new RegExp(en.suggestFix)))

    expect(await screen.findByText(en.noReplacement)).toBeTruthy()
    expect(screen.getByText('Dokument')).toBeTruthy()
    expect(screen.getByText(en.baseFormSuggestionNote)).toBeTruthy()
  })

  it('keeps the own suggestion and shows the pending state while fetching', async () => {
    open(finding('f4', ['Dokument'], true))
    useStore.setState({ suggestPendingId: 'f4' })

    expect(await screen.findByText('Dokument')).toBeTruthy()
    expect(screen.getByText(new RegExp(en.askingLlm))).toBeTruthy()
    expect(screen.queryByText(new RegExp(en.suggestFix))).toBeNull()
  })

  it('shows the error and a retry button after a failed fetch', async () => {
    open(finding('f5', ['Dokument'], true))
    useStore.setState({ suggestErrors: { f5: 'Boom' } })

    expect(await screen.findByText('Boom')).toBeTruthy()
    expect(screen.getByText('Dokument')).toBeTruthy()
    expect(screen.getByText(new RegExp(en.retrySuggestion))).toBeTruthy()
  })

  it('still offers Suggest fix for a finding without suggestions', async () => {
    open(finding('f6', []))

    expect(await screen.findByText(new RegExp(en.suggestFix))).toBeTruthy()
    expect(screen.queryByText(en.baseFormSuggestionNote)).toBeNull()
  })
})
