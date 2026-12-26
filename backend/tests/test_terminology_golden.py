import json
import os
import re

import pytest

from tests.terminology_golden import (
    DATA,
    MODEL_FREE,
    check,
    compose,
    documents,
    domains_of,
    golden_client,
    hits_per_case,
    project,
    recorded,
    term_texts,
)

KEYS = [document["key"] for document in documents()]
EXACT_DOMAIN = ("de", "en", "fr", "es", "it", "ja", "zh")
PROTECTION_KEYS = [key for key in KEYS if key.endswith("-protection")]
APPLIED_KEYS = [d["key"] for d in documents() if d.get("own_line")]
STANDALONE_KEYS = [d["key"] for d in documents() if d["standalone"]]
BY_KEY = {document["key"]: document for document in documents()}
ESCAPED = "\u00a0\u202f\u00ad\u200b\u0308"


def _today(case: dict) -> list[str]:
    return case.get("finds_today", case["finds"])


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip()).casefold()


def test_data_is_consistent() -> None:
    docs = documents()
    assert len(docs) == 15
    assert sum(len(d["cases"]) for d in docs) == 344
    assert sum(len(d["standalone"]) for d in docs) == 20
    for document in docs:
        for case in document["cases"]:
            if case["finds"] != _today(case) or "differs" in case:
                expected = "+"
            else:
                expected = "=" if case["finds"] else "-"
            assert case["mark"] == expected, case["id"]
    today, expected = recorded("findings-today"), recorded("findings-expected")
    for document in docs:
        text, ranges = compose(document)
        key = document["key"]
        for findings in (today[key], expected[key]):
            for finding in findings:
                span = finding["span"]
                assert text[span["start"] : span["end"]] == span["text"], (key, span)
        for case, (start, end) in zip(document["cases"], ranges):
            if case["mark"] != "=":
                continue

            def inside(findings: list[dict]) -> list[dict]:
                return [
                    f for f in findings if start <= f["span"]["start"] and f["span"]["end"] <= end
                ]

            assert inside(today[key]) == inside(expected[key]), case["id"]


@pytest.mark.parametrize("key", KEYS)
def test_document(key: str, tmp_path, nlp_registry) -> None:
    document = BY_KEY[key]
    client, ids = golden_client(tmp_path, nlp_registry)
    text, ranges = compose(document)
    findings = check(client, ids, document, text)
    assert project(findings) == recorded("findings-expected")[key]
    assert hits_per_case(findings, ranges) == [case["finds"] for case in document["cases"]]
    assert all(f["advice"] == [] for f in findings)
    texts = term_texts(client, ids)
    checked = {ids[name] for name in domains_of(document)}
    for finding in findings:
        term = finding["term"]
        assert finding["rule_id"] == f"terminology.{term['uid']}"
        assert term["text"] == texts[finding["rule_id"]]
        assert term["domain_id"] in checked
    if key in EXACT_DOMAIN:
        for finding in findings:
            assert finding["suggestions_base_form"] is False
            assert _norm(finding["span"]["text"]) == _norm(texts[finding["rule_id"]]), finding


@pytest.mark.parametrize("key", PROTECTION_KEYS)
def test_order_of_domains(key: str, tmp_path, nlp_registry) -> None:
    document = BY_KEY[key]
    client, ids = golden_client(tmp_path, nlp_registry)
    text, ranges = compose(document)
    findings = check(client, ids, document, text, reverse=True)
    assert hits_per_case(findings, ranges) == [case["finds"] for case in document["cases"]]


@pytest.mark.parametrize("key", APPLIED_KEYS)
def test_applied_suggestion_is_not_reported(key: str, tmp_path, nlp_registry) -> None:
    document = BY_KEY[key]
    client, ids = golden_client(tmp_path, nlp_registry)
    applied = 0
    for case in document["cases"]:
        findings = check(client, ids, document, case["text"])
        if not findings or not findings[0]["suggestions"]:
            continue
        span, suggestion = findings[0]["span"], findings[0]["suggestions"][0]
        start, end = span["start"], span["start"] + len(suggestion)
        text = case["text"][:start] + suggestion + case["text"][span["end"] :]
        overlapping = [
            f["span"]["text"]
            for f in check(client, ids, document, text)
            if f["span"]["start"] < end and f["span"]["end"] > start
        ]
        assert overlapping == [], (case["id"], text)
        applied += 1
    assert applied


@pytest.mark.parametrize("key", STANDALONE_KEYS)
def test_standalone(key: str, tmp_path, nlp_registry) -> None:
    document = BY_KEY[key]
    client, ids = golden_client(tmp_path, nlp_registry)
    for entry in document["standalone"]:
        found = [f["span"]["text"] for f in check(client, ids, document, entry["text"])]
        assert found == entry["finds"], entry["note"]


@pytest.mark.parametrize("key", MODEL_FREE)
def test_document_without_models(key: str, tmp_path) -> None:
    document = BY_KEY[key]
    client, ids = golden_client(tmp_path, None)
    text, ranges = compose(document)
    findings = check(client, ids, document, text)
    assert project(findings) == recorded("findings-expected")[key]
    assert hits_per_case(findings, ranges) == [case["finds"] for case in document["cases"]]


@pytest.mark.skipif(
    not os.environ.get("FW_UPDATE_TERMINOLOGY_GOLDEN"),
    reason="rewrites findings-expected.json only when FW_UPDATE_TERMINOLOGY_GOLDEN is set",
)
def test_regenerate_expected(tmp_path, nlp_registry) -> None:
    client, ids = golden_client(tmp_path, nlp_registry)
    findings = {
        document["key"]: project(check(client, ids, document, compose(document)[0]))
        for document in documents()
    }
    text = json.dumps(findings, ensure_ascii=False, indent=2)
    for char in ESCAPED:
        text = text.replace(char, f"\\u{ord(char):04x}")
    (DATA / "findings-expected.json").write_text(text + "\n", encoding="utf-8")
