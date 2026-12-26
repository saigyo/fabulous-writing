import re
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import cache, cached_property
from itertools import accumulate
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

from app.checkers.addresses import address_spans
from app.checkers.cjk_compounds import compound_matchers, compound_matches
from app.checkers.compounds import is_compound_of, is_word
from app.checkers.japanese_spellings import SpellingHit, spelling_hits, spelling_index
from app.checkers.replacement_forms import Generated, article_adjusted, generate
from app.checkers.surroundings import Surroundings, in_capital_letters, without_sharp_s
from app.checkers.term_forms import (
    INFLECTION_LANGUAGES,
    TERM_FORMS,
    TermForms,
    accepts_pos,
    base_form,
    base_forms,
    compute_term_forms,
    head,
    part_of_speech_of,
    stem_dictionary,
)
from app.checkers.token_matching import (
    MATCHERS,
    PlainMatchers,
    TokenMatchers,
    phrase_matches,
    without_overlaps,
)
from app.core.models import Category, Finding, Language, MatchedTerm, Severity, Source, Span
from app.nlp.analysis import TextAnalysis
from app.nlp.dictionaries import MAX_LOOKUP_WORD, hunspell
from app.services.terminology import (
    ConceptTerm,
    LanguageSection,
    PartOfSpeech,
    TerminologyStore,
    UsageStatus,
    is_enforced,
)

if TYPE_CHECKING:
    from app.nlp.registry import NlpRegistry

# Matched on the tokens of the language's tokenizer (or substrings without a
# model); the other languages are matched on the plain word split.
CJK_LANGUAGES = {Language.JA, Language.ZH}
COMPOUND_LANGUAGES = CJK_LANGUAGES | {Language.DE}

# Positions where an initial capital is conventional: text start, after
# sentence-ending punctuation (+ optional closing quotes/brackets), or after
# a newline (optionally followed by markdown structure characters).
#
# Scanned backwards rather than matched with the equivalent regex
#   re.compile(r'(?:^|[.!?…]["\')\]]*\s+|\n[\s>#*+-]*)$').search(text, 0, start)
# which is quadratic in the document length: `search` retries at every start
# position and each attempt re-scans the trailing whitespace run to reach the
# `$` anchor. Measured on a document of newlines: 4k -> 33 ms, 8k -> 129 ms,
# 16k -> 510 ms, i.e. ~20 s at 100k — and this runs once per term match, so a
# single crafted request could pin a CPU core (CodeQL py/polynomial-redos).
# The scan below only ever touches the trailing run, so it is linear.
_SENTENCE_PUNCTUATION = ".!?…"
_CLOSING_MARKS = "\"')]"
_MARKDOWN_STRUCTURE = ">#*+-"


def _sentence_start(text: str, start: int) -> bool:
    if start == 0:
        return True
    # A newline followed only by whitespace or markdown structure characters.
    # The newline is tracked during the walk rather than tested afterwards
    # with `"\n" in text[index:start]`, which would copy the whole trailing
    # run — needless allocation on attacker-supplied text.
    index = start
    saw_newline = False
    while index > 0:
        char = text[index - 1]
        if char == "\n":
            saw_newline = True
        elif not (char.isspace() or char in _MARKDOWN_STRUCTURE):
            break
        index -= 1
    if saw_newline:
        return True
    # Sentence-ending punctuation, optional closing quotes/brackets, then at
    # least one whitespace character.
    index = start
    while index > 0 and text[index - 1].isspace():
        index -= 1
    if index == start:
        return False
    while index > 0 and text[index - 1] in _CLOSING_MARKS:
        index -= 1
    return index > 0 and text[index - 1] in _SENTENCE_PUNCTUATION


def _casing_ok(text: str, start: int, matched: str, term_text: str) -> bool:
    if matched == term_text:
        return True
    capitalized = term_text[0].upper() + term_text[1:]
    return matched == capitalized and _sentence_start(text, start)


def _range_test(ranges: Iterable[tuple[int, int]]) -> Callable[[int, int], bool]:
    merged: list[list[int]] = []
    for start, end in sorted(ranges):
        if merged and start < merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    starts = [start for start, _ in merged]

    def overlaps(start: int, end: int) -> bool:
        index = bisect_right(starts, end - 1) - 1
        return index >= 0 and merged[index][1] > start

    return overlaps


class _Occurrence(NamedTuple):
    """Where an approved term stands; `written` if not only in an inflected form."""

    start: int
    end: int
    term: ConceptTerm
    written: bool


def _cover_test(
    occurrences: Iterable[_Occurrence],
) -> Callable[[int, int, bool, Callable[[_Occurrence], bool]], bool]:
    """covered(start, end, equal_counts, protects): an occurrence that `protects`
    accepts contains start..end; an equal one only counts if asked."""
    ordered = sorted(occurrences, key=lambda o: (o.start, o.end))
    starts = [o.start for o in ordered]
    reach = list(accumulate((o.end for o in ordered), max))
    # For each occurrence the nearest earlier one that ends later, or -1.
    longer_before: list[int] = []
    open_ones: list[tuple[int, int]] = []
    for index, occurrence in enumerate(ordered):
        end = occurrence.end
        while open_ones and open_ones[-1][0] <= end:
            open_ones.pop()
        longer_before.append(open_ones[-1][1] if open_ones else -1)
        open_ones.append((end, index))

    def covered(
        start: int, end: int, equal_counts: bool, protects: Callable[[_Occurrence], bool]
    ) -> bool:
        index = bisect_right(starts, start) - 1
        while index >= 0 and reach[index] >= end:
            found = ordered[index]
            if found.end < end:
                # nothing between here and the next longer one reaches further
                index = longer_before[index]
                continue
            if (found.start < start or found.end > end or equal_counts) and protects(found):
                return True
            index -= 1
        return False

    return covered


def _overlap_test(findings: list[Finding]) -> Callable[[Finding], bool]:
    overlaps = _range_test((f.span.start, f.span.end) for f in findings)
    return lambda finding: overlaps(finding.span.start, finding.span.end)


def _lower_rank_test(
    findings: list[tuple[Finding, int]], key: Callable[[Finding], Any]
) -> Callable[[Finding, int], bool]:
    groups: dict[Any, dict[int, list[Finding]]] = {}
    for finding, rank in findings:
        groups.setdefault(key(finding), {}).setdefault(rank, []).append(finding)
    tests = {
        group: {rank: _overlap_test(members) for rank, members in by_rank.items()}
        for group, by_rank in groups.items()
    }

    def beaten(finding: Finding, rank: int) -> bool:
        return any(
            test(finding) for lower, test in tests[key(finding)].items() if lower < rank
        )

    return beaten


