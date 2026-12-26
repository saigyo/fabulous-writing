import uuid
from typing import Any

from app.core.models import Language
from app.services.ownership import visible_clause
from app.services.terminology.changes import TERM_FIELDS, term_value
from app.services.terminology.model import (
    Concept,
    ConceptTerm,
    LanguageSection,
    PartOfSpeech,
    ProcessStatus,
    SectionInput,
    TermInput,
    UsageStatus,
)

_LANGUAGE_ORDER = {language: position for position, language in enumerate(Language)}


def _marks(count: int) -> str:
    return ", ".join("?" for _ in range(count))


def _term_from_row(row: Any) -> ConceptTerm:
    return ConceptTerm(
        id=row["id"],
        uid=row["uid"],
        text=row["text"],
        usage_status=UsageStatus(row["usage_status"]),
        process_status=ProcessStatus(row["process_status"]),
        status_reason=row["status_reason"],
        context=row["context"],
        source=row["source"],
        part_of_speech=PartOfSpeech(row["part_of_speech"]) if row["part_of_speech"] else None,
        case_sensitive=bool(row["case_sensitive"]),
        match_inflections=bool(row["match_inflections"]),
        match_compounds=bool(row["match_compounds"]),
        match_spellings=bool(row["match_spellings"]),
        revision=row["revision"],
        created_at=row["created_at"],
        created_by=row["created_by"],
        modified_at=row["modified_at"],
        modified_by=row["modified_by"],
    )


def _section_from_row(row: Any, terms: list[ConceptTerm]) -> LanguageSection:
    return LanguageSection(
        id=row["id"],
        language=Language(row["language"]),
        definition=row["definition"],
        revision=row["revision"],
        created_at=row["created_at"],
        created_by=row["created_by"],
        modified_at=row["modified_at"],
        modified_by=row["modified_by"],
        terms=terms,
    )


def _load(conn: Any, where: str, params: tuple) -> list[Concept]:
    chosen = f"SELECT id FROM concepts WHERE {where}"
    concept_rows = conn.execute(
        f"SELECT * FROM concepts WHERE {where} ORDER BY id", params
    ).fetchall()
    link_rows = conn.execute(
        f"SELECT concept_id, domain_id FROM concept_domains WHERE concept_id IN ({chosen})"
        " ORDER BY domain_id",
        params,
    ).fetchall()
    section_rows = conn.execute(
        f"SELECT * FROM concept_languages WHERE concept_id IN ({chosen}) ORDER BY id",
        params,
    ).fetchall()
    term_rows = conn.execute(
        "SELECT t.* FROM concept_terms t JOIN concept_languages s ON s.id = t.section_id"
        f" WHERE s.concept_id IN ({chosen}) ORDER BY t.id",
        params,
    ).fetchall()

    terms_by_section: dict[int, list[ConceptTerm]] = {}
    for row in term_rows:
        terms_by_section.setdefault(row["section_id"], []).append(_term_from_row(row))
    sections_by_concept: dict[int, list[LanguageSection]] = {}
    for row in section_rows:
        sections_by_concept.setdefault(row["concept_id"], []).append(
            _section_from_row(row, terms_by_section.get(row["id"], []))
        )
    links_by_concept: dict[int, list[int]] = {}
    for row in link_rows:
        links_by_concept.setdefault(row["concept_id"], []).append(row["domain_id"])

    return [
        Concept(
            id=row["id"],
            uid=row["uid"],
            owner_id=row["owner_id"],
            domain_ids=links_by_concept.get(row["id"], []),
            sections=sorted(
                sections_by_concept.get(row["id"], []),
                key=lambda s: _LANGUAGE_ORDER[s.language],
            ),
            revision=row["revision"],
            created_at=row["created_at"],
            created_by=row["created_by"],
            modified_at=row["modified_at"],
            modified_by=row["modified_by"],
        )
        for row in concept_rows
    ]


def load_domain_concepts(conn: Any, domain_id: int, *, user_id: int | None) -> list[Concept]:
    return _load(
        conn,
        "id IN (SELECT concept_id FROM concept_domains WHERE domain_id = ?) AND " + visible_clause(),
        (domain_id, user_id),
    )


