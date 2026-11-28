from app.checkers.token_matching import phrase_matches


def test_phrase_matches_reports_every_needle(nlp_registry) -> None:
    pipeline = nlp_registry.get("ja")
    haystack = pipeline.make_doc("サーバとサーバーを再起動する。")
    needles = [pipeline.make_doc("サーバー"), pipeline.make_doc("再起動")]
    assert sorted(phrase_matches(pipeline.vocab, haystack, needles, "ORTH")) == [
        (0, 2, 3),
        (1, 4, 5),
    ]