def _longest_preferred(whole: list[Finding], inside: list[Finding]) -> list[Finding]:
    """The other spellings of preferred terms without those within a longer one,
    and those in compounds without the ones that overlap a whole word."""
    longest: set[tuple[int, int]] = set()
    reach = -1
    spans = {(f.span.start, f.span.end) for f in whole}
    for start, end in sorted(spans, key=lambda span: (span[0], -span[1])):
        if end > reach:
            longest.add((start, end))
            reach = end
    hits_whole = _overlap_test(whole)
    return [f for f in whole if (f.span.start, f.span.end) in longest] + [
        f for f in inside if not hits_whole(f)
    ]


def _resolve_overlaps(
    status: list[tuple[Finding, int]],
    casing: list[Finding],
    preferred: Sequence[Finding] = (),
    preferred_inside: Sequence[Finding] = (),
) -> list[Finding]:
    same_term = _lower_rank_test(status, lambda f: f.rule_id)
    status = [(f, rank) for f, rank in status if not same_term(f, rank)]
    hits_error = _overlap_test([f for f, _ in status if f.severity == Severity.ERROR])
    status = [(f, rank) for f, rank in status if f.severity == Severity.ERROR or not hits_error(f)]
    same_severity = _lower_rank_test(status, lambda f: f.severity)
    kept = [f for f, rank in status if not same_severity(f, rank)]
    hits_kept = _overlap_test(kept)
    casing, whole, inside = (
        [f for f in findings if not hits_kept(f)]
        for findings in (casing, preferred, preferred_inside)
    )
    return kept + casing + _longest_preferred(whole, inside)


_SEVERITY = {UsageStatus.FORBIDDEN: Severity.ERROR, UsageStatus.DEPRECATED: Severity.WARNING}


@dataclass(frozen=True)
class _Entry:
    reported: list[ConceptTerm]
    inflected: list[ConceptTerm]
    compounded: list[ConceptTerm]
    spelled: list[ConceptTerm]
    approved: list[ConceptTerm]
    accepted: frozenset[str]
    replacements: list[str]
    replacement_terms: list[ConceptTerm]
    definition: str
    order: tuple[bool, str]

    @cached_property
    def accepted_in_capitals(self) -> frozenset[str]:
        return frozenset(
            without_sharp_s(in_capital_letters(_plain_term(text))) for text in self.accepted
        )


def _by_text(terms: list[ConceptTerm]) -> list[ConceptTerm]:
    return sorted(terms, key=lambda t: (t.text.casefold(), t.text))


_WHITESPACE = re.compile(r"\s+")


def _one_space(text: str) -> str:
    return _WHITESPACE.sub(" ", text)


def _plain_term(text: str) -> str:
    return _one_space(text.strip())


class _Spelling(NamedTuple):
    """How a hit about spelling is written, with whitespace made single."""

    written: str
    # without a capital that only the sentence start gave it
    matched: str
    stored: str


def _spelling(text: str, finding: Finding, term_text: str) -> _Spelling:
    written = _one_space(finding.span.text)
    stored = _plain_term(term_text)
    matched = written
    if stored[0].islower() and _sentence_start(text, finding.span.start):
        matched = matched[0].lower() + matched[1:]
    return _Spelling(written, matched, stored)


def _protector(
    spelling: _Spelling | None, plain: Callable[[str], str], fold: Callable[[str], str]
) -> Callable[[_Occurrence], bool]:
    """Whether an occurrence protects a hit; `spelling` for a hit about spelling."""

    def protects(occurrence: _Occurrence) -> bool:
        if spelling is None or (occurrence.written and occurrence.term.case_sensitive):
            return True
        text = plain(occurrence.term.text)
        if spelling.written in text:
            return True
        folded = fold(text)
        return not any(
            word not in text and word.casefold() in folded
            for word in (spelling.matched, spelling.stored)
        )

    return protects


def _is_single_word(text: str) -> bool:
    return not any(char.isspace() for char in text) and "-" not in text


def _lower(text: str) -> str:
    """`lower` that keeps every position: only "İ" would become two characters."""
    return text.replace("İ", "i").lower()


def _entry(section: LanguageSection) -> _Entry | None:
    enforced = [t for t in section.terms if is_enforced(t.process_status)]
    preferred = [t for t in enforced if t.usage_status == UsageStatus.PREFERRED]
    admitted = [t for t in enforced if t.usage_status == UsageStatus.ADMITTED]
    reported = [t for t in enforced if t.usage_status in _SEVERITY]
    inflected = (
        [t for t in reported if t.match_inflections]
        if section.language in INFLECTION_LANGUAGES
        else []
    )
    compounded = (
        [t for t in reported if t.match_compounds and _is_single_word(t.text)]
        if section.language in COMPOUND_LANGUAGES
        else []
    )
    spelled = (
        [t for t in preferred + reported if t.match_spellings]
        if section.language == Language.JA
        else []
    )
    approved = _by_text(preferred) + _by_text(admitted)
    if not reported and not approved:
        return None
    accepted = frozenset(t.text for t in preferred + admitted)
    replacement_terms = _by_text(preferred) or _by_text(admitted)
    replacements = [t.text for t in replacement_terms]
    order = (not preferred, replacements[0] if preferred else "")
    return _Entry(
        reported,
        inflected,
        compounded,
        spelled,
        approved,
        accepted,
        replacements,
        replacement_terms,
        section.definition,
        order,
    )


def _finding(
    term: ConceptTerm,
    severity: Severity,
    message: str,
    suggestions: list[str],
    matched: str,
    start: int,
    end: int,
) -> Finding:
    return Finding(
        category=Category.TERMINOLOGY,
        severity=severity,
        source=Source.TERMINOLOGY,
        rule_id=f"terminology.{term.uid}",
        message=message,
        span=Span(start=start, end=end, text=matched),
        suggestions=suggestions,
    )


def _message(*parts: str) -> str:
    return " ".join(part for part in parts if part)


def _status_finding(
    entry: _Entry,
    term: ConceptTerm,
    matched: str,
    start: int,
    end: int,
    *,
    quoted: str | None = None,
) -> Finding:
    shown = matched if quoted is None else quoted
    if entry.replacements:
        replacements = " or ".join(f"'{text}'" for text in entry.replacements)
        lead = f"Use {replacements} instead of '{shown}'."
    else:
        lead = f"'{shown}' is {term.usage_status.value}."
    message = _message(lead, term.status_reason, entry.definition)
    return _finding(
        term, _SEVERITY[term.usage_status], message, list(entry.replacements), matched, start, end
    )


class _BaseFormHit(NamedTuple):
    term: ConceptTerm
    span: Any
    sequence: tuple[str, ...]
    via_dictionary: bool = False
    forms: TermForms | None = None


def _is_inflected(hit: _BaseFormHit) -> bool:
    return hit.span.text.casefold() != hit.term.text.casefold() and any(
        token.text.casefold() != element for token, element in zip(hit.span, hit.sequence)
    )


# A finding, and the finding with its original span if the span grew.
_Pair = tuple[Finding, Finding | None]


