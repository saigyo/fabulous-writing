import { useEffect, useMemo, useRef, useState } from 'react'
import type { HeldBackSuggestion } from '../api/client'
import { effectiveLabel } from '../checking/effectiveLabel'
import { skipNoticeText } from '../checking/skipNotice'
import { llmStatusLabel } from '../checking/status'
import { fetchRewrite, fetchSuggestions } from '../checking/suggest'
import { getDocumentPort } from '../checking/documentPort'
import { heldBackReason } from '../checking/vetMessage'
import { groupByCategory } from '../findings/group'
import { countBySeverity, filterBySeverity, SEVERITIES } from '../findings/severity'
import {
  countBySourceGroup,
  filterBySourceGroup,
  SOURCE_GROUPS,
  sourceGroupOf,
} from '../findings/source'
import { effectiveSuggestions } from '../findings/suggestions'
import { useMessages } from '../i18n'
import { ScoreBadge, ScorePanel } from './Score'
import { useStore } from '../state/store'
import type { Category, Finding, TermTarget } from '../types'
import { truncate, withCurrentSpans } from './findingList'

const NO_HELD_BACK: never[] = []
const NO_ADVICE: string[] = []

type OpenTerm = (target: TermTarget) => void

/** Without `onOpenTerm` the term of a finding is plain text. */
export function Sidebar({ onOpenTerm }: { onOpenTerm?: OpenTerm }) {
  const tracked = useStore((s) => s.tracked)
  const selectedId = useStore((s) => s.selectedId)
  const checkPhase = useStore((s) => s.checkPhase)
  const llmError = useStore((s) => s.llmError)
  const llmEffective = useStore((s) => s.llmEffective)
  const user = useStore((s) => s.user)
  const docChars = useStore((s) => s.docChars)
  const severityFilter = useStore((s) => s.severityFilter)
  const setSeverityFilter = useStore((s) => s.setSeverityFilter)
  const sourceFilter = useStore((s) => s.sourceFilter)
  const setSourceFilter = useStore((s) => s.setSourceFilter)
  const m = useMessages()
  const [collapsed, setCollapsed] = useState<Set<Category>>(new Set())
  const [scoreOpen, setScoreOpen] = useState(false)

  const findings = useMemo(() => withCurrentSpans(tracked), [tracked])
  const counts = useMemo(() => countBySeverity(findings), [findings])
  const sourceCounts = useMemo(() => countBySourceGroup(findings), [findings])
  const groups = useMemo(
    () =>
      groupByCategory(
        filterBySourceGroup(filterBySeverity(findings, severityFilter), sourceFilter),
      ),
    [findings, severityFilter, sourceFilter],
  )
  const total = tracked.length
  const overLlm = user != null && docChars > user.limits.max_llm_document_chars
  const overDoc = user != null && docChars > user.limits.max_document_chars
  const skipNotice = skipNoticeText(llmEffective?.skipped, user, m)

  // A newly selected finding (e.g. clicked in the editor) must be visible:
  // clear a severity filter that hides it and un-collapse its category; the
  // row itself then scrolls into view (FindingRow).
  const handledSelection = useRef<string | null>(null)
  useEffect(() => {
    if (selectedId === handledSelection.current) return
    handledSelection.current = selectedId
    if (!selectedId) return
    const finding = findings.find((f) => f.id === selectedId)
    if (!finding) return
    if (severityFilter && finding.severity !== severityFilter) {
      setSeverityFilter(null)
    }
    if (sourceFilter && sourceGroupOf(finding.source) !== sourceFilter) {
      setSourceFilter(null)
    }
    setCollapsed((old) => {
      if (!old.has(finding.category)) return old
      const next = new Set(old)
      next.delete(finding.category)
      return next
    })
  }, [selectedId, findings, severityFilter, setSeverityFilter, sourceFilter, setSourceFilter])

  function toggle(category: Category) {
    setCollapsed((old) => {
      const next = new Set(old)
      if (next.has(category)) next.delete(category)
      else next.add(category)
      return next
    })
  }

  return (
    <aside className="sidebar">
      <div className="sidebar-top">
        <div className="sidebar-header">
          <h2>
            {m.findings} <span className="count-badge">{total}</span>
            <ScoreBadge open={scoreOpen} onToggle={() => setScoreOpen(!scoreOpen)} />
          </h2>
          <div className="check-status-slot">
            {checkPhase !== 'idle' && <CheckStatus phase={checkPhase} />}
          </div>
        </div>
        {scoreOpen && <ScorePanel />}
        {total > 0 && (
          <div className="severity-filter">
            {SEVERITIES.map((severity) => (
              <button
                key={severity}
                className={`severity-filter-button severity-${severity}${
                  severityFilter === severity ? ' active' : ''
                }`}
                title={
                  severityFilter === severity
                    ? m.showAllFindings
                    : m.showOnlySeverity(severity)
                }
                onClick={() =>
                  setSeverityFilter(severityFilter === severity ? null : severity)
                }
              >
                {m.severityCount(severity, counts[severity])}
              </button>
            ))}
          </div>
        )}
        {total > 0 && (
          <div className="source-filter">
            {SOURCE_GROUPS.map((group) => (
              <button
                key={group}
                className={`source-filter-button${
                  sourceFilter === group ? ' active' : ''
                }`}
                title={
                  sourceFilter === group ? m.showAllFindings : m.showOnlySource(group)
                }
                onClick={() =>
                  setSourceFilter(sourceFilter === group ? null : group)
                }
              >
                {m.sourceGroupCount(group, sourceCounts[group])}
              </button>
            ))}
          </div>
        )}
      </div>
      <div
        className={
          'char-count' +
          (overDoc ? ' char-count--over-doc' : overLlm ? ' char-count--over-llm' : '')
        }
      >
        {m.charCount(docChars)}
        {overDoc ? ` — ${m.charCountOverDoc}` : overLlm ? ` — ${m.charCountOverLlm}` : ''}
      </div>
      {llmError && (
        <div className="llm-error" role="status">
          {llmError}
        </div>
      )}
      {llmEffective?.degraded && !llmEffective.skipped && (
        <div className="llm-note" role="status">
          {m.llmDegraded(
            effectiveLabel(llmEffective.effective, m),
            effectiveLabel(llmEffective.requested, m),
          )}
        </div>
      )}
      {skipNotice && (
        <div className="llm-note" role="status">
          {skipNotice}
        </div>
      )}
      {total === 0 && checkPhase === 'idle' && (
        <p className="all-clear">{m.allClear}</p>
      )}
      {total > 0 && groups.length === 0 && (severityFilter || sourceFilter) && (
        <p className="all-clear">{m.noFilterMatch}</p>
      )}
      {groups.map((group) => (
        <section key={group.category} className="category-group">
          <button className="category-title" onClick={() => toggle(group.category)}>
            <span className={`category-dot fw-${group.category}`} />
            {m.categoryName(group.category)}
            <span className="count-badge">{group.findings.length}</span>
            <span className="chevron">{collapsed.has(group.category) ? '▸' : '▾'}</span>
          </button>
          {!collapsed.has(group.category) &&
            group.findings.map((finding) => (
              <FindingRow
                key={finding.id}
                finding={finding}
                selected={finding.id === selectedId}
                onOpenTerm={onOpenTerm}
              />
            ))}
        </section>
      ))}
    </aside>
  )
}

