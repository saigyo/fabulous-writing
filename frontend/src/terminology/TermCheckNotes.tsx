import { useMessages } from '../i18n'
import type { Messages } from '../i18n/messages'
import type { PartOfSpeech } from '../types'
import type { TermCheckNote } from './termCheck'

export function TermCheckNotes({
  notes,
  text,
  disabled,
  stale = false,
  className = '',
  onSetPartOfSpeech,
}: {
  notes: TermCheckNote[]
  text: string
  disabled: boolean
  stale?: boolean
  className?: string
  onSetPartOfSpeech: (part: PartOfSpeech) => void
}) {
  const m = useMessages()
  if (notes.length === 0) return null

  function noteText(note: TermCheckNote, messages: Messages): string {
    switch (note.kind) {
      case 'recognised':
        return messages.termCheckRecognised(note.parts.map((p) => messages.partOfSpeechName(p)))
      case 'notKnownAs':
        return messages.termCheckNotKnownAs(text, messages.partOfSpeechName(note.part))
      case 'unknown':
        return messages.termCheckUnknown(text)
      case 'baseForm':
        return messages.termCheckBaseForm(text, note.baseForm)
      case 'needsExample':
        return messages.termCheckNeedsExample
      case 'exampleFound':
        return note.part && note.baseForm
          ? messages.termCheckExampleFound(messages.partOfSpeechName(note.part), note.baseForm)
          : messages.termCheckExampleFoundPlain
      case 'exampleSpelling':
        return messages.termCheckExampleSpelling(note.spelling)
      case 'exampleOtherPart':
        return messages.termCheckExampleOtherPart(
          messages.partOfSpeechName(note.part),
          messages.partOfSpeechName(note.selected),
        )
      case 'exampleMissing':
        return messages.termCheckExampleMissing
      case 'noModel':
        return messages.termCheckNoModel
      case 'noDictionary':
        return messages.termCheckNoDictionary
      case 'noSpellings':
        return messages.termCheckNoSpellings
      case 'noEffect':
        return messages.termCheckNoEffect
      case 'noEffectAdmitted':
        return messages.termCheckNoEffectAdmitted
      case 'needsSpellings':
        return messages.termCheckNeedsSpellings(messages.matchSpellingsLabel)
      case 'reportsSpellings':
        return messages.termCheckReportsSpellings
      case 'replacementBaseForm':
        return messages.termCheckReplacementBaseForm
    }
  }

  return (
    <ul
      className={`term-check-notes${stale ? ' term-check-notes-stale' : ''} ${className}`.trim()}
      role="status"
      aria-busy={stale || undefined}
    >
      {notes.map((note) => (
        <li key={note.kind}>
          {noteText(note, m)}
          {note.kind === 'recognised' &&
            note.parts.map((part) => (
              <button
                key={part}
                type="button"
                className="link-button"
                aria-label={m.termCheckSetPartOfSpeech(m.partOfSpeechName(part))}
                disabled={disabled || stale}
                onClick={() => onSetPartOfSpeech(part)}
              >
                {m.partOfSpeechName(part)}
              </button>
            ))}
        </li>
      ))}
    </ul>
  )
}