def _one_span(finding: Finding, forms: list[Generated | None], text: str) -> _Pair:
    own = (finding.span.start, finding.span.end)
    spans = {(form.start, form.end) for form in forms if form is not None}
    if all(form is not None for form in forms) and len(spans) == 1 and own not in spans:
        ((start, end),) = spans
        grown = finding.model_copy(
            update={
                "span": Span(start=start, end=end, text=text[start:end]),
                "suggestions": [form.text for form in forms if form is not None],
                "suggestions_base_form": False,
            }
        )
        return grown, finding
    finding.suggestions = [
        form.text if form is not None and (form.start, form.end) == own else base
        for form, base in zip(forms, finding.suggestions)
    ]
    return finding, None


def _article_finding(finding: Finding, text: str) -> _Pair:
    start, end = finding.span.start, finding.span.end
    forms: list[Generated | None] = [
        article_adjusted(text, start, end, base) for base in finding.suggestions
    ]
    return _one_span(finding, forms, text)


def _base_form_finding(
    entry: _Entry,
    hit: _BaseFormHit,
    *,
    text: str,
    language: Language,
    nlp: "NlpRegistry",
    dictionary: Any | None,
) -> _Pair:
    span = hit.span
    finding = _status_finding(entry, hit.term, span.text, span.start_char, span.end_char)
    if not finding.suggestions:
        return finding, None
    if not _is_inflected(hit):
        return _article_finding(finding, text) if language == Language.EN else (finding, None)
    if hit.via_dictionary:
        finding.suggestions_base_form = True
        return finding, None
    forms = [
        generate(hit, replacement, text=text, language=language, nlp=nlp, dictionary=dictionary)
        for replacement in entry.replacement_terms
    ]
    return _generated_finding(finding, forms, text)


def _generated_finding(finding: Finding, forms: list[Generated | None], text: str) -> _Pair:
    own = (finding.span.start, finding.span.end)
    finding.suggestions_base_form = any(
        form is None or (form.start, form.end) != own for form in forms
    )
    return _one_span(finding, forms, text)


def _fitted(
    pairs: list[_Pair], owner: Mapping[str, tuple[_Entry, ConceptTerm]], around: Surroundings
) -> list[_Pair]:
    """Fits the suggestions to the surrounding text and drops the hits that
    are an approved term written in capitals."""
    kept: list[_Pair] = []
    for finding, fallback in pairs:
        entry, term = owner[finding.rule_id]
        hit = (fallback or finding).span
        capitals = around.in_capitals(hit.start, hit.end, term.text)
        if capitals:
            # An inflected or compound hit does not equal the approved term itself.
            written = (hit.text, _plain_term(term.text).upper())
            if not entry.accepted_in_capitals.isdisjoint(map(without_sharp_s, written)):
                continue
        for found in filter(None, (finding, fallback)):
            suggestions = found.suggestions
            if capitals:
                suggestions = map(in_capital_letters, suggestions)
            found.suggestions = list(
                dict.fromkeys(
                    around.spaced(found.span.start, found.span.end, s) for s in suggestions
                )
            )
        kept.append((finding, fallback))
    return kept


def _taken_back(pairs: list[_Pair], others: Sequence[Finding]) -> list[_Pair]:
    originals = [fallback or finding for finding, fallback in pairs]
    overlaps = _range_test((f.span.start, f.span.end) for f in [*originals, *others])

    def added_overlaps(grown: Finding, original: Finding) -> bool:
        added = ((grown.span.start, original.span.start), (original.span.end, grown.span.end))
        return any(start < end and overlaps(start, end) for start, end in added)

    kept: list[_Pair] = []
    for finding, fallback in pairs:
        if fallback is not None and added_overlaps(finding, fallback):
            kept.append((fallback, None))
        else:
            kept.append((finding, fallback))
    return kept


def taken_back_across(
    per_domain: list[list[Finding]], fallbacks: dict[str, Finding]
) -> list[list[Finding]]:
    """Reading 45 across the domains of one request, whatever their order.

    `fallbacks` maps the id of a finding whose span grew to the finding with
    its original span.
    """
    pairs = [[(f, fallbacks.get(f.id)) for f in findings] for findings in per_domain]
    kept = iter(_taken_back([pair for group in pairs for pair in group], []))
    return [[next(kept)[0] for _ in group] for group in pairs]


def _head_via_dictionary(span: Any, sequence: tuple[str, ...], language: Language) -> bool:
    token = head(span, language)
    return sequence[token.i - span.start] != base_form(token)


class _TrieNode:
    __slots__ = ("children", "ends")

    def __init__(self) -> None:
        self.children: dict[str, _TrieNode] = {}
        self.ends: list[tuple[int, int, tuple[str, ...]]] = []


def _base_form_hits(
    doc: Any,
    language: Language,
    terms: Sequence[ConceptTerm],
    nlp: "NlpRegistry",
    dictionary: Any | None,
    term_forms: Callable[
        ["NlpRegistry", Language, ConceptTerm, Any | None], TermForms
    ] = TERM_FORMS.get,
) -> Iterator[_BaseFormHit]:
    root = _TrieNode()
    all_forms = [term_forms(nlp, language, term, dictionary) for term in terms]
    for index, forms_of_term in enumerate(all_forms):
        for rank, sequence in enumerate(forms_of_term.sequences):
            if sequence:
                node = root
                for element in sequence:
                    child = node.children.get(element)
                    if child is None:
                        child = node.children[element] = _TrieNode()
                    node = child
                node.ends.append((index, rank, sequence))
    if not root.children:
        return
    forms = [base_forms(token, dictionary) for token in doc]
    for start in range(len(forms)):
        # A span that several sequences of a term match is one hit; the
        # pipeline's reading of its head is preferred, then the earlier sequence.
        found: dict[tuple[int, int], tuple[bool, int, tuple[str, ...]]] = {}
        pending = [(root, start)]
        while pending:
            node, end = pending.pop()
            for index, rank, sequence in node.ends:
                choice = (_head_via_dictionary(doc[start:end], sequence, language), rank, sequence)
                if (index, end) not in found or choice < found[index, end]:
                    found[index, end] = choice
            if node.children and end < len(forms):
                for form in forms[end]:
                    child = node.children.get(form)
                    if child is not None:
                        pending.append((child, end + 1))
        for (index, end), (via_dictionary, _, sequence) in sorted(found.items()):
            yield _BaseFormHit(
                terms[index], doc[start:end], sequence, via_dictionary, all_forms[index]
            )


def _guard_ok(hit: _BaseFormHit, text: str, language: Language) -> bool:
    if hit.via_dictionary:
        return _dictionary_hit_ok(hit, text, language)
    return accepts_pos(hit.term.part_of_speech, head(hit.span, language).pos_, language)


