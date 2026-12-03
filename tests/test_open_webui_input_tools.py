import base64
import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).parents[1] / ".devcontainer"))

from open_webui_input_tools import (  # noqa: E402
    Tools,
    _call_mistral_vision,
    _read_image_bytes,
    _resolve_path,
)


def test_resolve_path_allows_files_under_root(tmp_path: Path) -> None:
    text_file = tmp_path / "note.txt"
    text_file.write_text("hello", encoding="utf-8")

    assert _resolve_path("note.txt", tmp_path) == text_file.resolve()


def test_resolve_path_rejects_traversal(tmp_path: Path) -> None:
    outside_file = tmp_path.parent / "outside.txt"
    outside_file.write_text("private", encoding="utf-8")

    try:
        _resolve_path("../outside.txt", tmp_path)
    except ValueError as error:
        assert "relative path" in str(error)
    else:
        raise AssertionError("Path traversal should be rejected.")


def test_resolve_path_rejects_symlink_outside_root(tmp_path: Path) -> None:
    outside_file = tmp_path.parent / "outside.txt"
    outside_file.write_text("private", encoding="utf-8")
    link = tmp_path / "outside-link.txt"
    try:
        link.symlink_to(outside_file)
    except OSError:
        return

    try:
        _resolve_path("outside-link.txt", tmp_path)
    except ValueError:
        pass
    else:
        raise AssertionError("A symlink outside the root should be rejected.")


def test_read_text_file_reads_only_supported_files(
    tmp_path: Path, monkeypatch
) -> None:
    text_file = tmp_path / "note.md"
    text_file.write_text("hello", encoding="utf-8")
    unsupported_file = tmp_path / "image.png"
    unsupported_file.write_bytes(b"not an image")
    monkeypatch.setattr("open_webui_input_tools.READ_ROOT", tmp_path)

    tools = Tools()

    assert tools.read_text_file("note.md") == "hello"
    assert "Choose a" in tools.read_text_file("image.png")


def test_list_files_lists_only_entries_inside_read_root(
    tmp_path: Path, monkeypatch
) -> None:
    (tmp_path / "note.txt").write_text("hello", encoding="utf-8")
    (tmp_path / "docs").mkdir()
    monkeypatch.setattr("open_webui_input_tools.READ_ROOT", tmp_path)

    assert Tools().list_files("") == "docs (folder)\nnote.txt (file)"


def test_read_pdf_rejects_non_pdf_files(tmp_path: Path, monkeypatch) -> None:
    text_file = tmp_path / "note.txt"
    text_file.write_text("hello", encoding="utf-8")
    monkeypatch.setattr("open_webui_input_tools.READ_ROOT", tmp_path)

    assert Tools().read_pdf("note.txt") == "Choose a PDF file."


def test_read_pdf_extracts_requested_page_range(
    tmp_path: Path, monkeypatch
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

    monkeypatch.setattr("open_webui_input_tools.READ_ROOT", tmp_path)
    monkeypatch.setitem(
        sys.modules, "pypdf", SimpleNamespace(PdfReader=FakePdfReader)
    )

    assert (
        Tools().read_pdf("report.pdf", start_page=2, page_count=1)
        == "Page 2:\nPage text"
    )


def test_read_image_rejects_non_image_files(
    tmp_path: Path, monkeypatch
) -> None:
    text_file = tmp_path / "note.txt"
    text_file.write_text("hello", encoding="utf-8")
    monkeypatch.setattr("open_webui_input_tools.READ_ROOT", tmp_path)

    assert "Choose a JPEG" in Tools().read_image("note.txt")


def test_read_image_runs_local_ocr_and_vision(
    tmp_path: Path, monkeypatch
) -> None:
    from PIL import Image

    image_path = tmp_path / "sample.png"
    Image.new("RGB", (4, 4), "white").save(image_path)
    monkeypatch.setattr("open_webui_input_tools.READ_ROOT", tmp_path)
    monkeypatch.setitem(
        sys.modules,
        "pytesseract",
        SimpleNamespace(
            image_to_string=lambda image, lang: f"OCR words ({lang})"
        ),
    )
    monkeypatch.setattr(
        "open_webui_input_tools._call_mistral_vision",
        lambda image_bytes, question, api_key: "Visual answer",
    )
    monkeypatch.setenv("OPENAI_API_KEYS", "test-key")

    result = Tools().read_image("sample.png", "What is shown?")

    assert "OCR words (deu+eng)" in result
    assert "Visual answer" in result


def test_read_image_bytes_encodes_a_bounded_jpeg(tmp_path: Path) -> None:
    from PIL import Image

    image_path = tmp_path / "sample.png"
    Image.new("RGBA", (4, 4), (255, 0, 0, 128)).save(image_path)

    encoded, content_type = _read_image_bytes(image_path)

    assert encoded.startswith(b"\xff\xd8")
    assert content_type == "image/jpeg"


def test_call_mistral_vision_sends_image_and_reads_answer(monkeypatch) -> None:
    from PIL import Image

    image = Image.new("RGB", (1, 1), "white")
    output = io.BytesIO()
    image.save(output, format="JPEG")
    image_bytes = output.getvalue()
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self) -> bytes:
            return json.dumps(
                {"choices": [{"message": {"content": "A test image."}}]}
            ).encode()

    def fake_urlopen(request, timeout):
        captured["request"] = request
        captured["timeout"] = timeout
        return FakeResponse()

    monkeypatch.setattr("open_webui_input_tools.urlopen", fake_urlopen)

    assert (
        _call_mistral_vision(image_bytes, "Describe it", "test-key")
        == "A test image."
    )
    payload = json.loads(captured["request"].data)
    assert payload["messages"][0]["content"][0]["text"] == "Describe it"
    assert (
        base64.b64decode(
            payload["messages"][0]["content"][1]["image_url"].split(",", 1)[1]
        )
        == image_bytes
    )
    assert captured["timeout"] == 90
