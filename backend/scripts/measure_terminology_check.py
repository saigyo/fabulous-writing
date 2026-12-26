"""Measures what switched-on terms add to the rules and terminology steps of a check.

Run by hand from backend/:  uv run python scripts/measure_terminology_check.py [--runs N]
[--exact-only | --spellings-only]

For German and English it times the same steps as `create_check` (the rules
checker, then the terminology checker on one shared `TextAnalysis`) on a text
of 5,000 characters, with 0, 10 and 1,000 forbidden terms, with
`match_inflections` off and on (the exact-match pass runs for both), with the
spelling dictionary as a second source of base forms and without it, with and
without the rules checker, with a cold and a warm term-forms cache and with a
cold word cache of dictionary stems. Prints the median in milliseconds. A second table
measures what generating replacement forms adds to an English check (200 inflected
hits, each with its own replacement) with cold and warm form caches, and the import
time of LemmInflect on the first use. A third table, "exact terms", times the terminology
checker alone with 100, 1,000 and 10,000 forbidden two-word terms without switches: the first
check (matcher cache cleared before each sample), a following check, the store read
(`list_sections`) and the matcher key on their own, and the memory the cached entry adds. All of
these checks get an analysis that was run before the timer started, as the rules checker's run
is in a normal check. A variant with 1,000 and 10,000 terms makes every second term an approved
(admitted) two-word term, one of which contains a term that occurs in the text, so that check
searches it in the analysed text; the row "not analysed" gives the same check the text to
analyse itself. `--exact-only` prints the third table alone. A fourth table, "spellings", times
the terminology checker alone on two Japanese texts of 5,000 characters, a normal one with a few
other spellings and a dense one with one in every sentence, with 0, 10 and 1,000 preferred terms,
with `match_spellings` off, on, and on together with `match_inflections` and `match_compounds`:
the first check (matcher cache cleared before each sample) and a following one, both with an
analysis that was run before. `--spellings-only` prints the fourth table alone. The script uses a
temporary database and touches neither backend/data/fabulous.db nor backend/config.yaml.
"""

import argparse
import statistics
import sys
import tempfile
import time
from functools import partial
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.checkers.rules.engine import RuleEngine  # noqa: E402
from app.checkers.term_forms import TERM_FORMS  # noqa: E402
from app.checkers.terminology import (  # noqa: E402
    TerminologyChecker,
    _entry,
    _matcher_key,
    _term_groups,
)
from app.checkers.token_matching import MATCHERS  # noqa: E402
from app.core.config import NlpSettings, Settings  # noqa: E402
from app.core.models import Language  # noqa: E402
from app.nlp import english_forms  # noqa: E402
from app.nlp.analysis import TextAnalysis  # noqa: E402
from app.nlp.dictionaries import STEMS  # noqa: E402
from app.nlp.registry import NlpRegistry  # noqa: E402
from app.services.db.sqlite import SqliteDatabase  # noqa: E402
from app.services.terminology import (  # noqa: E402
    Actor,
    ProcessStatus,
    SectionInput,
    TermInput,
    TerminologyStore,
    UsageStatus,
)

TEXT_CHARS = 5000
CASES = ((0, False), (10, False), (10, True), (1000, False), (1000, True))
OWNER = Actor(user_id=1, is_admin=True)

SENTENCES = {
    Language.EN: [
        "The team opened two files before the review started.",
        "She logged in to the server and checked the new settings.",
        "Several users reported that the screens loaded slowly last week.",
        "We will replace the old modules once the tests are passing again.",
        "Please read the guidelines carefully and send your comments by Friday.",
        "The manager explained why the budgets had been reduced this year.",
    ],
    Language.DE: [
        "Das Team hat vor der Prüfung zwei Dateien geöffnet.",
        "Sie hat sich am Server angemeldet und die neuen Einstellungen geprüft.",
        "Mehrere Nutzer berichteten, dass die Bildschirme letzte Woche langsam geladen wurden.",
        "Wir ersetzen die alten Module, sobald die Tests wieder erfolgreich laufen.",
        "Bitte lesen Sie die Richtlinien sorgfältig und senden Sie Ihre Hinweise bis Freitag.",
        "Die Leiterin erklärte, warum die Budgets in diesem Jahr gekürzt wurden.",
    ],
}

