import type { Language, PartOfSpeech, TermCheckResult } from '../types'
import type { TermDraft } from './conceptDraft'

export type TermCheckNote =
  | { kind: 'recognised'; parts: PartOfSpeech[] }
  | { kind: 'notKnownAs'; part: PartOfSpeech }
  | { kind: 'unknown' }
  | { kind: 'baseForm'; baseForm: string }
  | { kind: 'needsExample' }
  | { kind: 'exampleFound'; part: PartOfSpeech | null; baseForm: string }
  | { kind: 'exampleOtherPart'; part: PartOfSpeech; selected: PartOfSpeech }
  | { kind: 'exampleMissing' }
  | { kind: 'noModel' }
  | { kind: 'noDictionary' }
  | { kind: 'noEffect' }
  | { kind: 'replacementBaseForm' }

export function showsInflections(language: Language): boolean {
  return language !== 'zh'
}

export function showsCompounds(language: Language): boolean {
  return language === 'de' || language === 'ja' || language === 'zh'
}

const sameKind = (part: PartOfSpeech) => (part === 'proper_noun' ? 'noun' : part)

export function termCheckNotes(
  term: TermDraft,
  _language: Language,
  result: TermCheckResult | null,
): TermCheckNote[] {
  const notes: TermCheckNote[] = []
  const inflections = term.match_inflections === true
  const compounds = term.match_compounds === true
  if ((inflections || compounds) && (term.usage_status === 'preferred' || term.usage_status === 'admitted')) {
    notes.push({ kind: 'noEffect' })
  }
  if (result === null) return notes
  if (inflections && result.inflections === 'no_model') notes.push({ kind: 'noModel' })
  if (compounds && result.compounds === 'no_dictionary') notes.push({ kind: 'noDictionary' })
  if (result.base_form) notes.push({ kind: 'baseForm', baseForm: result.base_form })
  const own = term.part_of_speech
  let exampleOtherPart = false
  if (result.example !== null) {
    const { found, part_of_speech, base_form } = result.example
    notes.push(
      found
        ? { kind: 'exampleFound', part: part_of_speech, baseForm: base_form }
        : { kind: 'exampleMissing' },
    )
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
