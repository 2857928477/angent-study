from __future__ import annotations

from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

import pypdfium2


IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".tif", ".tiff"}


def extract_text_from_document(path: Path, *, mime_type: str = "") -> str:
    suffix = path.suffix.lower()
    if suffix in {".txt", ".md"} or mime_type.startswith("text/"):
        return path.read_text(encoding="utf-8", errors="ignore")
    if suffix == ".pdf":
        return _extract_pdf_text(path)
    if suffix == ".docx":
        return _extract_docx_text(path)
    if suffix in IMAGE_EXTENSIONS or mime_type.startswith("image/"):
        return ""
    return path.read_text(encoding="utf-8", errors="ignore")


def _extract_pdf_text(path: Path) -> str:
    chunks: list[str] = []
    pdf = pypdfium2.PdfDocument(str(path))
    for page in pdf:
        text_page = page.get_textpage()
        chunks.append(text_page.get_text_range())
    return "\n".join(chunk for chunk in chunks if chunk).strip()


def _extract_docx_text(path: Path) -> str:
    with ZipFile(path) as archive:
        xml_bytes = archive.read("word/document.xml")
    root = ElementTree.fromstring(xml_bytes)
    texts = [node.text for node in root.iter() if node.text]
    return "\n".join(texts).strip()


class PlainTextExtractor:
    def extract(self, path: Path, *, mime_type: str = "") -> str:
        return extract_text_from_document(path, mime_type=mime_type)
