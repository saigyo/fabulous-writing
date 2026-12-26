import { useEffect, useState } from 'react'
import { postTermCheck } from '../api/client'
import type { Language, TermCheckRequest, TermCheckResult } from '../types'
import { isTooLong, TEXT_LIMITS, type TermDraft } from './conceptDraft'

const DEBOUNCE_MS = 400

export type TermCheck = { result: TermCheckResult | null; current: boolean }

export function useTermCheck(language: Language, term: TermDraft, enabled: boolean): TermCheck {
  const [answer, setAnswer] = useState<{ key: string; result: TermCheckResult } | null>(null)
  const text = term.text.trim()
  const active =
    enabled &&
    text !== '' &&
    !isTooLong(term.text, TEXT_LIMITS.text) &&
    !isTooLong(term.context ?? '', TEXT_LIMITS.context)
  const request: TermCheckRequest = {
    language,
    text,
    part_of_speech: term.part_of_speech ?? null,
    context: term.context ?? '',
    usage_status: term.usage_status,
    match_inflections: term.match_inflections ?? false,
    match_compounds: term.match_compounds ?? false,
    match_spellings: term.match_spellings ?? false,
  }
  const key = JSON.stringify(request)
  if (!active && answer !== null) setAnswer(null)

  useEffect(() => {
    if (!active) return
    const controller = new AbortController()
    const timer = setTimeout(() => {
      postTermCheck(JSON.parse(key) as TermCheckRequest, controller.signal).then(
        (result) => {
          if (!controller.signal.aborted) setAnswer({ key, result })
        },
        () => {
          if (!controller.signal.aborted) setAnswer(null)
        },
      )
    }, DEBOUNCE_MS)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [active, key])

  return active && answer ? { result: answer.result, current: answer.key === key } : { result: null, current: false }
}