def _dictionary_hit_ok(hit: _BaseFormHit, text: str, language: Language) -> bool:
    # A stem can come from a derivation ("Leitung" gives "leiten"). German
    # nouns are capitalised, which separates them where the tagger is wrong;
    # elsewhere the head's tag must fit the term's part of speech, except at a
    # sentence start, where taggers misread imperatives ("Supprime").
    token = head(hit.span, language)
    if language == Language.DE:
        first, wanted = token.text[0], hit.forms.written[token.i - hit.span.start][0]
        return first.isupper() == wanted.isupper() or (
            first.isupper() and wanted.islower() and _sentence_start(text, token.idx)
        )
    if _sentence_start(text, token.idx):
        return True
    part = hit.term.part_of_speech
    if part is None or part == PartOfSpeech.OTHER:
        part = hit.forms.lone_part
    return part not in (None, PartOfSpeech.OTHER) and accepts_pos(part, token.pos_, language)


def _stems(text: str) -> list[str]:
    folded = text.lower()
    return [folded, folded[:-1]] if folded.endswith("e") and len(folded) > 4 else [folded]


def _lower_lemma(token: Any) -> str:
    usable = token.lemma_ and any(char.isalnum() for char in token.text)
    return (token.lemma_ if usable else token.text).lower()


_CANDIDATE = re.compile(r"[^\W\d_]+")


def _compound_hits(
    text: str,
    terms: Sequence[ConceptTerm],
    word_test: Callable[[str], bool],
    doc: Any | None,
) -> Iterator[tuple[ConceptTerm, int, int]]:
    by_stem: dict[str, list[ConceptTerm]] = {}
    for term in terms:
        for stem in _stems(term.text):
            by_stem.setdefault(stem, []).append(term)
    if not by_stem:
        return
    lengths = {len(stem) for stem in by_stem}
    parts: dict[str, bool] = {}

    def remembered(part: str) -> bool:
        if part not in parts:
            parts[part] = word_test(part)
        return parts[part]

    verdicts: dict[tuple[int, str], bool] = {}
    tokens = {token.idx: token for token in doc} if doc is not None else {}
    for candidate in _CANDIDATE.finditer(text):
        written = candidate.group()
        token = tokens.get(candidate.start())
        forms = [written.lower()]
        if token is not None and token.text == written:
            forms.append(_lower_lemma(token))
        seen: set[int] = set()
        for form in dict.fromkeys(forms):
            if len(form) > MAX_LOOKUP_WORD:
                continue
            for position in range(len(form)):
                for length in lengths:
                    for term in by_stem.get(form[position : position + length], ()):
                        if id(term) in seen:
                            continue
                        key = (id(term), form)
                        if key not in verdicts:
                            verdicts[key] = is_compound_of(term.text, form, remembered)
                        if verdicts[key]:
                            seen.add(id(term))
                            yield term, candidate.start(), candidate.end()


def _compound_finding(
    entry: _Entry,
    term: ConceptTerm,
    matched: str,
    start: int,
    end: int,
    *,
    part: str | None = None,
) -> Finding:
    lead = f"'{matched}' contains '{term.text if part is None else part}'."
    if entry.replacements:
        quoted = " or ".join(f"'{text}'" for text in entry.replacements)
        lead = f"{lead} Use {quoted} instead."
    message = _message(lead, term.status_reason, entry.definition)
    return _finding(term, _SEVERITY[term.usage_status], message, [], matched, start, end)


@dataclass(frozen=True)
class TermHit:
    text: str
    start: int
    end: int
    part_of_speech: PartOfSpeech | None
    base_form: str
    # the other spelling of the term that was found
    spelling: str = ""


def _span_hit(text: str, start: int, end: int, span: Any | None, language: Language) -> TermHit:
    if span is None or language == Language.ZH:
        return TermHit(text, start, end, None, "")
    return TermHit(
        text,
        start,
        end,
        part_of_speech_of(head(span, language).pos_),
        " ".join(token.lemma_ for token in span),
    )


def _base_form_term_hit(hit: _BaseFormHit, language: Language) -> TermHit:
    span = hit.span
    if not hit.via_dictionary:
        return _span_hit(span.text, span.start_char, span.end_char, span, language)
    return TermHit(span.text, span.start_char, span.end_char, None, " ".join(hit.sequence))


def _exact_hits(analysis: TextAnalysis, term: ConceptTerm) -> list[TermHit]:
    text, language = analysis.text, analysis.language
    if language not in CJK_LANGUAGES:
        doc = analysis.analysed()
        (found,) = PlainMatchers([("LOWER", [term.text])]).hits(text)
        hits = without_overlaps(found, lambda hit: hit)
        return [
            _span_hit(
                text[start:end],
                start,
                end,
                doc.char_span(start, end, alignment_mode="expand") if doc is not None else None,
                language,
            )
            for _, start, end in hits
        ]
    pipeline = analysis.pipeline()
    if pipeline is None:
        haystack, needle = _lower(text), _lower(term.text)
        starts = [m.start() for m in re.finditer(f"(?={re.escape(needle)})", haystack)]
        return [
            TermHit(text[start : start + len(needle)], start, start + len(needle), None, "")
            for start in starts
        ]
    doc = analysis.tokens()
    spans = [
        doc[start:end]
        for _, start, end in phrase_matches(
            pipeline.vocab, doc, [pipeline.make_doc(term.text)], "LOWER"
        )
    ]
    return [_span_hit(s.text, s.start_char, s.end_char, s, language) for s in spans]


def _cjk_compound_hits(analysis: TextAnalysis, term: ConceptTerm) -> list[TermHit]:
    pipeline, language = analysis.pipeline(), analysis.language
    if pipeline is None or not _is_single_word(term.text):
        return []
    matchers = compound_matchers(pipeline, language, [], [term.text])
    doc = analysis.tokens()
    hits = []
    for match in compound_matches(matchers, doc, language):
        span = doc[match.start : match.end]
        hit = _span_hit(span.text, span.start_char, span.end_char, span, language)
        hits.append(_in_compound(hit))
    return hits


def _in_compound(hit: TermHit) -> TermHit:
    # The tag describes the whole compound, not the term in it.
    noun = hit.part_of_speech in (PartOfSpeech.NOUN, PartOfSpeech.PROPER_NOUN)
    return replace(hit, part_of_speech=PartOfSpeech.NOUN if noun else None)


def _spelling_term_hits(
    analysis: TextAnalysis, term: ConceptTerm, *, in_units: bool
) -> list[TermHit]:
    """The other spellings of a Japanese term, compared by tokens or by smaller units."""
    pipeline = analysis.pipeline()
    if pipeline is None or (in_units and not _is_single_word(term.text)):
        return []
    index = spelling_index(pipeline, [term.text], in_units=in_units)
    doc = analysis.tokens()
    hits = []
    for found in spelling_hits(pipeline, index, doc):
        span = doc[found.start : found.end]
        hit = _span_hit(span.text, span.start_char, span.end_char, span, analysis.language)
        hit = replace(hit, spelling=found.text)
        hits.append(_in_compound(hit) if found.inside else hit)
    return hits


