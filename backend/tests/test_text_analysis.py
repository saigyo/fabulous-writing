from app.core.models import Language
from app.nlp.analysis import TextAnalysis


class CountingRegistry:
    def __init__(self) -> None:
        self.analyze_calls = 0

    def get(self, language: str):
        return None

    def analyze(self, text: str, language: str):
        self.analyze_calls += 1
        return object()


def test_analysed_is_requested_once() -> None:
    registry = CountingRegistry()
    analysis = TextAnalysis(registry, "Hello.", Language.EN)
    first = analysis.analysed()
    assert analysis.analysed() is first
    assert analysis.analysed() is first
    assert registry.analyze_calls == 1


def test_analysed_if_ready() -> None:
    analysis = TextAnalysis(CountingRegistry(), "Hello.", Language.EN)
    assert analysis.analysed_if_ready() is None
    document = analysis.analysed()
    assert document is not None
    assert analysis.analysed_if_ready() is document


def test_tokens_are_built_once(nlp_registry) -> None:
    analysis = TextAnalysis(nlp_registry, "Hello world.", Language.EN)
    assert analysis.tokens() is analysis.tokens()
    assert analysis.pipeline() is nlp_registry.get("en")


def test_without_registry() -> None:
    analysis = TextAnalysis(None, "Hello.", Language.EN)
    assert analysis.pipeline() is None
    assert analysis.tokens() is None
    assert analysis.analysed() is None
    assert analysis.analysed_if_ready() is None
