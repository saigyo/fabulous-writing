import type { Finding } from '../types'

/**
 * Native suggestions win; otherwise LLM-fetched extras for this finding.
 * Base-form suggestions do not fit the sentence as they stand, so fetched
 * replacements are appended to them.
 */
export function effectiveSuggestions(
  finding: Finding,
  extras: Record<string, string[]>,
): string[] {
  const fetched = extras[finding.id] ?? []
  if (finding.suggestions_base_form) {
    return [...new Set([...finding.suggestions, ...fetched])]
  }
  return finding.suggestions.length > 0 ? finding.suggestions : fetched
}
