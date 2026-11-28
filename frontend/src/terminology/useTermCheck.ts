import { useEffect, useState } from 'react'
import { postTermCheck } from '../api/client'
import type { Language, TermCheckRequest, TermCheckResult } from '../types'
import type { TermDraft } from './conceptDraft'

const DEBOUNCE_MS = 400

export function useTermCheck(language: Language, term: TermDraft, enabled: boolean): TermCheckResult | null {
  const [answer, setAnswer] = useState<TermCheckResult | null>(null)
  const text = term.text.trim()
  const active = enabled && text !== ''
  const request: TermCheckRequest = {
    language,
    text,
    part_of_speech: term.part_of_speech ?? null,
    context: term.context ?? '',
    usage_status: term.usage_status,
    match_inflections: term.match_inflections ?? false,
    match_compounds: term.match_compounds ?? false,
  }
  const key = JSON.stringify(request)
  if (!active && answer !== null) setAnswer(null)

  useEffect(() => {
    if (!active) return
    const controller = new AbortController()
    const timer = setTimeout(() => {
      postTermCheck(JSON.parse(key) as TermCheckRequest, controller.signal).then(
        (result) => {
          if (!controller.signal.aborted) setAnswer(result)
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

  return active ? answer : null
}