def load_domain_sections(
    conn: Any, domain_id: int, *, user_id: int | None, language: Language
) -> list[LanguageSection]:
    selected = (
        "JOIN concepts c ON c.id = s.concept_id"
        " WHERE s.language = ?"
        " AND c.id IN (SELECT concept_id FROM concept_domains WHERE domain_id = ?)"
        f" AND {visible_clause('c.owner_id')}"
    )
    params = (language.value, domain_id, user_id)
    section_rows = conn.execute(
        f"SELECT s.* FROM concept_languages s {selected} ORDER BY s.concept_id, s.id", params
    ).fetchall()
    if not section_rows:
        return []
    term_rows = conn.execute(
        "SELECT t.* FROM concept_terms t JOIN concept_languages s ON s.id = t.section_id"
        f" {selected} ORDER BY t.id",
        params,
    ).fetchall()
    terms_by_section: dict[int, list[ConceptTerm]] = {}
    for row in term_rows:
        terms_by_section.setdefault(row["section_id"], []).append(_term_from_row(row))
    return [_section_from_row(row, terms_by_section.get(row["id"], [])) for row in section_rows]


def load_linked_concepts(conn: Any, domain_id: int) -> list[Concept]:
    return _load(
        conn, "id IN (SELECT concept_id FROM concept_domains WHERE domain_id = ?)", (domain_id,)
    )


def load_concept(conn: Any, concept_id: int) -> Concept | None:
    loaded = _load(conn, "id = ?", (concept_id,))
    return loaded[0] if loaded else None


def insert_concept(conn: Any, *, owner_id: int | None, now: str | None, user_id: int | None) -> int:
    cursor = conn.execute(
        "INSERT INTO concepts (uid, owner_id, created_at, created_by, modified_at, modified_by)"
        " VALUES (?, ?, ?, ?, ?, ?) RETURNING id",
        (str(uuid.uuid4()), owner_id, now, user_id, now, user_id),
    )
    return cursor.fetchone()["id"]


def set_links(conn: Any, concept_id: int, domain_ids: list[int]) -> None:
    existing = {
        row["domain_id"]
        for row in conn.execute(
            "SELECT domain_id FROM concept_domains WHERE concept_id = ?", (concept_id,)
        ).fetchall()
    }
    wanted = set(domain_ids)
    for domain_id in sorted(existing - wanted):
        conn.execute(
            "DELETE FROM concept_domains WHERE concept_id = ? AND domain_id = ?",
            (concept_id, domain_id),
        )
    for domain_id in sorted(wanted - existing):
        conn.execute(
            "INSERT INTO concept_domains (concept_id, domain_id) VALUES (?, ?)",
            (concept_id, domain_id),
        )


def _term_values(term: TermInput | ConceptTerm) -> tuple:
    values = (term_value(term, field) for field in TERM_FIELDS)
    return tuple(int(v) if isinstance(v, bool) else v for v in values)


def _keeping_unset_switches(term: TermInput, stored: ConceptTerm) -> TermInput:
    omitted = {
        field: getattr(stored, field)
        for field in ("match_inflections", "match_compounds", "match_spellings")
        if field not in term.model_fields_set
    }
    return term.model_copy(update=omitted) if omitted else term


def _insert_term(conn: Any, section_id: int, term: TermInput, now: str | None, user_id: int | None) -> None:
    conn.execute(
        f"INSERT INTO concept_terms (uid, section_id, {', '.join(TERM_FIELDS)},"
        " created_at, created_by, modified_at, modified_by)"
        f" VALUES ({_marks(len(TERM_FIELDS) + 6)})",
        (str(uuid.uuid4()), section_id, *_term_values(term), now, user_id, now, user_id),
    )


