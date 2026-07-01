from pathlib import Path
from zipfile import ZipFile

from backend.app.services.extractors import extract_text_from_document


def test_extract_text_from_txt_file(tmp_path: Path) -> None:
    file_path = tmp_path / "notes.txt"
    file_path.write_text("Hello\nLearning assistant", encoding="utf-8")

    text = extract_text_from_document(file_path, mime_type="text/plain")

    assert "Learning assistant" in text


def test_extract_text_from_docx_file(tmp_path: Path) -> None:
    file_path = tmp_path / "notes.docx"
    with ZipFile(file_path, "w") as archive:
        archive.writestr(
            "word/document.xml",
            """<?xml version="1.0" encoding="UTF-8"?>
            <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
              <w:body>
                <w:p><w:r><w:t>Learning assistant docx text</w:t></w:r></w:p>
              </w:body>
            </w:document>""",
        )

    text = extract_text_from_document(file_path)

    assert "Learning assistant docx text" in text
