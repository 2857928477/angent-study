from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from paddleocr import PaddleOCR


class OcrProvider(Protocol):
    def extract_text(self, path: Path) -> str:
        ...


@dataclass(slots=True)
class PaddleOcrProvider:
    language: str = "ch"
    _engine: PaddleOCR | None = field(init=False, default=None, repr=False)

    def _get_engine(self) -> PaddleOCR:
        if self._engine is None:
            self._engine = PaddleOCR(use_angle_cls=True, lang=self.language)
        return self._engine

    def extract_text(self, path: Path) -> str:
        result = self._get_engine().ocr(str(path), cls=True)
        lines: list[str] = []
        for page in result or []:
            if not page:
                continue
            for item in page:
                if len(item) < 2:
                    continue
                text_info = item[1]
                if not text_info:
                    continue
                text = str(text_info[0]).strip()
                if text:
                    lines.append(text)
        return "\n".join(lines).strip()
