"""Seed the T2.0 test termbase and its documents into a running server.

    python3 backend/tests/data/terminology_t2_0/seed.py [--url http://127.0.0.1:8011]

Meant for the scratch server (docs/scratch-server.md). The account is read
from FW_SEED_EMAIL and FW_SEED_PASSWORD and defaults to the one of the
scratch recipe. Needs only the standard library. See README.md.
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent


def compose(document: dict) -> str:
    """The text of a document: every case behind its label, one blank line between."""
    after_label = "\n" if document.get("own_line") else " "
    return "\n\n".join(
        f"[{case['id']} {case['mark']}]{after_label}{case['text']}" for case in document["cases"]
    )


def domains_of(document: dict) -> list[str]:
    return document["domains"] if "domains" in document else [document["domain"]]


def load() -> tuple[dict, list[dict]]:
    termbase = json.loads((HERE / "termbase.json").read_text(encoding="utf-8"))
    documents = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))["documents"]
    expected = json.loads((HERE / "findings-expected.json").read_text(encoding="utf-8"))
    for document in documents:
        text = compose(document)
        for finding in expected[document["key"]]:
            span = finding["span"]
            assert text[span["start"] : span["end"]] == span["text"], (document["key"], span)
    return termbase, documents


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--url", default="http://127.0.0.1:8011")
    url = parser.parse_args().url.rstrip("/")
    termbase, documents = load()
    token = ""

    def call(method: str, path: str, body: dict | None = None):
        request = urllib.request.Request(
            url + path,
            method=method,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        )
        try:
            with urllib.request.urlopen(request) as response:
                return json.loads(response.read() or b"null")
        except urllib.error.HTTPError as error:
            sys.exit(f"{method} {path}: {error.code} {error.read().decode()[:300]}")

    token = call(
        "POST",
        "/api/auth/login",
        {
            "email": os.environ.get("FW_SEED_EMAIL", "trial@example.com"),
            "password": os.environ.get("FW_SEED_PASSWORD", "trial password 123"),
        },
    )["token"]

    names = {domain["name"] for domain in termbase["domains"]}
    if names & {domain["name"] for domain in call("GET", "/api/domains")}:
        sys.exit("The test domains exist already. Delete them, or start with an empty database.")

    ids: dict[str, int] = {}
    for domain in termbase["domains"]:
        made = call("POST", "/api/domains", {"name": domain["name"], "description": domain["description"]})
        ids[domain["name"]] = made["id"]
        for concept in domain["concepts"]:
            call("POST", f"/api/domains/{made['id']}/concepts", concept)
        print(f"domain   {domain['name']}: {len(domain['concepts'])} concepts")

    def add(name: str, document: dict, text: str) -> None:
        call(
            "POST",
            "/api/documents",
            {
                "name": name,
                "name_source": "user",
                "language": document["language"],
                "text": text,
                "domain_ids": [ids[domain] for domain in domains_of(document)],
                "llm_auto": False,
            },
        )

    for document in documents:
        name = f"{'T2.0b' if document.get('own_line') else 'T2.0'} test: {document['key']}"
        add(name, document, compose(document))
        for number, case in enumerate(document["standalone"], start=1):
            add(f"{name}, standalone {number}", document, case["text"])
        print(
            f"document {name}: {len(document['cases'])} cases,"
            f" {len(document['standalone'])} standalone"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