def find_term(
    text: str,
    language: Language,
    term: ConceptTerm,
    *,
    nlp: "NlpRegistry | None",
    dictionaries_dir: Path | None,
) -> list[TermHit]:
    analysis = TextAnalysis(nlp, text, language)
    hits: list[TermHit] = []
    if nlp is not None and language in INFLECTION_LANGUAGES:
        doc = analysis.tokens() if language == Language.JA else analysis.analysed()
        if doc is not None:
            dictionary = stem_dictionary(language, dictionaries_dir)
            hits.extend(
                _base_form_term_hit(hit, language)
                for hit in _base_form_hits(
                    doc, language, [term], nlp, dictionary, compute_term_forms
                )
                if not hit.via_dictionary or _dictionary_hit_ok(hit, text, language)
            )
    hits.extend(_exact_hits(analysis, term))
    if hits:
        return sorted(hits, key=lambda hit: hit.start)
    if language == Language.JA:
        return (
            _spelling_term_hits(analysis, term, in_units=False)
            or _cjk_compound_hits(analysis, term)
            or _spelling_term_hits(analysis, term, in_units=True)
        )
    if language in CJK_LANGUAGES:
        return _cjk_compound_hits(analysis, term)
    dictionary = hunspell("de", dictionaries_dir) if language == Language.DE else None
    if dictionary is None or not _is_single_word(term.text):
        return []
    return [
        TermHit(text[start:end], start, end, PartOfSpeech.NOUN, text[start:end])
        for _, start, end in _compound_hits(
            text, [term], is_word(dictionary), analysis.analysed_if_ready()
        )
    ]


def _accepted(sections: list[LanguageSection]) -> tuple[frozenset[str], frozenset[str]]:
    terms = [
        t
        for section in sections
        for t in section.terms
        if is_enforced(t.process_status)
        and t.usage_status in (UsageStatus.PREFERRED, UsageStatus.ADMITTED)
    ]
    folded = frozenset(t.text.casefold() for t in terms if not t.case_sensitive)
    exact = frozenset(t.text for t in terms if t.case_sensitive)
    return folded, exact


def _is_accepted(text: str, accepted: tuple[frozenset[str], frozenset[str]]) -> bool:
    folded, exact = accepted
    return text.casefold() in folded or text in exact


def _case_ok(term: ConceptTerm, text: str, span: Any) -> bool:
    if not term.case_sensitive:
        return True
    first, wanted = span.text[0], term.text[0]
    return first == wanted or (
        first == wanted.upper() and wanted.islower() and _sentence_start(text, span.start_char)
    )


def _casing_finding(
    entry: _Entry, term: ConceptTerm, matched: str, start: int, end: int, quoted: str
) -> Finding:
    message = _message(f"Use '{term.text}' instead of '{quoted}'.", entry.definition)
    return _finding(term, Severity.ERROR, message, [term.text], matched, start, end)


def _spelling_finding(
    entry: _Entry, term: ConceptTerm, hit: SpellingHit, span: Any, *, text: str, nlp: "NlpRegistry"
) -> _Pair:
    found = (entry, term, span.text, span.start_char, span.end_char)
    preferred = term.usage_status == UsageStatus.PREFERRED
    if hit.inside:
        if not preferred:
            return _compound_finding(*found, part=hit.text), None
        lead = f"'{span.text}' contains '{hit.text}'. Use '{term.text}' instead."
        message = _message(lead, entry.definition)
        return _finding(term, Severity.ERROR, message, [], *found[2:]), None
    if hit.same_form:
        finding = _casing_finding(*found, span.text) if preferred else _status_finding(*found)
        return finding, None
    word = _BaseFormHit(term, span, tuple(token.lemma_.casefold() for token in span))
    if not preferred:
        return _base_form_finding(
            entry, word, text=text, language=Language.JA, nlp=nlp, dictionary=None
        )
    form = generate(
        word, term, text=text, language=Language.JA, nlp=nlp, dictionary=None, same_word=True
    )
    return _generated_finding(_casing_finding(*found, span.text), [form], text)


def _unchanged(text: str) -> str:
    return text


def _casing_findings(
    text: str,
    matches: Iterable[tuple[_Entry, ConceptTerm, str, int, int]],
    *,
    plain: bool = False,
) -> list[Finding]:
    matched_form, term_form = (_one_space, _plain_term) if plain else (_unchanged, _unchanged)
    accepted: dict[int, frozenset[str]] = {}
    groups: dict[tuple[int, int, int], list[tuple[_Entry, ConceptTerm, str, int, int]]] = {}
    for match in matches:
        entry, _, matched, start, end = match
        if id(entry) not in accepted:
            accepted[id(entry)] = frozenset(map(term_form, entry.accepted))
        if matched_form(matched) not in accepted[id(entry)]:
            groups.setdefault((id(entry), start, end), []).append(match)
    findings: list[Finding] = []
    for group in groups.values():
        entry, term, matched, start, end = group[0]
        quoted = matched_form(matched)
        if any(
            _casing_ok(text, start, quoted, term_form(other.text)) for _, other, _, _, _ in group
        ):
            continue
        findings.append(_casing_finding(entry, term, matched, start, end, quoted))
    return findings


_Group = list[tuple[_Entry, ConceptTerm]]
_ATTRS = ("ORTH", "LOWER", "LOWER")


def _term_groups(entries: list[_Entry]) -> tuple[_Group, _Group, _Group]:
    reported = [(entry, term) for entry in entries for term in entry.reported]
    return (
        [(entry, term) for entry, term in reported if term.case_sensitive],
        [(entry, term) for entry, term in reported if not term.case_sensitive],
        [(entry, term) for entry in entries for term in entry.approved],
    )


def _matcher_key(language: Language, source: str, groups: Sequence[_Group]) -> tuple:
    return (
        language.value,
        source,
        tuple(tuple(term.text for _, term in group) for group in groups),
    )


def _plain_matchers(language: Language, groups: tuple[_Group, _Group, _Group]) -> PlainMatchers:
    return MATCHERS.get(
        _matcher_key(language, "plain", groups),
        sum(map(len, groups)),
        lambda: PlainMatchers(
            [(attr, [term.text for _, term in group]) for attr, group in zip(_ATTRS, groups)]
        ),
    )


