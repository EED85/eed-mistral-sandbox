"""Read text, extract PDF text, and OCR images from /data/read."""

import argparse
import logging
import sys
from pathlib import Path

logger = logging.getLogger(__name__)

READ_ROOT = Path("/data/read")
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
MAX_OUTPUT_CHARS = 30_000
MAX_LIST_ITEMS = 200
MAX_PDF_PAGES = 20
OCR_LANGUAGES = "deu+eng"
TEXT_SUFFIXES = {".txt", ".md", ".csv", ".json", ".log"}
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}


def _resolve_path(relative_path: str, root: Path | None = None) -> Path:
    """Resolve a file path and ensure it stays inside the read-only root.

    Parameters
    ----------
    relative_path : str
        A path relative to the configured read-only folder.
    root : Path, optional
        The input root, primarily exposed for isolated tests.

    Returns
    -------
    Path
        The resolved path under ``root``.

    Raises
    ------
    ValueError
        If the path is absolute, traverses outside the root, or does not exist.
    """
    requested = Path(relative_path)
    if requested.is_absolute() or ".." in requested.parts:
        raise ValueError("Use a relative path inside /data/read.")

    resolved_root = (root or READ_ROOT).resolve()
    try:
        resolved = (resolved_root / requested).resolve(strict=True)
        resolved.relative_to(resolved_root)
    except (OSError, ValueError) as error:
        raise ValueError("Path does not exist inside /data/read.") from error
    return resolved


def list_files(path: str = "", root: Path | None = None) -> str:
    """List files and folders one level below a path in /data/read.

    Parameters
    ----------
    path : str, optional
        A path relative to /data/read. Use an empty string for its root.
    root : Path, optional
        The input root, primarily exposed for isolated tests.

    Returns
    -------
    str
        A sorted list of names and entry types.
    """
    directory = (
        (root or READ_ROOT).resolve()
        if not path
        else _resolve_path(path, root)
    )
    if not directory.is_dir():
        raise ValueError("The requested path is not a folder.")

    resolved_root = (root or READ_ROOT).resolve()
    entries = []
    for child in sorted(
        directory.iterdir(), key=lambda item: item.name.lower()
    ):
        try:
            child.resolve(strict=True).relative_to(resolved_root)
        except (OSError, ValueError):
            continue
        entry_type = "folder" if child.is_dir() else "file"
        entries.append(f"{child.name} ({entry_type})")
        if len(entries) >= MAX_LIST_ITEMS:
            entries.append(f"List truncated at {MAX_LIST_ITEMS} items.")
            break
    return "\n".join(entries) if entries else "Folder is empty."


def read_text_file(path: str, root: Path | None = None) -> str:
    """Read a supported UTF-8 text file from /data/read.

    Parameters
    ----------
    path : str
        A path relative to /data/read.
    root : Path, optional
        The input root, primarily exposed for isolated tests.

    Returns
    -------
    str
        The file contents, truncated to the configured output limit.

    Raises
    ------
    ValueError
        If the path is not a supported file or exceeds the size limit.
    """
    file_path = _resolve_path(path, root)
    if (
        not file_path.is_file()
        or file_path.suffix.lower() not in TEXT_SUFFIXES
    ):
        raise ValueError("Choose a .txt, .md, .csv, .json, or .log file.")
    if file_path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError(
            f"File exceeds the {MAX_FILE_BYTES // (1024 * 1024)} MiB limit."
        )
    content = file_path.read_text(encoding="utf-8")
    if len(content) > MAX_OUTPUT_CHARS:
        content = content[:MAX_OUTPUT_CHARS] + "\n[Output truncated.]"
    return content