function CheckStatus({ phase }: { phase: 'fast' | 'llm' }) {
  const startedAt = useStore((s) => s.llmStartedAt)
  const tokens = useStore((s) => s.llmTokens)
  const m = useMessages()
  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    if (phase !== 'llm') return
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [phase])

  const label =
    phase === 'llm' && startedAt !== null
      ? llmStatusLabel(now - startedAt, tokens, m)
      : m.fastChecking
  return (
    <span className="check-status">
      <span className="sparkle">✳</span> {label}
    </span>
  )
}

function FindingRow({
  finding,
  selected,
  onOpenTerm,
}: {
  finding: Finding
  selected: boolean
  onOpenTerm?: OpenTerm
}) {
  const m = useMessages()
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (selected) ref.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [selected])
  // Apply-in-flight guard (Copilot round 5): shared by SuggestionArea (and
  // its held-back list) and RewriteArea (and its held-back list) for this
  // one finding, since an async applySuggestion/applyRewrite left every
  // apply control enabled while it was pending — a double-click (or a
  // suggestion apply racing a rewrite apply on the same finding) could
  // enqueue a second replacement against the same expectedText; the first
  // succeeds, the duplicate is refused, and that refusal's embedReplaceFailed
  // then renders on top of the successful outcome. Local state (not the
  // store) is the smallest fix: both areas are siblings rendered only for
  // the selected finding, so one flag here covers all of their controls.
  const [applyPending, setApplyPending] = useState(false)
  return (
    <div
      ref={ref}
      className={`finding-row${selected ? ' selected' : ''}`}
      onClick={() => getDocumentPort().selectFinding(selected ? null : finding.id)}
    >
      <div className="finding-quote">
        “{truncate(finding.span.text, 60)}”
        <span className={`severity severity-${finding.severity}`}>
          {m.severityName(finding.severity)}
        </span>
      </div>
      {selected && (
        <div className="finding-detail">
          <p className="finding-message">{finding.message}</p>
          <FindingSource finding={finding} onOpenTerm={onOpenTerm} />
          <SuggestionArea
            finding={finding}
            applyPending={applyPending}
            setApplyPending={setApplyPending}
          />
          <RewriteArea
            finding={finding}
            applyPending={applyPending}
            setApplyPending={setApplyPending}
          />
        </div>
      )}
    </div>
  )
}