@dataclass
class _DomainHits:
    owner: dict[str, tuple[_Entry, ConceptTerm]] = field(default_factory=dict)
    approved: list[ConceptTerm] = field(default_factory=list)
    status: list[_Pair] = field(default_factory=list)
    inflected: list[_Pair] = field(default_factory=list)
    compounds: list[_Pair] = field(default_factory=list)
    casing: list[_Pair] = field(default_factory=list)
    # other spellings: whole words, and for preferred terms those inside a longer word;
    # those of the other terms are in `compounds`
    spelled: list[_Pair] = field(default_factory=list)
    spelled_preferred: list[_Pair] = field(default_factory=list)
    spelled_preferred_inside: list[_Pair] = field(default_factory=list)
    # the dictionary form of each other spelling, by `_hit_place`
    lemmas: dict[tuple[str, int, int], str] = field(default_factory=dict)
    written: list[_Occurrence] = field(default_factory=list)

    def keep(self, text: str, kept: Callable[[Finding, bool, _Spelling | None], bool]) -> None:
        """Keeps the hits for which `kept` is true, given the hit's own finding, the
        compound flag and, for a hit about spelling, how it is written."""
        for pairs, compound, other_spelling in (
            (self.status, False, False),
            (self.inflected, False, False),
            (self.compounds, True, False),
            (self.casing, False, False),
            (self.spelled, False, True),
            (self.spelled_preferred, False, True),
            (self.spelled_preferred_inside, True, True),
        ):
            left = []
            for pair in pairs:
                finding = pair[1] or pair[0]
                term = self.owner[finding.rule_id][1]
                # casing hits are found for case-sensitive terms only
                spelling = None
                if not compound and not other_spelling and term.case_sensitive:
                    spelling = _spelling(text, finding, term.text)
                if kept(finding, compound, spelling):
                    left.append(pair)
            pairs[:] = left


def _hit_place(pair: _Pair) -> tuple[str, int, int]:
    finding = pair[1] or pair[0]
    return finding.rule_id, finding.span.start, finding.span.end


def _needles(domains: list[_DomainHits], language: Language) -> Iterator[tuple[str, bool]]:
    """What an approved term has to contain to matter for the hits that are left;
    with True as whole words."""
    whole = language != Language.JA
    for domain in domains:
        for finding, fallback in (*domain.status, *domain.inflected, *domain.casing):
            yield domain.owner[finding.rule_id][1].text, whole
            yield (fallback or finding).span.text, whole
        for finding, _ in domain.compounds:
            for stem in _stems(domain.owner[finding.rule_id][1].text):
                yield stem, False
        for pair in (
            *domain.compounds,
            *domain.spelled,
            *domain.spelled_preferred,
            *domain.spelled_preferred_inside,
        ):
            place = _hit_place(pair)
            if place in domain.lemmas:
                yield domain.lemmas[place], False
                yield (pair[1] or pair[0]).span.text, False


_TWO_WORD_CHARS = re.compile(r"\w\w")


def _containing(
    terms: list[ConceptTerm], needles: Iterable[tuple[str, bool]]
) -> list[ConceptTerm]:
    """The terms whose text contains a needle and is longer; with True only as whole words."""
    folded = [term.text.casefold() for term in terms]
    joined = "\n".join(folded)
    starts = [0, *accumulate(len(text) + 1 for text in folded)]

    def inside_a_word(at: int) -> bool:
        return at > 0 and _TWO_WORD_CHARS.match(joined, at - 1) is not None

    found: set[int] = set()
    for needle, whole in {(_plain_term(text).casefold(), whole) for text, whole in needles}:
        at = joined.find(needle) if needle else -1
        while at != -1:
            index = bisect_right(starts, at) - 1
            if len(folded[index]) > len(needle) and not (
                whole and (inside_a_word(at) or inside_a_word(at + len(needle)))
            ):
                found.add(index)
            at = joined.find(needle, at + 1)
    return [terms[index] for index in sorted(found)]


