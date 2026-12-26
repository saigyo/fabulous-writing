// @vitest-environment happy-dom
import { cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { StrictMode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { MeResponse } from '../api/client'
import { en } from '../i18n/en'
import { FALLBACK_LANGUAGES } from '../languages'
import { useStore } from '../state/store'
import type { Concept, ConceptTerm, Domain, Language, LanguageSection, TermTarget, TransferOutcome } from '../types'

vi.mock('../api/client', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../api/client')>()),
  getDomains: vi.fn(),
  getConcept: vi.fn(),
  getConcepts: vi.fn(),
  createDomain: vi.fn(),
  moveTerm: vi.fn(),
  postTermCheck: vi.fn(() => new Promise(() => {})),
}))

import { createDomain, getConcept, getConcepts, getDomains, HttpError, moveTerm } from '../api/client'
import { TerminologyView } from './TerminologyView'

const STAMPS = { created_at: null, created_by: null, modified_at: null, modified_by: null }

function user(overrides: Partial<MeResponse> = {}): MeResponse {
  return {
    id: 1,
    email: 'ada@example.com',
    display_name: null,
    tier: 'basic',
    is_admin: false,
    policy: { llm: { tiers: null, providers: null, models: null }, features: ['custom_domains'] },
    usage: { label: 'Basic', windows: [{ window: 'day', used_percent: 0 }] },
    limits: { max_document_chars: 200000, max_llm_document_chars: 200000, concurrent_llm_runs: 5 },
    allow_additional_admins: false,
    db_backend: 'sqlite',
    ...overrides,
  }
}

function term(id: number, text: string, usage_status: ConceptTerm['usage_status'] = 'admitted'): ConceptTerm {
  return {
    id,
    uid: `t${id}`,
    text,
    usage_status,
    process_status: 'active',
    status_reason: '',
    context: '',
    source: '',
    part_of_speech: null,
    case_sensitive: false,
    match_inflections: false,
    match_compounds: false,
    match_spellings: false,
    revision: 1,
    ...STAMPS,
  }
}

function section(id: number, language: Language, terms: ConceptTerm[]): LanguageSection {
  return { id, language, definition: '', revision: 1, terms, ...STAMPS }
}

function concept(id: number, domainId: number, sections: LanguageSection[]): Concept {
  return { id, uid: `c${id}`, domain_ids: [domainId], is_global: domainId === 1, revision: 1, sections, ...STAMPS }
}

const globalDomain: Domain = { id: 1, name: 'Global Domain', description: '', is_global: true }
const privateDomain: Domain = { id: 2, name: 'Private Domain', description: '', is_global: false }

const other = concept(200, 2, [section(2000, 'en', [term(2001, 'gizmo')])])
const widget = concept(201, 2, [
  section(2010, 'en', [term(2011, 'appliance', 'preferred'), term(2012, 'widget')]),
])
const target: TermTarget = { uid: 't2012', text: 'widget', domainId: 2, domainName: 'Private Domain' }

const toggle = (text: string) => screen.getByRole('button', { name: en.termDetailsOf(text) })
const isOpen = (text: string) => toggle(text).getAttribute('aria-expanded') === 'true'
const back = `← ${privateDomain.name}`
const tick = () => new Promise((resolve) => setTimeout(resolve, 0))
const note = () => screen.queryByText(en.termNotInDomain('widget', 'Private Domain'))
const selectDomain = (name: string) => userEvent.click(within(screen.getByRole('complementary')).getByText(name))

/** The list of `privateDomain` answers when the returned function is called. */
function pendingPrivateList() {
  let answer!: (concepts: Concept[]) => void
  const first = new Promise<Concept[]>((resolve) => {
    answer = resolve
  })
  let asked = false
  vi.mocked(getConcepts).mockImplementation((domainId) => {
    if (domainId !== 2) return Promise.resolve([])
    if (asked) return Promise.resolve([other, widget])
    asked = true
    return first
  })
  return async (concepts: Concept[]) => {
    answer(concepts)
    await tick()
  }
}

const scrolled = vi.spyOn(HTMLElement.prototype, 'scrollIntoView')

afterEach(() => {
  cleanup()
})