function FindingSource({ finding, onOpenTerm }: { finding: Finding; onOpenTerm?: OpenTerm }) {
  const m = useMessages()
  const { source, rule_id, term } = finding
  const domain = useStore((s) => s.domains.find((d) => d.id === term?.domain_id))
  const name = m.sourceName(source)
  if (!term) {
    // The rule id of a terminology finding holds a unique id, nothing to read.
    const readable = source === 'terminology' ? null : rule_id
    return <p className="finding-source">{readable ? `${name} · ${readable}` : name}</p>
  }
  const matched = m.matchedTerm(truncate(term.text, 60), m.statusName(term.usage_status))
  const label = domain ? `${matched} · ${domain.name}` : matched
  return (
    <p className="finding-source">
      {name} ·{' '}
      {domain && onOpenTerm ? (
        <button
          type="button"
          className="link-button"
          onClick={(event) => {
            event.stopPropagation()
            onOpenTerm({
              uid: term.uid,
              text: term.text,
              domainId: domain.id,
              domainName: domain.name,
            })
          }}
        >
          {label}
        </button>
      ) : (
        label
      )}
    </p>
  )
}

function SuggestionArea({
  finding,
  applyPending,
  setApplyPending,
}: {
  finding: Finding
  applyPending: boolean
  setApplyPending: (pending: boolean) => void
}) {
  const m = useMessages()
  const extras = useStore((s) => s.extraSuggestions)
  const pending = useStore((s) => s.suggestPendingId === finding.id)
  const anyPending = useStore(
    (s) => s.suggestPendingId !== null || s.rewritePendingId !== null,
  )
  const error = useStore((s) => s.suggestErrors[finding.id])
  const heldBack = useStore((s) => s.suggestHeldBack[finding.id]) ?? NO_HELD_BACK
  const fetchedAdvice = useStore((s) => s.suggestAdvice[finding.id]) ?? NO_ADVICE
  const suggestions = effectiveSuggestions(finding, extras)
  const fetched = finding.id in extras
  const advice = [...finding.advice, ...fetchedAdvice]

  // Guarded on `applyPending` itself, not just the disabled attribute on the
  // triggering button: a raw double-click can dispatch its second event
  // before React has committed the disabled state, so the primary defence
  // (disabled) is backed by this in-handler check (matches
  // AccountMenu.tsx's `pending` guard on its submit handler).
  function apply(text: string) {
    if (applyPending) return
    setApplyPending(true)
    void getDocumentPort()
      .applySuggestion(finding.id, text)
      .then((result) => {
        // 'not-found' stays silent (matches today's behavior — the
        // finding is just gone). 'refused' (embed only: the host
        // declined or timed out) must not be swallowed, or the
        // user is left staring at a suggestion that silently did
        // nothing — the cached suggestions stay on screen (unlike
        // RewriteArea, which clears its rewrite) since there is
        // nothing stale about them to force a re-fetch over.
        if (result === 'refused') {
          useStore.getState().setSuggestError(finding.id, m.embedReplaceFailed)
        }
      })
      .finally(() => setApplyPending(false))
  }

  const baseForm = finding.suggestions_base_form === true
  const buttons = suggestions.map((suggestion) => (
    <button
      key={suggestion}
      className="suggestion-button"
      disabled={applyPending}
      onClick={(event) => {
        event.stopPropagation()
        apply(suggestion)
      }}
    >
      <SuggestionText text={suggestion} />
    </button>
  ))
  const errorNote = error && (
    <p className="suggest-error" role="status">
      {error}
    </p>
  )

  const baseFormAwaitingFetch = baseForm && !fetched
  const fetchFoundNothing = baseForm && fetched && extras[finding.id].length === 0
  if (suggestions.length > 0 && !baseFormAwaitingFetch) {
    return (
      <div className="suggestions">
        {buttons}
        {baseForm && <p className="advice-note">{m.baseFormSuggestionNote}</p>}
        {fetchFoundNothing && <p className="suggest-status">{m.noReplacement}</p>}
        {errorNote}
        <AdviceNotes notes={advice} />
      </div>
    )
  }
  if (pending && !baseForm) {
    return <p className="suggest-status">✨ {m.askingLlm}</p>
  }
  if (fetched) {
    return (
      <div className="suggestions">
        <p className="suggest-status">{m.noReplacement}</p>
        <AdviceNotes notes={advice} />
      </div>
    )
  }
  return (
    <div className="suggestions">
      {buttons}
      {baseForm && <p className="advice-note">{m.baseFormSuggestionNote}</p>}
      {pending ? (
        <p className="suggest-status">✨ {m.askingLlm}</p>
      ) : (
        <button
          className="suggestion-button suggest-fix"
          disabled={anyPending}
          onClick={(event) => {
            event.stopPropagation()
            void fetchSuggestions(finding.id)
          }}
        >
          ✨ {error ? m.retrySuggestion : m.suggestFix}
        </button>
      )}
      {errorNote}
      {error && heldBack.length > 0 && (
        <HeldBackList
          candidates={heldBack}
          disabled={applyPending}
          onApply={(text) => apply(text)}
        />
      )}
      <AdviceNotes notes={advice} />
    </div>
  )
}

