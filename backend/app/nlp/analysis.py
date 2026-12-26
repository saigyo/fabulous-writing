from typing import TYPE_CHECKING, Any

from app.core.models import Language
from app.nlp.parts import in_parts

if TYPE_CHECKING:
    from app.nlp.registry import NlpRegistry


class TextAnalysis:
    """The pipeline outputs for one text in one request, each built at most once.

    Every method returns None without a registry or a loaded model.
    """

    def __init__(self, nlp: "NlpRegistry | None", text: str, language: Language) -> None:
        self._nlp = nlp
        self.text = text
        self.language = language
        self._tokens: Any | None = None
        self._analysed: Any | None = None
        self._analysed_requested = False

    def pipeline(self) -> Any | None:
        return self._nlp.get(self.language.value) if self._nlp else None

    def model_name(self) -> str | None:
        return self._nlp.model_name(self.language.value) if self._nlp else None

    def tokens(self) -> Any | None:
        if self._tokens is None:
            pipeline = self.pipeline()
            if pipeline is not None:
                self._tokens = in_parts(pipeline.make_doc, self.text, self.language.value)
        return self._tokens

    def analysed(self) -> Any | None:
        if not self._analysed_requested:
            self._analysed_requested = True
            if self._nlp is not None:
                self._analysed = self._nlp.analyze(self.text, self.language.value)
        return self._analysed

    def analysed_if_ready(self) -> Any | None:
        return self._analysed