beforeEach(() => {
  vi.clearAllMocks()
  vi.mocked(getDomains).mockResolvedValue([globalDomain, privateDomain])
  vi.mocked(getConcepts).mockImplementation((id) => Promise.resolve(id === 2 ? [other, widget] : []))
  useStore.setState({
    uiLocale: 'en',
    languages: FALLBACK_LANGUAGES,
    domains: [globalDomain, privateDomain],
    user: user(),
    token: 'tok',
    authStatus: 'authenticated',
    termToOpen: target,
  })
})

describe('TerminologyView opens the term of a finding', () => {
  it.each([
    ['', <TerminologyView key="v" />],
    [' in StrictMode too', <StrictMode key="s"><TerminologyView /></StrictMode>],
  ])('opens the concept with the details of the term open%s', async (_, view) => {
    render(view)
    await screen.findByRole('heading', { name: `${back} / appliance` })

    expect(isOpen('widget')).toBe(true)
    expect(isOpen('appliance')).toBe(false)
    expect(document.activeElement).toBe(toggle('widget'))
    expect(scrolled).toHaveBeenCalledWith({ block: 'center' })
    expect(scrolled.mock.contexts[0]).toBe(toggle('widget').closest('.term-row'))
    expect(vi.mocked(getConcepts).mock.calls.every(([id]) => id === 2)).toBe(true)
    expect(note()).toBeNull()
  })

  it('opens a term that was renamed since the check', async () => {
    useStore.setState({ termToOpen: { ...target, text: 'gadget' } })
    render(<TerminologyView />)
    await screen.findByRole('button', { name: back })
    expect(isOpen('widget')).toBe(true)
  })

  it('opens a term of another language section', async () => {
    const mixed = concept(202, 2, [
      section(2020, 'en', [term(2021, 'device')]),
      section(2021, 'de', [term(2022, 'Gerät')]),
    ])
    vi.mocked(getConcepts).mockResolvedValue([mixed])
    useStore.setState({ termToOpen: { ...target, uid: 't2022', text: 'Gerät' } })
    render(<TerminologyView />)
    await screen.findByRole('heading', { name: `${back} / Gerät` })
    expect(isOpen('Gerät')).toBe(true)
    expect(isOpen('device')).toBe(false)
  })

  it('opens a term of a global domain read-only', async () => {
    vi.mocked(getConcepts).mockResolvedValue([concept(203, 1, [section(2030, 'en', [term(2031, 'shared')])])])
    useStore.setState({
      termToOpen: { uid: 't2031', text: 'shared', domainId: 1, domainName: 'Global Domain' },
    })
    render(<TerminologyView />)
    await screen.findByRole('button', { name: `← ${globalDomain.name}` })
    expect(isOpen('shared')).toBe(true)
    expect((screen.getByRole('textbox', { name: en.termLabel }) as HTMLInputElement).disabled).toBe(true)
  })

  it('opens the details only once', async () => {
    render(<TerminologyView />)
    await screen.findByRole('button', { name: back })
    await userEvent.click(toggle('widget'))
    await userEvent.click(screen.getByRole('button', { name: en.removeLanguage }))
    await userEvent.click(screen.getByRole('button', { name: en.discard }))
    expect(isOpen('widget')).toBe(false)
  })

  it('does not open the details again after the current version was loaded', async () => {
    const outdated: TransferOutcome = {
      target: other,
      source: widget,
      moved: [],
      dropped_terms: [],
      dropped_definitions: [],
      removed_languages: [],
      dropped_domains: [],
      added_domains: [],
      basis: { source: { concept_id: 201, revision: 9, sections: [{ id: 2010, revision: 9 }] }, target: null },
    }
    vi.mocked(moveTerm).mockResolvedValue(outdated)
    vi.mocked(getConcept).mockResolvedValue(widget)
    render(<TerminologyView />)
    await screen.findByRole('button', { name: back })
    await userEvent.click(screen.getByRole('button', { name: en.termMove }))
    await userEvent.click(await screen.findByRole('option', { name: /^gizmo/ }))
    await userEvent.click(await screen.findByRole('button', { name: en.loadCurrentVersion }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(isOpen('widget')).toBe(false)
  })

  it('does not open the details again after a move', async () => {
    const [appliance, widgetTerm] = widget.sections[0].terms
    const kept = { ...widget, revision: 2, sections: [{ ...widget.sections[0], revision: 2, terms: [widgetTerm] }] }
    const grown = { ...other, sections: [{ ...other.sections[0], terms: [...other.sections[0].terms, appliance] }] }
    const outcome: TransferOutcome = {
      target: grown,
      source: kept,
      moved: [],
      dropped_terms: [],
      dropped_definitions: [],
      removed_languages: [],
      dropped_domains: [],
      added_domains: [],
      basis: { source: { concept_id: 201, revision: 1, sections: [{ id: 2010, revision: 1 }] }, target: null },
    }
    vi.mocked(moveTerm).mockImplementation(async (_id, body) => {
      if (!body.preview) vi.mocked(getConcepts).mockResolvedValue([grown, kept])
      return outcome
    })
    render(<TerminologyView />)
    await screen.findByRole('button', { name: back })
    await userEvent.click(toggle('widget'))
    await userEvent.click(toggle('appliance'))
    await userEvent.click(screen.getByRole('button', { name: en.termMove }))
    await userEvent.click(await screen.findByRole('option', { name: /^gizmo/ }))
    const confirm = screen.getByRole('button', { name: en.moveConfirm }) as HTMLButtonElement
    await waitFor(() => expect(confirm.disabled).toBe(false))
    await userEvent.click(confirm)

    await screen.findByRole('heading', { name: `${back} / widget` })
    expect(isOpen('widget')).toBe(false)
  })
})

describe('TerminologyView without the term of a finding', () => {
  async function openWithoutTerm() {
    vi.mocked(getConcepts).mockImplementation((id) => Promise.resolve(id === 2 ? [other] : []))
    render(<TerminologyView />)
    await screen.findByText(en.termNotInDomain('widget', 'Private Domain'))
    screen.getByRole('button', { name: 'gizmo' })
  }

  it('says so, until an entry is opened', async () => {
    await openWithoutTerm()
    await userEvent.click(screen.getByRole('button', { name: 'gizmo' }))
    expect(note()).toBeNull()
  })

  it('says so, until a domain is selected', async () => {
    await openWithoutTerm()
    await selectDomain('Global Domain')
    expect(note()).toBeNull()
  })

  it('says so when the domain is gone, even if the next domain has the term', async () => {
    vi.mocked(getDomains).mockResolvedValue([globalDomain])
    vi.mocked(getConcepts).mockImplementation((id) =>
      id === 2
        ? Promise.reject(new HttpError(404, 'Not Found', 'Domain not found'))
        : Promise.resolve([widget]),
    )
    render(<TerminologyView />)
    await screen.findByRole('button', { name: 'appliance' })
    expect(note()).not.toBeNull()
  })
})

describe('TerminologyView keeps what the writer chose while the term was loading', () => {
  it('stays with the domain the writer selects', async () => {
    const answer = pendingPrivateList()
    render(<TerminologyView />)
    await selectDomain('Global Domain')
    await answer([other, widget])
    expect(screen.queryByRole('button', { name: back })).toBeNull()
    expect(note()).toBeNull()

    await selectDomain('Private Domain')
    await screen.findByRole('button', { name: 'gizmo' })
    expect(screen.queryByRole('button', { name: back })).toBeNull()
  })

  it('opens nothing when the writer has opened an entry', async () => {
    const answer = pendingPrivateList()
    render(<TerminologyView />)
    await userEvent.click(screen.getByRole('button', { name: en.newConcept }))
    await userEvent.click(screen.getByRole('button', { name: back }))
    await answer([other, widget])
    screen.getByRole('button', { name: 'gizmo' })
    expect(screen.queryByRole('button', { name: back })).toBeNull()
  })

  it.each([
    ['opens nothing', [other, widget]],
    ['shows no note', [other]],
  ])('%s while a new domain is being created', async (_, concepts) => {
    const answer = pendingPrivateList()
    vi.mocked(createDomain).mockReturnValue(new Promise(() => {}))
    render(<TerminologyView />)
    await userEvent.type(screen.getByPlaceholderText(en.newDomainPlaceholder), 'Fresh{Enter}')
    await answer(concepts)
    screen.getByRole('button', { name: 'gizmo' })
    expect(screen.queryByRole('button', { name: back })).toBeNull()
    expect(note()).toBeNull()
  })

  it('does not open the term again on the next visit', async () => {
    const { unmount } = render(<TerminologyView />)
    await screen.findByRole('button', { name: back })
    expect(useStore.getState().termToOpen).toBeNull()
    unmount()
    render(<TerminologyView />)
    await selectDomain('Private Domain')
    await screen.findByRole('button', { name: 'gizmo' })
    expect(screen.queryByRole('button', { name: back })).toBeNull()
  })
})