function SuggestionText({ text }: { text: string }) {
  const mark = (
    <span className="space-mark" aria-hidden="true">
      ␣
    </span>
  )
  return (
    <>
      {text.startsWith(' ') && mark}
      {text.replace(/^ | $/g, '')}
      {text.endsWith(' ') && mark}
    </>
  )
}

function HeldBackList({
  candidates,
  onApply,
  disabled,
}: {
  candidates: HeldBackSuggestion[]
  onApply: (text: string) => void
  disabled: boolean
}) {
  const m = useMessages()
  const [revealed, setRevealed] = useState(false)
  if (!revealed) {
    return (
      <button
        className="suggestion-button show-held-back"
        onClick={(event) => {
          event.stopPropagation()
          setRevealed(true)
        }}
      >
        {m.showHeldBack(candidates.length)}
      </button>
    )
  }
  return (
    <>
      {candidates.map((candidate) => (
        <div key={candidate.text} className="held-back-option">
          <button
            className="suggestion-button held-back"
            disabled={disabled}
            onClick={(event) => {
              event.stopPropagation()
              onApply(candidate.text)
            }}
          >
            {candidate.text}
          </button>
          <p className="held-back-reason">{heldBackReason(candidate, m)}</p>
        </div>
      ))}
    </>
  )
}