# Terms that occur in the text above (as inflected forms); the first ten
# terms of every run come from here so that the passes find hits.
TEXT_TERMS = {
    Language.EN: ["file", "server", "setting", "user", "screen", "module", "test", "guideline",
                  "comment", "budget"],
    Language.DE: ["Datei", "Server", "Einstellung", "Nutzer", "Bildschirm", "Modul", "Test",
                  "Richtlinie", "Hinweis", "Budget"],
}


def build_text(language: Language) -> str:
    sentences = SENTENCES[language]
    parts: list[str] = []
    length = 0
    index = 0
    while length < TEXT_CHARS:
        sentence = sentences[index % len(sentences)]
        parts.append(sentence)
        length += len(sentence) + 1
        index += 1
    return " ".join(parts)[:TEXT_CHARS]


def dictionary_words(dictionaries_dir: Path, language: Language, count: int) -> list[str]:
    """Real words, evenly spread over the Hunspell word list, for the filler terms."""
    lines = (dictionaries_dir / f"{language.value}.dic").read_text(encoding="utf-8").splitlines()
    words = []
    for line in lines[1:]:
        word = line.split("/")[0].strip()
        if word.isalpha() and 4 <= len(word) <= 12:
            words.append(word)
    step = max(1, len(words) // (count * 2))
    return words[::step]


def term_texts(language: Language, count: int, dictionaries_dir: Path) -> list[str]:
    chosen = list(TEXT_TERMS[language])[:count]
    seen = {text.casefold() for text in chosen}
    for word in dictionary_words(dictionaries_dir, language, count):
        if len(chosen) >= count:
            break
        if word.casefold() not in seen:
            seen.add(word.casefold())
            chosen.append(word)
    return chosen


def fill_store(
    store: TerminologyStore,
    language: Language,
    texts: list[str],
    inflections: bool,
    every_second_approved: bool = False,
) -> int:
    domain = store.create_domain(
        f"Measure {language.value} {len(texts)} {inflections} {every_second_approved}",
        owner_id=None,
    )
    for start in range(0, len(texts), 20):
        terms = [
            TermInput(
                text=text,
                # admitted: a concept takes one active preferred term per language
                usage_status=UsageStatus.ADMITTED
                if every_second_approved and index % 2
                else UsageStatus.FORBIDDEN,
                process_status=ProcessStatus.ACTIVE,
                match_inflections=inflections,
            )
            for index, text in enumerate(texts[start : start + 20], start)
        ]
        terms.append(
            TermInput(
                text=f"Zielbegriff{start}",
                usage_status=UsageStatus.PREFERRED,
                process_status=ProcessStatus.ACTIVE,
            )
        )
        concept = store.create_concept(
            domain.id, [SectionInput(language=language, terms=terms)], actor=OWNER
        )
        assert concept is not None
    return domain.id


def median_ms(step, runs: int, before=None) -> float:
    samples = []
    for _ in range(runs):
        if before is not None:
            before()
        started = time.perf_counter()
        step()
        samples.append((time.perf_counter() - started) * 1000)
    return statistics.median(samples)


GENERATED_HITS = 200


def resident_mb() -> float:
    import os
    import subprocess

    out = subprocess.run(["ps", "-o", "rss=", "-p", str(os.getpid())], capture_output=True, text=True)
    return int(out.stdout) / 1024


def import_time_ms() -> float:
    """The first call into the library, which imports it and loads its data."""
    started = time.perf_counter()
    english_forms.inflect("file", "NNS")
    return (time.perf_counter() - started) * 1000


def noun_candidates(dictionaries_dir: Path, count: int) -> list[tuple[str, str]]:
    """Pairs (noun, its regular plural) from the spelling dictionary, spread over the list."""
    words = [
        word
        for word in dictionary_words(dictionaries_dir, Language.EN, count * 6)
        if word.islower() and not word.endswith(("s", "y", "ch", "sh", "x", "z", "o", "f"))
    ]
    return [(word, word + "s") for word in words[:count]]


def fill_generated(
    store: TerminologyStore, pairs: list[tuple[str, str]], with_replacements: bool
) -> int:
    domain = store.create_domain(f"Generated {len(pairs)} {with_replacements}", owner_id=None)
    for forbidden, replacement in pairs:
        terms = [
            TermInput(
                text=forbidden,
                usage_status=UsageStatus.FORBIDDEN,
                process_status=ProcessStatus.ACTIVE,
                match_inflections=True,
            )
        ]
        if with_replacements:
            terms.append(
                TermInput(
                    text=replacement,
                    usage_status=UsageStatus.PREFERRED,
                    process_status=ProcessStatus.ACTIVE,
                )
            )
        concept = store.create_concept(
            domain.id, [SectionInput(language=Language.EN, terms=terms)], actor=OWNER
        )
        assert concept is not None
    return domain.id


def measure_generation(
    store: TerminologyStore, nlp: NlpRegistry, dictionaries_dir: Path, runs: int
) -> dict[str, float | int]:
    """Each of 200 sentences holds one inflected hit that gets a generated form."""
    candidates = noun_candidates(dictionaries_dir, GENERATED_HITS * 2)
    # The replacement of a pair is the noun of another pair, so no two terms are alike.
    pairs = [
        (candidates[i][0], candidates[(i + len(candidates) // 2) % len(candidates)][0])
        for i in range(len(candidates))
    ]
    checker = TerminologyChecker(store, nlp=nlp, dictionaries_dir=dictionaries_dir)

    def run(domain_id: int, text: str) -> list:
        analysis = TextAnalysis(nlp, text, Language.EN)
        return checker.check(text, Language.EN, domain_id, owner_id=1, analysis=analysis)

    def sentence(index: int) -> str:
        return f"They sold {candidates[index][1]} yesterday."

    probe = fill_generated(store, pairs, True)
    probe_text = " ".join(sentence(i) for i in range(len(pairs)))
    findings = run(probe, probe_text)
    generated_words = {
        f.span.text for f in findings if f.suggestions and not f.suggestions_base_form
    }
    kept = [i for i in range(len(pairs)) if candidates[i][1] in generated_words][:GENERATED_HITS]
    chosen = [pairs[i] for i in kept]
    text = " ".join(sentence(i) for i in kept)
    with_forms = fill_generated(store, chosen, True)
    without = fill_generated(store, chosen, False)

    def clear_forms() -> None:
        TERM_FORMS._entries.clear()
        english_forms._inflect_cached.cache_clear()

    results: dict[str, float | int] = {"chars": len(text), "hits": len(kept)}
    result = run(with_forms, text)
    results["generated"] = sum(1 for f in result if not f.suggestions_base_form)
    run(without, text)
    for name, domain_id in (("with", with_forms), ("without", without)):
        results[f"{name} warm"] = median_ms(lambda d=domain_id: run(d, text), runs)
        results[f"{name} cold"] = median_ms(
            lambda d=domain_id: run(d, text), runs, before=clear_forms
        )
    return results


EXACT_COUNTS = (100, 1000, 10000)
APPROVED_COUNTS = (1000, 10000)
# A term that the text contains as written, and a longer approved term around it.
EXACT_HIT = {
    Language.DE: ("Server", "Server Konfiguration"),
    Language.EN: ("server", "server configuration"),
}


def measure_exact_terms(store: TerminologyStore, nlp: NlpRegistry, runs: int) -> list[tuple]:
    """Two-word terms without switches: first and following check, store read, key."""
    checker = TerminologyChecker(store, nlp=nlp)
    rows = []
    for language in (Language.DE, Language.EN):
        text = build_text(language)
        nlp.analyze("warm up", language.value)
        prepared = TextAnalysis(nlp, text, language)
        prepared.analysed()
        for variant, counts in (("forbidden", EXACT_COUNTS), ("approved", APPROVED_COUNTS)):
            for count in counts:
                approved = variant == "approved"
                first_terms = list(EXACT_HIT[language]) if approved else [TEXT_TERMS[language][0]]
                texts = first_terms + [
                    f"Begriff{i} Wort{i}" for i in range(count - len(first_terms))
                ]
                domain_id = fill_store(store, language, texts, False, approved)

                def check(language=language, text=text, domain_id=domain_id,
                          analysis=prepared) -> None:
                    checker.check(
                        text,
                        language,
                        domain_id,
                        owner_id=1,
                        analysis=analysis or TextAnalysis(nlp, text, language),
                    )

                def read(language=language, domain_id=domain_id) -> None:
                    store.list_sections(domain_id, owner_id=1, language=language)

                sections = store.list_sections(domain_id, owner_id=1, language=language)
                entries = [e for e in map(_entry, sections) if e is not None]

                def key(entries=entries, language=language) -> None:
                    _matcher_key(language, "plain", _term_groups(entries))

                MATCHERS.clear()
                before = resident_mb()
                check()
                memory = resident_mb() - before
                analyses = [(variant, prepared)]
                if approved:
                    analyses.append(("approved, not analysed", None))
                for name, analysis in analyses:
                    run = partial(check, analysis=analysis)
                    rows.append(
                        (
                            language.value,
                            count,
                            name,
                            median_ms(run, runs, before=MATCHERS.clear),
                            median_ms(run, runs),
                            median_ms(read, runs),
                            median_ms(key, runs),
                            memory,
                        )
                    )
    return rows


def print_exact_terms(rows: list[tuple], runs: int) -> None:
    print(f"exact terms: no switches, text {TEXT_CHARS} chars, median of {runs} runs, ms")
    print(
        f"{'lang':<5}{'terms':>7}  {'variant':<24}{'first ms':>10}{'following ms':>14}"
        f"{'store read ms':>15}{'key ms':>8}{'added MB':>10}"
    )
    for language, count, variant, first_ms, following_ms, read_ms, key_ms, memory in rows:
        print(
            f"{language:<5}{count:>7}  {variant:<24}{first_ms:>10.1f}{following_ms:>14.1f}"
            f"{read_ms:>15.1f}{key_ms:>8.1f}{memory:>10.1f}"
        )


SPELLING_COUNTS = (0, 10, 1000)
# match_spellings, then match_inflections and match_compounds
SPELLING_SWITCHES = {"off": (False, False), "on": (True, False), "all": (True, True)}
SPELLING_TERMS = ["サーバー", "行う", "引っ越し", "メモリー"]
# Every sentence has another spelling of one of the terms above.
SPELLING_HITS = [
    "サーバを再起動する。",
    "メモリが足りない。",
    "会議を行なった。",
    "引越しの準備を進める。",
    "ウェブサーバを使う。",
]
# No other spellings, but some of the terms as they are preferred.
SPELLING_PLAIN = [
    "来週の予定を確認してください。",
    "サーバーの設定を見直した。",
    "新しい画面はとても使いやすい。",
    "会議を行った後で資料を送る。",
    "担当者が手順を詳しく説明した。",
    "利用者から多くの意見が届いた。",
]
# In the normal text every such sentence is one with a hit.
SPELLING_HIT_EVERY = 20


def japanese_text(dense: bool) -> str:
    text = ""
    index = 0
    while len(text) < TEXT_CHARS:
        if dense:
            text += SPELLING_HITS[index % len(SPELLING_HITS)]
        elif index % SPELLING_HIT_EVERY == SPELLING_HIT_EVERY // 2:
            text += SPELLING_HITS[index // SPELLING_HIT_EVERY % len(SPELLING_HITS)]
        else:
            text += SPELLING_PLAIN[index % len(SPELLING_PLAIN)]
        index += 1
    return text[:TEXT_CHARS]


def fill_spellings(store: TerminologyStore, count: int, switch: str) -> int:
    spellings, others = SPELLING_SWITCHES[switch]
    domain = store.create_domain(f"Spellings {count} {switch}", owner_id=None)
    texts = (SPELLING_TERMS + [f"用語{i}サーバー" for i in range(count)])[:count]
    for text in texts:
        term = TermInput(
            text=text,
            usage_status=UsageStatus.PREFERRED,
            process_status=ProcessStatus.ACTIVE,
            match_spellings=spellings,
            match_inflections=others,
            match_compounds=others,
        )
        concept = store.create_concept(
            domain.id, [SectionInput(language=Language.JA, terms=[term])], actor=OWNER
        )
        assert concept is not None
    return domain.id


def measure_spellings(store: TerminologyStore, nlp: NlpRegistry, runs: int) -> list[tuple]:
    checker = TerminologyChecker(store, nlp=nlp)
    domains = {
        (count, switch): fill_spellings(store, count, switch)
        for count in SPELLING_COUNTS
        for switch in SPELLING_SWITCHES
    }
    nlp.analyze("ウォームアップ", Language.JA.value)
    rows = []
    for name, dense in (("normal", False), ("dense", True)):
        text = japanese_text(dense)
        analysis = TextAnalysis(nlp, text, Language.JA)
        analysis.analysed()
        for count in SPELLING_COUNTS:
            for switch in SPELLING_SWITCHES:
                check = partial(
                    checker.check, text, Language.JA, domains[count, switch],
                    owner_id=1, analysis=analysis,
                )
                MATCHERS.clear()
                findings = len(check())
                first_ms = median_ms(check, runs, before=MATCHERS.clear)
                rows.append((name, count, switch, first_ms, median_ms(check, runs), findings))
    return rows


def print_spellings(rows: list[tuple], runs: int) -> None:
    print(f"spellings: Japanese, preferred terms, text {TEXT_CHARS} chars, "
          f"median of {runs} runs, ms")
    print("all: match_spellings with match_inflections and match_compounds")
    print(
        f"{'text':<8}{'terms':>6}{'switch':>8}{'first ms':>10}{'following ms':>14}{'findings':>10}"
    )
    for name, count, switch, first_ms, following_ms, findings in rows:
        print(f"{name:<8}{count:>6}{switch:>8}{first_ms:>10.1f}{following_ms:>14.1f}{findings:>10}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=20)
    parser.add_argument("--cold-runs-large", type=int, default=20)
    parser.add_argument("--exact-only", action="store_true")
    parser.add_argument("--spellings-only", action="store_true")
    args = parser.parse_args()

    if args.exact_only:
        with tempfile.TemporaryDirectory() as tmp:
            store = TerminologyStore(SqliteDatabase(Path(tmp) / "exact.db"))
            nlp = NlpRegistry(NlpSettings().models)
            print_exact_terms(measure_exact_terms(store, nlp, args.runs), args.runs)
        return

    if args.spellings_only:
        with tempfile.TemporaryDirectory() as tmp:
            store = TerminologyStore(SqliteDatabase(Path(tmp) / "spellings.db"))
            nlp = NlpRegistry(NlpSettings().models)
            print_spellings(measure_spellings(store, nlp, args.runs), args.runs)
        return

    first_use_ms = import_time_ms()
    settings = Settings()
    nlp = NlpRegistry(NlpSettings().models)
    engine = RuleEngine(settings.rules_dir)
    dictionaries_dir = settings.dictionaries_dir

    with tempfile.TemporaryDirectory() as tmp:
        store = TerminologyStore(SqliteDatabase(Path(tmp) / "measure.db"))
        checkers = {
            "yes": TerminologyChecker(store, nlp=nlp, dictionaries_dir=dictionaries_dir),
            "no": TerminologyChecker(store, nlp=nlp),
        }
        rows: list[tuple[str, int, str, str, str, float, float, float, int]] = []
        for language in (Language.DE, Language.EN):
            text = build_text(language)
            nlp.analyze("warm up", language.value)
            for count, inflections in CASES:
                domain_id = (
                    fill_store(
                        store, language, term_texts(language, count, dictionaries_dir), inflections
                    )
                    if count
                    else store.create_domain(f"Empty {language.value}", owner_id=None).id
                )
                findings = 0
                sources = ("yes", "no") if inflections else ("-",)
                for source, with_rules in ((s, r) for s in sources for r in (True, False)):
                    checker = checkers.get(source, checkers["yes"])

                    def check(with_rules=with_rules, language=language, text=text,
                              domain_id=domain_id, checker=checker) -> None:
                        nonlocal findings
                        analysis = TextAnalysis(nlp, text, language)
                        if with_rules:
                            engine.check(text, language, doc=analysis.analysed())
                        findings = len(
                            checker.check(text, language, domain_id, owner_id=1, analysis=analysis)
                        )

                    check()
                    warm = median_ms(check, args.runs)
                    cold_runs = args.cold_runs_large if count == 1000 else args.runs
                    cold = median_ms(check, cold_runs, before=TERM_FORMS._entries.clear)
                    cold_words = median_ms(check, args.runs, before=STEMS.clear)
                    rows.append((language.value, count, "on" if inflections else "off", source,
                                 "yes" if with_rules else "no", cold, warm, cold_words, findings))
        generation = measure_generation(store, nlp, dictionaries_dir, args.runs)
        exact_rows = measure_exact_terms(
            TerminologyStore(SqliteDatabase(Path(tmp) / "exact.db")), nlp, args.runs
        )
        spelling_rows = measure_spellings(
            TerminologyStore(SqliteDatabase(Path(tmp) / "spellings.db")), nlp, args.runs
        )

    print(f"text {TEXT_CHARS} chars, median of {args.runs} runs, milliseconds")
    print("cold: term forms cleared; words cold: dictionary stems cleared, term forms warm")
    print(
        f"{'lang':<5}{'terms':>6}{'infl.':>7}{'dict.':>7}{'rules':>7}"
        f"{'cold ms':>10}{'warm ms':>10}{'words cold ms':>15}{'findings':>10}"
    )
    for language, count, switch, source, rules, cold, warm, cold_words, findings in rows:
        print(
            f"{language:<5}{count:>6}{switch:>7}{source:>7}{rules:>7}"
            f"{cold:>10.1f}{warm:>10.1f}{cold_words:>15.1f}{findings:>10}"
        )

    print()
    print(f"generated forms: {generation['hits']} sentences, {generation['chars']} chars, "
          f"{generation['generated']} findings with a generated form, median of {args.runs} runs, ms")
    print("cold: term forms and the library's form cache cleared before every run")
    print(f"{'':<16}{'cold ms':>10}{'warm ms':>10}")
    for name in ("without", "with"):
        print(f"{name + ' forms':<16}{generation[name + ' cold']:>10.1f}"
              f"{generation[name + ' warm']:>10.1f}")
    print(f"{'added per check':<16}{generation['with cold'] - generation['without cold']:>10.1f}"
          f"{generation['with warm'] - generation['without warm']:>10.1f}")
    print(f"first use of LemmInflect (import and data load): {first_use_ms:.0f} ms")

    print()
    print_exact_terms(exact_rows, args.runs)
    print()
    print_spellings(spelling_rows, args.runs)


if __name__ == "__main__":
    main()

