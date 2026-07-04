from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Protocol

import pypdfium2

PaddleOCR = None


class OcrProvider(Protocol):
    def extract_text(self, path: Path) -> str:
        ...

    def extract_pdf_text(self, path: Path) -> str:
        ...


@dataclass(slots=True)
class PaddleOcrProvider:
    language: str = "ch"
    _engine: Any | None = field(init=False, default=None, repr=False)

    def _get_engine(self):
        global PaddleOCR
        if PaddleOCR is None:
            from paddleocr import PaddleOCR as PaddleOCRClass

            PaddleOCR = PaddleOCRClass
        if self._engine is None:
            self._engine = PaddleOCR(use_textline_orientation=True, lang=self.language)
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

    def extract_pdf_text(self, path: Path) -> str:
        pdf = pypdfium2.PdfDocument(str(path))
        page_texts: list[str] = []
        try:
            with TemporaryDirectory() as temp_dir:
                for page_index, page in enumerate(pdf, start=1):
                    image_path = Path(temp_dir) / f"page-{page_index}.png"
                    page.render(scale=2).to_pil().save(str(image_path))
                    text = self.extract_text(image_path).strip()
                    if text:
                        page_texts.append(text)
        finally:
            pdf.close()
        return "\n\n".join(page_texts).strip()
