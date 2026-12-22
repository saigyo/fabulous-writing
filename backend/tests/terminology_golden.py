import importlib.util
import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import NlpSettings, Settings
from app.main import create_app
from app.nlp.registry import NlpRegistry
from tests.conftest import auth_headers

DATA = Path(__file__).parent / "data" / "terminology_t2_0"
MODEL_FREE: tuple[str, ...] = ("de", "en", "fr", "es", "it")

_spec = importlib.util.spec_from_file_location("terminology_t2_0_seed", DATA / "seed.py")
assert _spec is not None and _spec.loader is not None
_seed = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_seed)


def _load(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def documents() -> list[dict]:
    return _load("cases.json")["documents"]


def recorded(name: str) -> dict[str, list[dict]]:
    return _load(f"{name}.json")


def domains_of(document: dict) -> list[str]:
    return _seed.domains_of(document)


def compose(document: dict) -> tuple[str, list[tuple[int, int]]]:
    text = _seed.compose(document)
    ranges: list[tuple[int, int]] = []
    position = 0
    for case in document["cases"]:
        start = position + len(f"[{case['id']} {case['mark']}] ")
        ranges.append((start, start + len(case["text"])))
        position = start + len(case["text"]) + len("\n\n")
    after_label = "\n" if document.get("own_line") else " "
    for (a, b), case in zip(ranges, document["cases"]):
        assert text[a - 1] == after_label and text[a:b] == case["text"], case["id"]
    return text, ranges


def golden_client(
    tmp_path: Path, nlp: NlpRegistry | None
) -> tuple[TestClient, dict[str, int]]:
    settings = Settings(
        db_path=tmp_path / "test.db",
        rules_dir=tmp_path / "rules",
        seed_terminology=False,
        **({} if nlp is not None else {"nlp": NlpSettings(models={})}),
    )
    client = TestClient(create_app(settings))
    client.headers.update(auth_headers(client))
    if nlp is not None:
        client.app.state.nlp = nlp
    ids: dict[str, int] = {}
    for domain in _load("termbase.json")["domains"]:
        made = client.post(
            "/api/domains",
            json={"name": domain["name"], "description": domain["description"]},
        )
        assert made.status_code == 201
        ids[domain["name"]] = made.json()["id"]
        for concept in domain["concepts"]:
            response = client.post(f"/api/domains/{ids[domain['name']]}/concepts", json=concept)
            assert response.status_code == 201
    return client, ids


def check(
    client: TestClient,
    ids: dict[str, int],
    document: dict,
    text: str,
    *,
    reverse: bool = False,
) -> list[dict]:
    domain_ids = [ids[name] for name in domains_of(document)]
    response = client.post(
        "/api/checks",
        json={
            "text": text,
            "language": document["language"],
            "domain_ids": domain_ids[::-1] if reverse else domain_ids,
            "checkers": ["terminology"],
        },
    )
    assert response.status_code == 202
    return response.json()["findings"]


FIELDS = (
    "severity",
    "category",
    "source",
    "message",
    "suggestions",
    "suggestions_base_form",
)


def project(findings: list[dict]) -> list[dict]:
    projected = [
        {**{field: finding[field] for field in FIELDS}, "span": finding["span"]}
        for finding in findings
    ]
    return sorted(
        projected, key=lambda f: (f["span"]["start"], f["span"]["end"], f["message"])
    )


def term_texts(client: TestClient, ids: dict[str, int]) -> dict[str, str]:
    texts: dict[str, str] = {}
    for domain_id in ids.values():
        for concept in client.get(f"/api/domains/{domain_id}/concepts").json():
            for section in concept["sections"]:
                for term in section["terms"]:
                    texts[f"terminology.{term['uid']}"] = term["text"]
    return texts


def hits_per_case(findings: list[dict], ranges: list[tuple[int, int]]) -> list[list[str]]:
    ordered = sorted(findings, key=lambda f: (f["span"]["start"], f["span"]["end"]))
    return [
        [
            f["span"]["text"]
            for f in ordered
            if start <= f["span"]["start"] and f["span"]["end"] <= end
        ]
        for start, end in ranges
    ]