def read_pdf(
    path: str,
    start_page: int = 1,
    page_count: int = 10,
    root: Path | None = None,
) -> str:
    """Extract embedded text from a bounded range of PDF pages.

    Parameters
    ----------
    path : str
        A path relative to /data/read.
    start_page : int, optional
        The one-based first page to read.
    page_count : int, optional
        Maximum number of pages to extract, capped at 20.
    root : Path, optional
        The input root, primarily exposed for isolated tests.

    Returns
    -------
    str
        Extracted page text, or a note when no embedded text is present.

    Raises
    ------
    ValueError
        If the file is invalid, limits are exceeded, or arguments are invalid.
    """
    file_path = _resolve_path(path, root)
    if not file_path.is_file() or file_path.suffix.lower() != ".pdf":
        raise ValueError("Choose a PDF file.")
    if file_path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError(
            f"PDF exceeds the {MAX_FILE_BYTES // (1024 * 1024)} MiB limit."
        )
    if start_page < 1 or page_count < 1 or page_count > MAX_PDF_PAGES:
        raise ValueError(
            f"start_page must be positive and page_count must be between 1 "
            f"and {MAX_PDF_PAGES}."
        )

    from pypdf import PdfReader

    reader = PdfReader(str(file_path))
    if start_page > len(reader.pages):
        raise ValueError(
            f"PDF has {len(reader.pages)} pages; start_page is out of range."
        )

    last_page = min(start_page + page_count - 1, len(reader.pages))
    output = []
    total_chars = 0
    has_embedded_text = False
    for page_number in range(start_page, last_page + 1):
        text = reader.pages[page_number - 1].extract_text() or ""
        if not text.strip():
            continue
        has_embedded_text = True
        page_text = f"Page {page_number}:\n{text.strip()}\n"
        remaining = MAX_OUTPUT_CHARS - total_chars
        if len(page_text) > remaining:
            output.append(page_text[:remaining] + "\n[Output truncated.]")
            break
        output.append(page_text)
        total_chars += len(page_text)

    if not has_embedded_text:
        return "No embedded text found in the selected PDF pages."
    return "\n".join(output).strip()


def ocr_image(path: str, root: Path | None = None) -> str:
    """Run local German and English OCR on a bounded image file.

    Parameters
    ----------
    path : str
        A path relative to /data/read.
    root : Path, optional
        The input root, primarily exposed for isolated tests.

    Returns
    -------
    str
        Recognized text, or a note when no text is detected.

    Raises
    ------
    ValueError
        If the path is not a supported image or exceeds a processing limit.
    """
    file_path = _resolve_path(path, root)
    if (
        not file_path.is_file()
        or file_path.suffix.lower() not in IMAGE_SUFFIXES
    ):
        raise ValueError("Choose a JPEG, PNG, WebP, or TIFF image.")
    if file_path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError(
            f"Image exceeds the {MAX_FILE_BYTES // (1024 * 1024)} MiB limit."
        )

    import pytesseract
    from PIL import Image, ImageOps

    with Image.open(file_path) as source:
        if source.width * source.height > MAX_IMAGE_PIXELS:
            raise ValueError("Image dimensions exceed the supported limit.")
        image = ImageOps.exif_transpose(source)
        text = pytesseract.image_to_string(image, lang=OCR_LANGUAGES).strip()
    return text or "No text detected."


def main(argv: list[str] | None = None) -> int:
    """Run the input-file command-line interface.

    Parameters
    ----------
    argv : list[str], optional
        Command-line arguments; defaults to ``sys.argv``.

    Returns
    -------
    int
        A process exit code.
    """
    parser = argparse.ArgumentParser(
        description="Read and OCR files under the read-only /data/read mount."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    list_command = commands.add_parser("list", help="List a folder")
    list_command.add_argument("path", nargs="?", default="")

    text_command = commands.add_parser("text", help="Read a text file")
    text_command.add_argument("path")

    pdf_command = commands.add_parser("pdf", help="Extract text from a PDF")
    pdf_command.add_argument("path")
    pdf_command.add_argument("--start-page", type=int, default=1)
    pdf_command.add_argument("--page-count", type=int, default=10)

    image_command = commands.add_parser("image", help="OCR an image locally")
    image_command.add_argument("path")

    args = parser.parse_args(argv)
    try:
        if args.command == "list":
            result = list_files(args.path)
        elif args.command == "text":
            result = read_text_file(args.path)
        elif args.command == "pdf":
            result = read_pdf(args.path, args.start_page, args.page_count)
        else:
            result = ocr_image(args.path)
    except (OSError, UnicodeError, ValueError, ImportError) as error:
        logger.error("%s", error)
        return 2

    sys.stdout.write(f"{result}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
