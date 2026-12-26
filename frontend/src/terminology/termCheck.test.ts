import { describe, expect, it } from 'vitest'
import type { Language, TermCheckResult } from '../types'
import { newTerm, type TermDraft } from './conceptDraft'
import { isSwitchNote, showsCompounds, showsInflections, showsSpellings, termCheckNotes } from './termCheck'

const quiet: TermCheckResult = {
  recognised: [],
  known: null,
  base_form: null,
  example: null,
  needs_example: false,
  inflections: 'supported',
  compounds: 'supported',
  spellings: 'unsupported',
}
const result = (over: Partial<TermCheckResult>): TermCheckResult => ({ ...quiet, ...over })
const term = (over: Partial<TermDraft> = {}): TermDraft => ({ ...newTerm('forbidden'), text: 'file', ...over })
const kinds = (t: TermDraft, r: TermCheckResult | null, language: Language = 'en') =>
  termCheckNotes(t, language, r).map((n) => n.kind)

describe('termCheckNotes', () => {
  it('1: says a switch has no effect on a preferred or admitted term, also without a result', () => {
    expect(kinds(term({ usage_status: 'preferred', match_inflections: true }), null)).toEqual(['noEffect'])
    expect(kinds(term({ usage_status: 'admitted', match_compounds: true }), quiet)).toEqual(['noEffect'])
    expect(kinds(term({ usage_status: 'forbidden', match_inflections: true }), quiet)).toEqual([])
    expect(kinds(term({ usage_status: 'admitted' }), quiet)).toEqual([])
  })
  it('2: reports a missing language model only while the switch is on', () => {
    const r = result({ inflections: 'no_model' })
    expect(kinds(term({ match_inflections: true }), r)).toEqual(['noModel'])
    expect(kinds(term(), r)).toEqual([])
  })
  it('3: reports a missing dictionary only while the switch is on', () => {
    const r = result({ compounds: 'no_dictionary' })
    expect(kinds(term({ match_compounds: true }), r, 'de')).toEqual(['noDictionary'])
    expect(kinds(term(), r, 'de')).toEqual([])
  })
  it('4: reports the base form', () => {
    expect(termCheckNotes(term(), 'en', result({ base_form: 'file' }))).toEqual([
      { kind: 'baseForm', baseForm: 'file' },
    ])
  })
  it('5: reports whether the example contains the term', () => {
    const found = result({ example: { found: true, matched: 'files', part_of_speech: 'verb', base_form: 'file', spelling: '' } })
    expect(termCheckNotes(term(), 'en', found)).toEqual([
      { kind: 'exampleFound', part: 'verb', baseForm: 'file' },
    ])
    const plain = result({ example: { found: true, matched: 'files', part_of_speech: null, base_form: '', spelling: '' } })
    expect(termCheckNotes(term(), 'en', plain)).toEqual([{ kind: 'exampleFound', part: null, baseForm: '' }])
    const missing = result({ example: { found: false, matched: '', part_of_speech: null, base_form: '', spelling: '' } })
    expect(kinds(term(), missing)).toEqual(['exampleMissing'])
  })
  it('6: lists the recognised parts of speech once each, in order, when the term has none', () => {
    const r = result({
      recognised: [
        { part_of_speech: 'noun', source: 'dictionary' },
        { part_of_speech: 'verb', source: 'dictionary' },
        { part_of_speech: 'noun', source: 'example' },
      ],
    })
    expect(termCheckNotes(term(), 'en', r)).toEqual([{ kind: 'recognised', parts: ['noun', 'verb'] }])
    expect(kinds(term({ part_of_speech: 'noun' }), r)).toEqual([])
  })
  it('7: says the chosen part of speech is not among the recognised ones', () => {
    const r = result({ recognised: [{ part_of_speech: 'noun', source: 'dictionary' }] })
    expect(termCheckNotes(term({ part_of_speech: 'verb' }), 'en', r)).toEqual([
      { kind: 'notKnownAs', part: 'verb' },
    ])
    expect(kinds(term({ part_of_speech: 'other' }), r)).toEqual([])
    expect(kinds(term({ part_of_speech: 'noun' }), r)).toEqual([])
    expect(kinds(term({ part_of_speech: 'verb' }), quiet)).toEqual([])
  })
  it('7: counts noun and proper noun as the same part of speech', () => {
    const noun = result({ recognised: [{ part_of_speech: 'noun', source: 'dictionary' }] })
    const proper = result({ recognised: [{ part_of_speech: 'proper_noun', source: 'dictionary' }] })
    expect(kinds(term({ part_of_speech: 'proper_noun' }), noun)).toEqual([])
    expect(kinds(term({ part_of_speech: 'noun' }), proper)).toEqual([])
  })
  it('7b: says when the example uses the term as another part of speech than the selected one', () => {
    const r = result({
      recognised: [{ part_of_speech: 'noun', source: 'dictionary' }],
      example: { found: true, matched: 'file', part_of_speech: 'noun', base_form: 'file', spelling: '' },
    })
    expect(termCheckNotes(term({ part_of_speech: 'verb' }), 'en', r)).toEqual([
      { kind: 'exampleFound', part: 'noun', baseForm: 'file' },
      { kind: 'exampleOtherPart', part: 'noun', selected: 'verb' },
    ])
  })
  it('7b: says nothing about the example when the parts agree or none is selected', () => {
    const r = result({
      example: { found: true, matched: 'file', part_of_speech: 'noun', base_form: 'file', spelling: '' },
    })
    expect(kinds(term({ part_of_speech: 'noun' }), r)).toEqual(['exampleFound'])
    expect(kinds(term({ part_of_speech: 'proper_noun' }), r)).toEqual(['exampleFound'])
    expect(kinds(term({ part_of_speech: 'other' }), r)).toEqual(['exampleFound'])
    expect(kinds(term(), r)).toEqual(['exampleFound'])
  })
  it('8: says the term is unknown only when known is false', () => {
    expect(kinds(term(), result({ known: false }))).toEqual(['unknown'])
    expect(kinds(term(), result({ known: true }))).toEqual([])
    expect(kinds(term(), result({ known: null }))).toEqual([])
  })
  it('9: asks for an example sentence', () => {
    expect(kinds(term(), result({ needs_example: true }))).toEqual(['needsExample'])
  })
  it('9: does not ask for an example sentence when one is entered', () => {
    const r = result({
      needs_example: true,
      example: { found: true, matched: 'Lösche', part_of_speech: null, base_form: 'löschen', spelling: '' },
    })
    expect(kinds(term(), r)).toEqual(['exampleFound'])
  })
  it('gives several notes in the order of the rules', () => {
    const r = result({
      base_form: 'file',
      recognised: [{ part_of_speech: 'noun', source: 'dictionary' }],
      needs_example: true,
    })
    expect(kinds(term(), r)).toEqual(['baseForm', 'recognised', 'needsExample'])
  })
  it('gives nothing without a result for a term without switches', () => {
    expect(termCheckNotes(term(), 'en', null)).toEqual([])
  })
})

