import sys
from contextlib import suppress
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / ".devcontainer"))

import read_input  # noqa: E402


def test_resolve_path_allows_files_under_root(tmp_path: Path) -> None:
    text_file = tmp_path / "note.txt"
    text_file.write_text("hello", encoding="utf-8")

    assert (
        read_input._resolve_path("note.txt", tmp_path) == text_file.resolve()
    )


def test_resolve_path_rejects_traversal(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="relative path"):
        read_input._resolve_path("../outside.txt", tmp_path)


def test_list_files_sorts_entries_and_ignores_outside_symlinks(
    tmp_path: Path,
) -> None:
    (tmp_path / "note.txt").write_text("hello", encoding="utf-8")
    (tmp_path / "docs").mkdir()
    outside_file = tmp_path.parent / "outside.txt"
    outside_file.write_text("private", encoding="utf-8")
    with suppress(OSError):
        (tmp_path / "outside-link.txt").symlink_to(outside_file)

    assert (
        read_input.list_files("", tmp_path) == "docs (folder)\nnote.txt (file)"
    )


def test_read_text_file_limits_extensions_and_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "note.md").write_text("abcdef", encoding="utf-8")
    (tmp_path / "image.png").write_bytes(b"not an image")
    monkeypatch.setattr(read_input, "MAX_OUTPUT_CHARS", 3)

    assert (
        read_input.read_text_file("note.md", tmp_path)
        == "abc\n[Output truncated.]"
    )
    with pytest.raises(ValueError, match="Choose a"):
        read_input.read_text_file("image.png", tmp_path)


def test_read_pdf_extracts_requested_page_range(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pdf_file = tmp_path / "report.pdf"
    pdf_file.write_bytes(b"placeholder")

    class FakePage:
        def extract_text(self) -> str:
            return "Page text"

    class FakePdfReader:
        pages = [FakePage(), FakePage()]

        def __init__(self, path: str) -> None:
            assert path == str(pdf_file)

    monkeypatch.setitem(
        sys.modules, "pypdf", SimpleNamespace(PdfReader=FakePdfReader)
    )

    assert (
        read_input.read_pdf(
            "report.pdf", start_page=2, page_count=1, root=tmp_path
        )
        == "Page 2:\nPage text"
    )


def test_read_pdf_rejects_scanned_pdf_without_embedded_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pdf_file = tmp_path / "scan.pdf"
    pdf_file.write_bytes(b"placeholder")

    class FakePage:
        def extract_text(self) -> str:
            return ""

    class FakePdfReader:
        pages = [FakePage()]

        def __init__(self, path: str) -> None:
            pass

    monkeypatch.setitem(
        sys.modules, "pypdf", SimpleNamespace(PdfReader=FakePdfReader)
    )

    assert read_input.read_pdf("scan.pdf", root=tmp_path) == (
        "No embedded text found in the selected PDF pages."
    )


def test_ocr_image_uses_local_german_and_english_tesseract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    image_path = tmp_path / "photo.png"
    image_path.write_bytes(b"placeholder")

    class FakeImage:
        width = 10
        height = 10

        def __enter__(self) -> "FakeImage":
            return self

        def __exit__(self, *args: object) -> None:
            pass

    captured: dict[str, object] = {}
    fake_pil = SimpleNamespace(
        Image=SimpleNamespace(open=lambda path: FakeImage()),
        ImageOps=SimpleNamespace(exif_transpose=lambda image: image),
    )
    fake_tesseract = SimpleNamespace(
        image_to_string=lambda image, lang: captured.update(lang=lang)
        or " recognized words "
    )
    monkeypatch.setitem(sys.modules, "PIL", fake_pil)
    monkeypatch.setitem(sys.modules, "pytesseract", fake_tesseract)

    assert read_input.ocr_image("photo.png", tmp_path) == "recognized words"
    assert captured["lang"] == "deu+eng"


def test_main_prints_local_ocr_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture,
) -> None:
    monkeypatch.setattr(read_input, "READ_ROOT", tmp_path)
    monkeypatch.setattr(
        read_input, "ocr_image", lambda path: "recognized words"
    )

    assert read_input.main(["image", "photo.png"]) == 0
    assert capsys.readouterr().out == "recognized words\n"