def apply_sections(
    conn: Any,
    concept_id: int,
    current: Concept | None,
    sections: list[SectionInput],
    *,
    now: str | None,
    user_id: int | None,
    new_section_ids: dict[Language, int] | None = None,
) -> None:
    current_sections = {s.language: s for s in current.sections} if current else {}
    for given in sections:
        existing = current_sections.get(given.language)
        if not given.terms:
            if existing is not None:
                conn.execute("DELETE FROM concept_languages WHERE id = ?", (existing.id,))
            continue

        if existing is None:
            explicit = (new_section_ids or {}).get(given.language)
            columns = "concept_id, language, definition, created_at, created_by, modified_at, modified_by"
            values: tuple = (
                concept_id, given.language.value, given.definition, now, user_id, now, user_id,
            )
            if explicit is not None:
                columns = "id, " + columns
                values = (explicit, *values)
            section_id = conn.execute(
                f"INSERT INTO concept_languages ({columns}) VALUES ({_marks(len(values))})"
                " RETURNING id",
                values,
            ).fetchone()["id"]
            for term in given.terms:
                _insert_term(conn, section_id, term, now, user_id)
            continue

        current_terms = {t.id: t for t in existing.terms}
        kept_ids = {t.id for t in given.terms if t.id is not None}
        changed = given.definition != existing.definition
        for term_id in sorted(set(current_terms) - kept_ids):
            conn.execute("DELETE FROM concept_terms WHERE id = ?", (term_id,))
            changed = True
        for term in given.terms:
            if term.id is None:
                _insert_term(conn, existing.id, term, now, user_id)
                changed = True
                continue
            term = _keeping_unset_switches(term, current_terms[term.id])
            if _term_values(term) != _term_values(current_terms[term.id]):
                conn.execute(
                    f"UPDATE concept_terms SET {', '.join(f'{f} = ?' for f in TERM_FIELDS)},"
                    " revision = revision + 1, modified_at = ?, modified_by = ? WHERE id = ?",
                    (*_term_values(term), now, user_id, term.id),
                )
                changed = True
        if changed:
            conn.execute(
                "UPDATE concept_languages SET definition = ?, revision = revision + 1,"
                " modified_at = ?, modified_by = ? WHERE id = ?",
                (given.definition, now, user_id, existing.id),
            )


def term_concept_id(conn: Any, term_id: int) -> int | None:
    row = conn.execute(
        "SELECT s.concept_id FROM concept_terms t JOIN concept_languages s ON s.id = t.section_id"
        " WHERE t.id = ?",
        (term_id,),
    ).fetchone()
    return row["concept_id"] if row else None


def concept_domain_ids(conn: Any, concept_id: int) -> list[int]:
    return [
        row["domain_id"]
        for row in conn.execute(
            "SELECT domain_id FROM concept_domains WHERE concept_id = ? ORDER BY domain_id",
            (concept_id,),
        ).fetchall()
    ]


def insert_section(
    conn: Any, concept_id: int, language: Language, definition: str, *, now: str, user_id: int | None
) -> int:
    return conn.execute(
        "INSERT INTO concept_languages"
        " (concept_id, language, definition, created_at, created_by, modified_at, modified_by)"
        " VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING id",
        (concept_id, language.value, definition, now, user_id, now, user_id),
    ).fetchone()["id"]


def update_section(
    conn: Any, section_id: int, definition: str, *, now: str, user_id: int | None
) -> None:
    conn.execute(
        "UPDATE concept_languages SET definition = ?, revision = revision + 1,"
        " modified_at = ?, modified_by = ? WHERE id = ?",
        (definition, now, user_id, section_id),
    )


def delete_section(conn: Any, section_id: int) -> None:
    conn.execute("DELETE FROM concept_languages WHERE id = ?", (section_id,))


def move_term(
    conn: Any,
    term_id: int,
    section_id: int,
    usage_status: UsageStatus,
    *,
    now: str,
    user_id: int | None,
) -> None:
    cursor = conn.execute(
        "UPDATE concept_terms SET section_id = ?, usage_status = ?, revision = revision + 1,"
        " modified_at = ?, modified_by = ? WHERE id = ?",
        (section_id, usage_status.value, now, user_id, term_id),
    )
    if cursor.rowcount != 1:
        raise RuntimeError(f"moving term {term_id} changed {cursor.rowcount} rows")


def touch_concept(conn: Any, concept_id: int, *, now: str, user_id: int | None) -> None:
    conn.execute(
        "UPDATE concepts SET revision = revision + 1, modified_at = ?, modified_by = ?"
        " WHERE id = ?",
        (now, user_id, concept_id),
    )


def _domains(conn: Any, domain_ids: list[int]) -> list[Any]:
    if not domain_ids:
        return []
    return conn.execute(
        f"SELECT id, name, owner_id FROM domains WHERE id IN ({_marks(len(domain_ids))})",
        tuple(domain_ids),
    ).fetchall()


def domain_names(conn: Any, domain_ids: list[int]) -> dict[int, str]:
    return {row["id"]: row["name"] for row in _domains(conn, domain_ids)}


def domain_owners(conn: Any, domain_ids: list[int]) -> dict[int, int | None]:
    return {row["id"]: row["owner_id"] for row in _domains(conn, domain_ids)}
