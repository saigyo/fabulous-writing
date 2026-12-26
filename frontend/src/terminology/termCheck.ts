import type { Language, PartOfSpeech, TermCheckResult } from '../types'
import type { TermDraft } from './conceptDraft'

export type TermCheckNote =
  | { kind: 'recognised'; parts: PartOfSpeech[] }
  | { kind: 'notKnownAs'; part: PartOfSpeech }
  | { kind: 'unknown' }
  | { kind: 'baseForm'; baseForm: string }
  | { kind: 'needsExample' }
  | { kind: 'exampleFound'; part: PartOfSpeech | null; baseForm: string }
  | { kind: 'exampleSpelling'; spelling: string }
  | { kind: 'exampleOtherPart'; part: PartOfSpeech; selected: PartOfSpeech }
  | { kind: 'exampleMissing' }
  | { kind: 'noModel' }
  | { kind: 'noDictionary' }
  | { kind: 'noSpellings' }
  | { kind: 'noEffect' }
  | { kind: 'noEffectAdmitted' }
  | { kind: 'needsSpellings' }
  | { kind: 'reportsSpellings' }
  | { kind: 'replacementBaseForm' }

export function showsInflections(language: Language): boolean {
  return language !== 'zh'
}

export function showsCompounds(language: Language): boolean {
  return language === 'de' || language === 'ja' || language === 'zh'
}

export function showsSpellings(language: Language): boolean {
  return language === 'ja'
}

const SWITCH_NOTES: TermCheckNote['kind'][] = ['noEffect', 'noEffectAdmitted', 'needsSpellings', 'reportsSpellings']

/** A note about the switches themselves; it is shown under the checkboxes. */
export function isSwitchNote(note: TermCheckNote): boolean {
  return SWITCH_NOTES.includes(note.kind)
}

const sameKind = (part: PartOfSpeech) => (part === 'proper_noun' ? 'noun' : part)

export function termCheckNotes(
  term: TermDraft,
  language: Language,
  result: TermCheckResult | null,
): TermCheckNote[] {
  const notes: TermCheckNote[] = []
  const inflections = term.match_inflections === true
  const compounds = term.match_compounds === true
  const spellings = term.match_spellings === true
  const preferred = term.usage_status === 'preferred'
  const admitted = term.usage_status === 'admitted'
  if (showsSpellings(language)) {
    if (preferred && spellings) {
      if (term.process_status !== 'candidate' && result?.spellings !== 'no_model') notes.push({ kind: 'reportsSpellings' })
    } else if (preferred && (inflections || compounds)) notes.push({ kind: 'needsSpellings' })
    else if (admitted && (inflections || compounds || spellings)) notes.push({ kind: 'noEffectAdmitted' })
  } else if ((inflections || compounds) && (preferred || admitted)) {
    notes.push({ kind: 'noEffect' })
  }
  if (result === null) return notes
  if (inflections && result.inflections === 'no_model') notes.push({ kind: 'noModel' })
  if (compounds && result.compounds === 'no_dictionary') notes.push({ kind: 'noDictionary' })
  if (spellings && result.spellings === 'no_model') notes.push({ kind: 'noSpellings' })
  if (result.base_form) notes.push({ kind: 'baseForm', baseForm: result.base_form })
  const own = term.part_of_speech
  let exampleOtherPart = false
  if (result.example !== null) {
    const { found, part_of_speech, base_form, spelling } = result.example
    if (!found) notes.push({ kind: 'exampleMissing' })
    else if (spelling) notes.push({ kind: 'exampleSpelling', spelling })
    else notes.push({ kind: 'exampleFound', part: part_of_speech, baseForm: base_form })
    if (found && part_of_speech && own && own !== 'other' && sameKind(part_of_speech) !== sameKind(own)) {
      notes.push({ kind: 'exampleOtherPart', part: part_of_speech, selected: own })
      exampleOtherPart = true
    }
  }
  const recognised = [...new Set(result.recognised.map((r) => r.part_of_speech))]
  if (recognised.length > 0 && !own) {
    notes.push({ kind: 'recognised', parts: recognised })
  } else if (
    !exampleOtherPart &&
    recognised.length > 0 &&
    own &&
    own !== 'other' &&
    !recognised.some((p) => sameKind(p) === sameKind(own))
  ) {
    notes.push({ kind: 'notKnownAs', part: own })
  }
  if (result.known === false) notes.push({ kind: 'unknown' })
  if (result.needs_example && result.example === null) notes.push({ kind: 'needsExample' })
  if (result.replacement === 'base_form') notes.push({ kind: 'replacementBaseForm' })
  return notes
}
