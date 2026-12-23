// @vitest-environment happy-dom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import type { DocumentPort } from '../checking/documentPort'
import { setDocumentPort } from '../checking/documentPort'
import type { TrackedFinding } from '../editor/findings'
import { useStore } from '../state/store'
import type { Finding } from '../types'
import { Sidebar } from './Sidebar'

const finding: Finding = {
  id: 'f1',
  category: 'terminology',
  severity: 'warning',
  source: 'terminology',
  rule_id: null,
  message: 'Use "und".',
  span: { start: 6, end: 7, text: '&' },
  suggestions: [' und ', ' Prozent', 'und'],
  advice: [],
}

function open(applied: string[] = [], suggestions = finding.suggestions) {
  const port = {
    hasDocument: () => true,
    getText: () => 'Müller&Söhne',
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
  const t: TrackedFinding = { finding: { ...finding, suggestions }, from: 6, to: 7 }
  useStore.setState({ tracked: [t], selectedId: finding.id })
  render(<Sidebar />)
}

function suggestionButtons() {
  return Array.from(
    document.querySelectorAll('.suggestions .suggestion-button:not(.suggest-fix)'),
  )
}

afterEach(cleanup)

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

describe('spaces of a suggestion in the sidebar', () => {
  it('marks a leading and a trailing space', () => {
    open()

    expect(suggestionButtons().map((b) => b.textContent)).toEqual([
      '␣und␣',
      '␣Prozent',
      'und',
    ])
  })

  it('hides the mark from screen readers', () => {
    open()

    const [spaced, plain] = screen.getAllByRole('button', { name: 'und' })
    expect(spaced).toBe(suggestionButtons()[0])
    expect(plain).toBe(suggestionButtons()[2])
    expect(screen.getByRole('button', { name: 'Prozent' })).toBe(suggestionButtons()[1])
    const marks = screen.getAllByText('␣')
    expect(marks).toHaveLength(3)
    for (const mark of marks) expect(mark.getAttribute('aria-hidden')).toBe('true')
  })

  it('keeps a no-break space in the label and does not mark it', () => {
    open([], ['\u00a0%', ' z.\u00a0B.\u00a0'])

    expect(suggestionButtons().map((b) => b.textContent)).toEqual(['\u00a0%', '␣z.\u00a0B.\u00a0'])
  })

  it('applies the suggestion with its spaces', async () => {
    const applied: string[] = []
    open(applied)

    fireEvent.click(screen.getAllByRole('button', { name: 'und' })[0])

    await waitFor(() => expect(applied).toEqual([' und ']))
  })
})