describe('the note about replacements', () => {
  it('comes last and only for base_form', () => {
    const r = result({ replacement: 'base_form', needs_example: true, base_form: 'file' })
    expect(kinds(term({ usage_status: 'preferred' }), r).at(-1)).toBe('replacementBaseForm')
    for (const replacement of ['generated', null, undefined] as const) {
      expect(kinds(term(), result({ replacement }))).not.toContain('replacementBaseForm')
    }
    expect(kinds(term(), quiet)).not.toContain('replacementBaseForm')
  })
})

describe('the switch notes of a Japanese term', () => {
  const on = {
    spellings: { match_spellings: true },
    all: { match_spellings: true, match_inflections: true, match_compounds: true },
    inflections: { match_inflections: true },
    compounds: { match_compounds: true },
    none: {},
  }
  it.each([
    ['preferred', 'spellings', ['reportsSpellings']],
    ['preferred', 'all', ['reportsSpellings']],
    ['preferred', 'inflections', ['needsSpellings']],
    ['preferred', 'compounds', ['needsSpellings']],
    ['preferred', 'none', []],
    ['admitted', 'spellings', ['noEffectAdmitted']],
    ['admitted', 'inflections', ['noEffectAdmitted']],
    ['admitted', 'compounds', ['noEffectAdmitted']],
    ['admitted', 'none', []],
    ['forbidden', 'all', []],
    ['deprecated', 'all', []],
  ] as const)('%s with %s on, without an answer', (usage_status, switches, expected) => {
    const notes = termCheckNotes(term({ usage_status, ...on[switches] }), 'ja', null)
    expect(notes.map((n) => n.kind)).toEqual(expected)
    expect(notes.every(isSwitchNote)).toBe(true)
  })

  it('does not say that other spellings are reported when they cannot be matched', () => {
    const t = term({ usage_status: 'preferred', match_spellings: true, match_inflections: true })
    expect(kinds(t, result({ spellings: 'no_model' }), 'ja')).toEqual(['noSpellings'])
    expect(kinds(t, result({ spellings: 'supported' }), 'ja')).toEqual(['reportsSpellings'])
  })

  it('does not say that other spellings are reported for a candidate term', () => {
    const t = term({ usage_status: 'preferred', process_status: 'candidate', match_spellings: true })
    expect(kinds(t, null, 'ja')).toEqual([])
  })

  it('leaves the other notes out of the switch notes', () => {
    const notes = termCheckNotes(term({ match_spellings: true }), 'ja', result({ spellings: 'no_model' }))
    expect(notes.map((n) => n.kind)).toEqual(['noSpellings'])
    expect(notes.some(isSwitchNote)).toBe(false)
  })

  it('keeps the general note for the other languages', () => {
    expect(kinds(term({ usage_status: 'preferred', match_inflections: true }), null, 'de')).toEqual(['noEffect'])
  })
})

describe('other spellings in the answer', () => {
  it('reports a missing language model only while the switch is on', () => {
    const r = result({ spellings: 'no_model' })
    expect(kinds(term({ match_spellings: true }), r, 'ja')).toEqual(['noSpellings'])
    expect(kinds(term(), r, 'ja')).toEqual([])
  })

  it('names the spelling found in the example, and still the other part of speech', () => {
    const r = result({
      example: { found: true, matched: 'ウェブサーバ', part_of_speech: 'noun', base_form: 'ウェブ サーバ', spelling: 'サーバ' },
    })
    expect(termCheckNotes(term({ part_of_speech: 'verb' }), 'ja', r)).toEqual([
      { kind: 'exampleSpelling', spelling: 'サーバ' },
      { kind: 'exampleOtherPart', part: 'noun', selected: 'verb' },
    ])
  })
})

describe('which switches a language shows', () => {
  it('shows other spellings for Japanese only', () => {
    const languages = ['en', 'de', 'fr', 'es', 'it', 'ja', 'zh'] as const
    expect(languages.filter(showsSpellings)).toEqual(['ja'])
  })

  it('shows inflections everywhere but in Chinese', () => {
    expect(showsInflections('zh')).toBe(false)
    expect(showsInflections('ja')).toBe(true)
  })

  it('shows compounds in German, Japanese and Chinese', () => {
    const languages = ['en', 'de', 'fr', 'es', 'it', 'ja', 'zh'] as const
    expect(languages.filter(showsCompounds)).toEqual(['de', 'ja', 'zh'])
  })
})