function AdviceNotes({ notes }: { notes: string[] }) {
  if (notes.length === 0) return null
  return (
    <>
      {notes.map((note) => (
        <p key={note} className="advice-note">
          💡 {note}
        </p>
      ))}
    </>
  )
}

function RewriteArea({
  finding,
  applyPending,
  setApplyPending,
}: {
  finding: Finding
  applyPending: boolean
  setApplyPending: (pending: boolean) => void
}) {
  const m = useMessages()
  const rewrite = useStore((s) => s.rewrites[finding.id])
  const pending = useStore((s) => s.rewritePendingId === finding.id)
  const anyPending = useStore(
    (s) => s.suggestPendingId !== null || s.rewritePendingId !== null,
  )
  const error = useStore((s) => s.rewriteErrors[finding.id])
  const heldBack = useStore((s) => s.rewriteHeldBack[finding.id])
  const advice = useStore((s) => s.rewriteAdvice[finding.id]) ?? NO_ADVICE

  // See SuggestionArea's `apply` for why this checks `applyPending` itself
  // rather than relying solely on the disabled button.
  async function apply(option: string) {
    if (!rewrite || applyPending) return
    setApplyPending(true)
    try {
      const result = await getDocumentPort().applyRewrite(finding.id, rewrite.original, option)
      if (result !== 'ok') {
        const store = useStore.getState()
        store.setRewrite(finding.id, null)
        // 'not-found' (the sentence changed since the rewrite was fetched)
        // keeps the existing message; 'refused' (embed only: the host
        // declined or timed out) gets the embed-specific one instead.
        store.setRewriteError(
          finding.id,
          result === 'refused' ? m.embedReplaceFailed : m.sentenceChangedRewriteAgain,
        )
      }
    } finally {
      setApplyPending(false)
    }
  }

  async function applyHeldBack(option: string) {
    if (!heldBack || applyPending) return
    setApplyPending(true)
    try {
      const result = await getDocumentPort().applyRewrite(finding.id, heldBack.original, option)
      if (result !== 'ok') {
        const store = useStore.getState()
        store.setRewriteHeldBack(finding.id, null)
        store.setRewriteError(
          finding.id,
          result === 'refused' ? m.embedReplaceFailed : m.sentenceChangedRewriteAgain,
        )
      }
    } finally {
      setApplyPending(false)
    }
  }

  if (pending) {
    return <p className="suggest-status">↻ {m.rewriting}</p>
  }
  if (rewrite && rewrite.options.length > 0) {
    return (
      <div className="rewrites">
        {rewrite.options.map((option) => (
          <button
            key={option}
            className="rewrite-option"
            title={m.applyRewriteTitle}
            disabled={applyPending}
            onClick={(event) => {
              event.stopPropagation()
              void apply(option)
            }}
          >
            {option}
          </button>
        ))}
        <AdviceNotes notes={advice} />
      </div>
    )
  }
  if (rewrite) {
    return (
      <div className="rewrites">
        <p className="suggest-status">{m.noRewrite}</p>
        <AdviceNotes notes={advice} />
      </div>
    )
  }
  return (
    <div className="rewrites">
      <button
        className="suggestion-button suggest-fix"
        disabled={anyPending}
        onClick={(event) => {
          event.stopPropagation()
          void fetchRewrite(finding.id)
        }}
      >
        ↻ {error ? m.retryRewrite : m.rewriteSentence}
      </button>
      {error && (
        <p className="suggest-error" role="status">
          {error}
        </p>
      )}
      {error && heldBack && heldBack.candidates.length > 0 && (
        <HeldBackList
          candidates={heldBack.candidates}
          disabled={applyPending}
          onApply={applyHeldBack}
        />
      )}
      <AdviceNotes notes={advice} />
    </div>
  )
}
