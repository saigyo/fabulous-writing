// @vitest-environment happy-dom
import { cleanup, fireEvent, render, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { DocumentPort } from '../checking/documentPort'
import { setDocumentPort } from '../checking/documentPort'
import { useStore } from '../state/store'
import type { Finding, MatchedTerm } from '../types'
import { Sidebar } from './Sidebar'

const selectFinding = vi.fn()
const onOpenTerm = vi.fn()

const leiten: MatchedTerm = { uid: 'u1', text: 'leiten', usage_status: 'forbidden', domain_id: 7 }

function line(change: Partial<Finding>, callback?: typeof onOpenTerm): HTMLElement {
  const finding: Finding = {
    id: 'f1',
    category: 'terminology',
    severity: 'warning',
    source: 'terminology',
    rule_id: 'terminology.u1',
    message: 'Use "führen".',
    span: { start: 0, end: 7, text: 'Leitung' },
    suggestions: [],
    advice: [],
    ...change,
  }
  setDocumentPort({ selectFinding } as unknown as DocumentPort)
  useStore.setState({ tracked: [{ finding, from: 0, to: 7 }], selectedId: finding.id })
  const { container } = render(<Sidebar onOpenTerm={callback} />)
  return container.querySelector<HTMLElement>('.finding-source')!
}

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
})

beforeEach(() => {
  useStore.setState({
    uiLocale: 'en',
    checkPhase: 'idle',
    severityFilter: null,
    sourceFilter: null,
    user: null,
    domains: [{ id: 7, name: 'Product docs', description: '', is_global: false }],
  })
})

describe('the source line of a finding', () => {
  it('shows term, status and domain as a link', () => {
    const source = line({ term: leiten }, onOpenTerm)

    expect(source.textContent).toBe('terminology · leiten (forbidden) · Product docs')
    fireEvent.click(
      within(source).getByRole('button', { name: 'leiten (forbidden) · Product docs' }),
    )
    expect(onOpenTerm.mock.calls).toEqual([
      [{ uid: 'u1', text: 'leiten', domainId: 7, domainName: 'Product docs' }],
    ])
    expect(selectFinding).not.toHaveBeenCalled()
  })

  it('shows the same line without a link when there is no onOpenTerm', () => {
    const source = line({ term: leiten })

    expect(source.textContent).toBe('terminology · leiten (forbidden) · Product docs')
    expect(within(source).queryByRole('button')).toBeNull()
  })

  it('shows neither domain nor link for a domain that is not in the list', () => {
    useStore.setState({ domains: [] })
    const source = line({ term: leiten }, onOpenTerm)

    expect(source.textContent).toBe('terminology · leiten (forbidden)')
    expect(within(source).queryByRole('button')).toBeNull()
  })

  it.each([undefined, null])('shows no id for a terminology finding without a term (%s)', (term) => {
    expect(line({ term }, onOpenTerm).textContent).toBe('terminology')
  })

  it('keeps the rule id of a rule finding', () => {
    const source = line({ source: 'rule', rule_id: 'style.test', term: null }, onOpenTerm)

    expect(source.textContent).toBe('rule · style.test')
    expect(within(source).queryByRole('button')).toBeNull()
  })

  it('cuts a long term but hands on the whole text', () => {
    const text = 'x'.repeat(80)
    const source = line({ term: { ...leiten, text } }, onOpenTerm)

    expect(source.textContent).toBe(
      `terminology · ${'x'.repeat(60)}… (forbidden) · Product docs`,
    )
    fireEvent.click(within(source).getByRole('button'))
    expect(onOpenTerm.mock.calls[0][0].text).toBe(text)
  })
})