class TerminologyChecker:
    def __init__(
        self,
        store: TerminologyStore,
        nlp: "NlpRegistry | None" = None,
        dictionaries_dir: Path | None = None,
    ) -> None:
        self.store = store
        self.nlp = nlp
        self.dictionaries_dir = dictionaries_dir

    def check(
        self,
        text: str,
        language: Language,
        domain_id: int,
        *,
        owner_id: int,
        analysis: TextAnalysis | None = None,
    ) -> list[Finding]:
        (findings,) = self.check_domains(
            text, language, [domain_id], owner_id=owner_id, analysis=analysis
        )
        return findings

    def check_domains(
        self,
        text: str,
        language: Language,
        domain_ids: Sequence[int],
        *,
        owner_id: int,
        analysis: TextAnalysis | None = None,
    ) -> list[list[Finding]]:
        """One list of findings per domain id. The approved terms of all of the
        domains protect their text."""
        if analysis is None:
            analysis = TextAnalysis(self.nlp, text, language)
        domains = [self._find(analysis, domain_id, owner_id) for domain_id in domain_ids]
        addresses = address_spans(text)
        self._drop_protected(analysis, domains, addresses)
        around = None if language in CJK_LANGUAGES else Surroundings(text, addresses)
        fallbacks: dict[str, Finding] = {}
        per_domain = taken_back_across(
            [self._findings(domain, around, fallbacks) for domain in domains], fallbacks
        )
        for domain_id, domain, findings in zip(domain_ids, domains, per_domain):
            for finding in findings:
                _, term = domain.owner[finding.rule_id]
                finding.term = MatchedTerm(
                    uid=term.uid,
                    text=term.text,
                    usage_status=term.usage_status.value,
                    domain_id=domain_id,
                )
        return per_domain

    def _find(self, analysis: TextAnalysis, domain_id: int, owner_id: int) -> _DomainHits:
        text, language = analysis.text, analysis.language
        sections = self.store.list_sections(domain_id, owner_id=owner_id, language=language)
        if sections is None:
            # Invisible domain (foreign or deleted): no findings, through
            # the same store-level ownership check every other term read
            # goes through (spec §5.2).
            return _DomainHits()
        entries = sorted(
            (entry for entry in map(_entry, sections) if entry is not None),
            key=lambda entry: entry.order,
        )
        hits = _DomainHits(
            owner={
                f"terminology.{term.uid}": (entry, term)
                for entry in entries
                for term in (*entry.reported, *entry.approved)
            },
            approved=[term for entry in entries for term in entry.approved],
        )
        if language in CJK_LANGUAGES:
            groups = _term_groups(entries)
            matchers = self._cjk_matchers(analysis, groups)
            hits.status = [(f, None) for f in self._check_cjk(analysis, entries, groups, matchers)]
            casing, hits.written = self._casing_cjk(analysis, groups, matchers)
            whole, compounds = self._check_cjk_compounds(analysis, entries, sections)
            found = {(f.rule_id, f.span.start) for f, _ in hits.status}
            hits.status += [(f, None) for f in whole if (f.rule_id, f.span.start) not in found]
        else:
            hits.status, casing, hits.written = self._check_plain(text, language, entries)
            compounds = self._check_compounds(analysis, entries, sections)
        hits.casing = [(f, None) for f in casing]
        hits.inflected = self._check_base_forms(analysis, entries, sections)
        hits.compounds = [(f, None) for f in compounds]
        self._check_spellings(analysis, entries, sections, hits)
        return hits

    def _drop_protected(
        self,
        analysis: TextAnalysis,
        domains: list[_DomainHits],
        addresses: list[tuple[int, int]],
    ) -> None:
        starts = [start for start, _ in addresses]

        def inside_an_address(position: int) -> bool:
            index = bisect_left(starts, position) - 1
            return index >= 0 and addresses[index][1] > position

        def outside_addresses(finding: Finding, *_: object) -> bool:
            # A hit that covers the whole address stays.
            return not (
                inside_an_address(finding.span.start) or inside_an_address(finding.span.end)
            )

        # a term can cover many hits, and it can be as long as the text
        plain, fold = cache(_plain_term), cache(str.casefold)

        def drop_covered(occurrences: Iterable[_Occurrence]) -> None:
            covered = _cover_test(occurrences)
            for domain in domains:
                domain.keep(
                    analysis.text,
                    lambda finding, compound, spelling: not covered(
                        finding.span.start, finding.span.end, compound, _protector(spelling, plain, fold)
                    )
                )

        for domain in domains:
            domain.keep(analysis.text, outside_addresses)
        drop_covered(o for domain in domains for o in domain.written)
        drop_covered(self._inflected_occurrences(analysis, domains))

    def _inflected_occurrences(
        self, analysis: TextAnalysis, domains: list[_DomainHits]
    ) -> list[_Occurrence]:
        """Where approved terms stand in an inflected form, as far as that can
        matter for the hits that are left."""
        language, text = analysis.language, analysis.text
        if self.nlp is None or language not in INFLECTION_LANGUAGES:
            return []
        approved = [term for domain in domains for term in domain.approved]
        terms = _containing(approved, _needles(domains, language))
        if not terms:
            return []
        doc = analysis.tokens() if language == Language.JA else analysis.analysed()
        if doc is None:
            return []
        dictionary = stem_dictionary(language, self.dictionaries_dir)
        return [
            _Occurrence(hit.span.start_char, hit.span.end_char, hit.term, written=False)
            for hit in _base_form_hits(doc, language, terms, self.nlp, dictionary)
            if _guard_ok(hit, text, language)
        ]

    def _findings(
        self, domain: _DomainHits, around: Surroundings | None, fallbacks: dict[str, Finding]
    ) -> list[Finding]:
        status, inflected, compounds, casing = (
            pairs if around is None else _fitted(pairs, domain.owner, around)
            for pairs in (domain.status, domain.inflected, domain.compounds, domain.casing)
        )
        if around is not None:  # not for Japanese and Chinese
            status = without_overlaps(status, _hit_place)
        compound_findings = [f for f, _ in compounds]
        casing_findings = [f for f, _ in casing]
        preferred_inside = [f for f, _ in domain.spelled_preferred_inside]
        ranked = [status, inflected, domain.spelled]
        kept = _taken_back(
            [*status, *inflected, *domain.spelled, *domain.spelled_preferred],
            [*compound_findings, *casing_findings, *preferred_inside],
        )
        in_order = iter(kept)
        reported = [(next(in_order)[0], rank) for rank, pairs in enumerate(ranked) for _ in pairs]
        findings = _resolve_overlaps(
            reported + [(f, len(ranked)) for f in compound_findings],
            casing_findings,
            [f for f, _ in in_order],
            preferred_inside,
        )
        fallbacks.update((f.id, fallback) for f, fallback in kept if fallback is not None)
        findings.sort(key=lambda f: (f.span.start, f.span.end))
        return findings

    def _check_base_forms(
        self,
        analysis: TextAnalysis,
        entries: list[_Entry],
        sections: list[LanguageSection],
    ) -> list[_Pair]:
        owners = [(entry, term) for entry in entries for term in entry.inflected]
        if not owners or self.nlp is None:
            return []
        language = analysis.language
        doc = analysis.tokens() if language == Language.JA else analysis.analysed()
        if doc is None:
            return []
        accepted = _accepted(sections)
        entry_of = {term.uid: entry for entry, term in owners}
        dictionary = stem_dictionary(language, self.dictionaries_dir)
        hits = _base_form_hits(doc, language, [term for _, term in owners], self.nlp, dictionary)
        return [
            _base_form_finding(
                entry_of[hit.term.uid],
                hit,
                text=analysis.text,
                language=language,
                nlp=self.nlp,
                dictionary=dictionary,
            )
            for hit in hits
            if _case_ok(hit.term, analysis.text, hit.span)
            and _guard_ok(hit, analysis.text, language)
            and not _is_accepted(hit.span.text, accepted)
        ]

    def _check_spellings(
        self,
        analysis: TextAnalysis,
        entries: list[_Entry],
        sections: list[LanguageSection],
        hits: _DomainHits,
    ) -> None:
        """Adds the other spellings of Japanese terms to `hits`, except where the
        hits already there report the same word."""
        owners = [(entry, term) for entry in entries for term in entry.spelled]
        if not owners or (pipeline := analysis.pipeline()) is None:
            return
        language = analysis.language
        doc, accepted = analysis.tokens(), _accepted(sections)
        taken = {_hit_place(pair)[1:] for pair in (*hits.status, *hits.inflected)}
        seen = {_hit_place(pair) for pair in hits.compounds}
        own_parts = {(hits.owner[rule_id][1].text.casefold(), *place) for rule_id, *place in seen}
        in_compounds = [
            (entry, term)
            for entry, term in owners
            if term.match_compounds and _is_single_word(term.text)
        ]
        for source, group, in_units in (
            ("spellings", owners, False),
            ("spelling units", in_compounds, True),
        ):
            if not group:
                continue
            index = MATCHERS.get(
                _matcher_key(language, f"{analysis.model_name()} {source}", [group]),
                len(group),
                lambda: spelling_index(
                    pipeline, [term.text for _, term in group], in_units=in_units
                ),
            )
            for hit in spelling_hits(pipeline, index, doc):
                entry, term = group[hit.term]
                span = doc[hit.start : hit.end]
                place = (span.start_char, span.end_char)
                key = (f"terminology.{term.uid}", *place)
                fits = hit.same_form or (
                    term.match_inflections
                    and (
                        hit.inside
                        or accepts_pos(term.part_of_speech, head(span, language).pos_, language)
                    )
                )
                # with the spaces of the text, which `hit.lemma` leaves out
                lemma = (
                    hit.lemma
                    if hit.inside
                    else "".join(token.lemma_ + token.whitespace_ for token in span).strip()
                )
                if (
                    not fits
                    or key in seen
                    or place in taken
                    or (hit.inside and (hit.text.casefold(), *place) in own_parts)
                    or any(
                        _is_accepted(text, accepted)
                        for text in (hit.text, hit.lemma, lemma, span.text)
                    )
                ):
                    continue
                seen.add(key)
                hits.lemmas[key] = lemma
                pair = _spelling_finding(entry, term, hit, span, text=analysis.text, nlp=self.nlp)
                if term.usage_status == UsageStatus.PREFERRED:
                    kind = hits.spelled_preferred_inside if hit.inside else hits.spelled_preferred
                else:
                    kind = hits.compounds if hit.inside else hits.spelled
                kind.append(pair)

    def _check_compounds(
        self,
        analysis: TextAnalysis,
        entries: list[_Entry],
        sections: list[LanguageSection],
    ) -> list[Finding]:
        owners = [(entry, term) for entry in entries for term in entry.compounded]
        if not owners:
            return []
        dictionary = hunspell("de", self.dictionaries_dir)
        if dictionary is None:
            return []
        accepted = _accepted(sections)
        entry_of = {term.uid: entry for entry, term in owners}
        hits = _compound_hits(
            analysis.text,
            [term for _, term in owners],
            is_word(dictionary),
            analysis.analysed_if_ready(),
        )
        return [
            _compound_finding(entry_of[term.uid], term, analysis.text[start:end], start, end)
            for term, start, end in hits
            if not _is_accepted(analysis.text[start:end], accepted)
        ]

    def _check_cjk_compounds(
        self,
        analysis: TextAnalysis,
        entries: list[_Entry],
        sections: list[LanguageSection],
    ) -> tuple[list[Finding], list[Finding]]:
        """The hits that are the term itself, and those inside a longer word."""
        owners = [(entry, term) for entry in entries for term in entry.compounded]
        pipeline, language = analysis.pipeline(), analysis.language
        if not owners or pipeline is None:
            return [], []
        exact = [(entry, term) for entry, term in owners if term.case_sensitive]
        folded = [(entry, term) for entry, term in owners if not term.case_sensitive]
        groups = (exact, folded)
        matchers = MATCHERS.get(
            _matcher_key(language, f"{analysis.model_name()} compounds", groups),
            len(owners),
            lambda: compound_matchers(
                pipeline, language, *([term.text for _, term in group] for group in groups)
            ),
        )
        doc, accepted = analysis.tokens(), _accepted(sections)
        whole: list[Finding] = []
        inside: list[Finding] = []
        for match in compound_matches(matchers, doc, language):
            entry, term = groups[match.group][match.term]
            span = doc[match.start : match.end]
            hit = (entry, term, span.text, span.start_char, span.end_char)
            if not match.inside:
                whole.append(_status_finding(*hit))
            elif not _is_accepted(span.text, accepted):
                inside.append(_compound_finding(*hit))
        return whole, inside

    def _check_plain(
        self, text: str, language: Language, entries: list[_Entry]
    ) -> tuple[list[_Pair], list[Finding], list[_Occurrence]]:
        groups = _term_groups(entries)
        if not any(groups):
            return [], [], []
        hits = _plain_matchers(language, groups).hits(text)
        rank = {id(term): n for n, term in enumerate(t for e in entries for t in e.reported)}
        reported = sorted(
            (
                (*groups[group][index], start, end)
                for group in (0, 1)
                for index, start, end in hits[group]
            ),
            key=lambda hit: (rank[id(hit[1])], hit[2]),
        )
        status: list[_Pair] = []
        for entry, term, start, end in reported:
            matched = text[start:end]
            finding = _status_finding(entry, term, matched, start, end, quoted=_one_space(matched))
            with_article = language == Language.EN and term.match_inflections
            status.append(_article_finding(finding, text) if with_article else (finding, None))
        casing = _casing_findings(
            text,
            (
                (*groups[2][index], text[start:end], start, end)
                for index, start, end in without_overlaps(hits[2], lambda hit: hit)
                if groups[2][index][1].case_sensitive
            ),
            plain=True,
        )
        written = [_Occurrence(s, e, groups[2][i][1], written=True) for i, s, e in hits[2]]
        return status, casing, written

    def _cjk_matchers(
        self, analysis: TextAnalysis, groups: tuple[_Group, _Group, _Group]
    ) -> TokenMatchers | None:
        pipeline = analysis.pipeline()
        if pipeline is None or not any(groups):
            return None
        return MATCHERS.get(
            _matcher_key(analysis.language, analysis.model_name() or "", groups),
            sum(map(len, groups)),
            lambda: TokenMatchers(
                [
                    (
                        attr,
                        [[t.text for t in pipeline.make_doc(term.text)] for _, term in group],
                    )
                    for attr, group in zip(_ATTRS, groups)
                ]
            ),
        )

    def _casing_cjk(
        self,
        analysis: TextAnalysis,
        groups: tuple[_Group, _Group, _Group],
        matchers: TokenMatchers | None,
    ) -> tuple[list[Finding], list[_Occurrence]]:
        """The casing findings, and where the approved terms are written."""
        # Casing is only meaningful for Latin terms embedded in CJK text: pure CJK
        # strings have no case, so lowercasing never changes them.
        if not groups[2]:
            return [], []
        text = analysis.text
        if matchers is None:
            found = self._substrings(text, groups[2])
        else:
            doc = analysis.tokens()
            spans = ((index, doc[start:end]) for index, start, end in matchers.matches(2, doc))
            found = [
                (*groups[2][index], span.text, span.start_char, span.end_char)
                for index, span in spans
            ]
        casing = _casing_findings(text, (match for match in found if match[1].case_sensitive))
        return casing, [_Occurrence(s, e, term, written=True) for _, term, _, s, e in found]

    def _substrings(
        self, text: str, approved: list[tuple[_Entry, ConceptTerm]]
    ) -> list[tuple[_Entry, ConceptTerm, str, int, int]]:
        haystack = _lower(text)
        found: list[tuple[_Entry, ConceptTerm, str, int, int]] = []
        for entry, term in approved:
            needle = _lower(term.text)
            pos = haystack.find(needle)
            while pos != -1:
                end = pos + len(needle)
                found.append((entry, term, text[pos:end], pos, end))
                pos = haystack.find(needle, pos + 1)
        return found

    def _check_cjk(
        self,
        analysis: TextAnalysis,
        entries: list[_Entry],
        groups: tuple[_Group, _Group, _Group],
        matchers: TokenMatchers | None,
    ) -> list[Finding]:
        if analysis.pipeline() is None:
            # Documented fallback without a tokenizer: may over-match inside
            # longer words, but keeps terminology working.
            return self._check_substring(analysis.text, entries)
        if matchers is None or not (groups[0] or groups[1]):
            return []
        doc = analysis.tokens()
        rank = {id(term): n for n, term in enumerate(t for e in entries for t in e.reported)}
        hits = sorted(
            (
                (*groups[group][index], start, end)
                for group in (0, 1)
                for index, start, end in matchers.matches(group, doc)
            ),
            key=lambda hit: (rank[id(hit[1])], hit[2]),
        )
        findings: list[Finding] = []
        for entry, term, start, end in hits:
            span = doc[start:end]
            findings.append(
                _status_finding(entry, term, span.text, span.start_char, span.end_char)
            )
        return findings

    def _check_substring(self, text: str, entries: list[_Entry]) -> list[Finding]:
        findings: list[Finding] = []
        for entry in entries:
            for term in entry.reported:
                haystack = text if term.case_sensitive else _lower(text)
                needle = term.text if term.case_sensitive else _lower(term.text)
                pos = haystack.find(needle)
                while pos != -1:
                    end = pos + len(needle)
                    findings.append(_status_finding(entry, term, text[pos:end], pos, end))
                    pos = haystack.find(needle, pos + 1)
        return findings
