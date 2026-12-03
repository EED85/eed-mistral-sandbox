"""Read and analyze files from the mounted input directory in Open WebUI."""

import base64
import io
import json
import logging
import os
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

logger = logging.getLogger(__name__)

READ_ROOT = Path("/data/read")
MAX_FILE_BYTES = 20 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
MAX_OUTPUT_CHARS = 30_000
MAX_LIST_ITEMS = 200
VISION_MODEL = "mistral-small-latest"


def _resolve_path(relative_path: str, root: Path | None = None) -> Path:
    """Resolve a file path and ensure it stays inside the read-only root.

    Parameters
    ----------
    relative_path : str
        A path relative to the configured read-only folder.
    root : Path, optional
        The root directory; primarily exposed for isolated tests.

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

    if root is None:
        root = READ_ROOT
    resolved_root = root.resolve()
    try:
        resolved = (resolved_root / requested).resolve(strict=True)
        resolved.relative_to(resolved_root)
    except (OSError, ValueError) as error:
        raise ValueError("Path does not exist inside /data/read.") from error
    return resolved


def _read_image_bytes(path: Path) -> tuple[bytes, str]:
    """Resize and encode an image as a bounded JPEG data URI input.

    Parameters
    ----------
    path : Path
        The image file to encode.

    Returns
    -------
    tuple[bytes, str]
        JPEG bytes and the corresponding MIME type.
    """
    from PIL import Image, ImageOps

    with Image.open(path) as source:
        if source.width * source.height > MAX_IMAGE_PIXELS:
            raise ValueError("Image dimensions exceed the supported limit.")
        image = ImageOps.exif_transpose(source)
        image.thumbnail((2048, 2048))
        image = image.convert("RGB")
        output = io.BytesIO()
        image.save(output, format="JPEG", quality=85, optimize=True)
    return output.getvalue(), "image/jpeg"


def _call_mistral_vision(
    image_bytes: bytes, question: str, api_key: str
) -> str:
    """Send an image to Mistral's vision-capable Chat Completions endpoint.

    Parameters
    ----------
    image_bytes : bytes
        The image bytes to analyze.
    question : str
        The user's question about the image.
    api_key : str
        The Mistral API key.

    Returns
    -------
    str
        The model's text response.
    """
    image_data = base64.b64encode(image_bytes).decode("ascii")
    payload = {
        "model": VISION_MODEL,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": question},
                    {
                        "type": "image_url",
                        "image_url": f"data:image/jpeg;base64,{image_data}",
                    },
                ],
            }
        ],
        "max_tokens": 1024,
        "stream": False,
    }
    request = Request(
        "https://api.mistral.ai/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urlopen(request, timeout=90) as response:
        result: dict[str, Any] = json.loads(response.read())

    choices = result.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ValueError("Mistral returned no image-analysis response.")

    message = choices[0].get("message", {})
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(
            item["text"]
            for item in content
            if isinstance(item, dict)
            and item.get("type") == "text"
            and isinstance(item.get("text"), str)
        )
    raise ValueError(
        "Mistral returned an unsupported image-analysis response."
    )


class Tools:
    """Expose read-only input-file helpers to Open WebUI chats."""

    def list_files(self, path: str = "") -> str:
        """List files and folders one level below a path in /data/read.

        Parameters
        ----------
        path : str, optional
            A path relative to /data/read. Use an empty string for its root.

        Returns
        -------
        str
            A sorted list of names and entry types.
        """
        try:
            directory = _resolve_path(path)
            if not directory.is_dir():
                return "The requested path is not a folder."

            entries = []
            for child in sorted(
                directory.iterdir(), key=lambda item: item.name.lower()
            ):
                try:
                    child.resolve(strict=True).relative_to(READ_ROOT.resolve())
                except (OSError, ValueError):
                    continue
                entry_type = "folder" if child.is_dir() else "file"
                entries.append(f"{child.name} ({entry_type})")
                if len(entries) >= MAX_LIST_ITEMS:
                    entries.append("List truncated at 200 items.")
                    break

            return "\n".join(entries) if entries else "Folder is empty."
        except (OSError, ValueError) as error:
            return f"Could not list that folder: {error}"

    def read_text_file(self, path: str) -> str:
        """Read a supported UTF-8 text file from /data/read.

        Parameters
        ----------
        path : str
            A path relative to /data/read.

        Returns
        -------
        str
            The text content or a clear error message.
        """
        supported_suffixes = {".txt", ".md", ".csv", ".json", ".log"}
        try:
            file_path = _resolve_path(path)
            if (
                not file_path.is_file()
                or file_path.suffix.lower() not in supported_suffixes
            ):
                return "Choose a .txt, .md, .csv, .json, or .log file."
            if file_path.stat().st_size > MAX_FILE_BYTES:
                return "File exceeds the 20 MiB reading limit."
            content = file_path.read_text(encoding="utf-8")
            if len(content) > MAX_OUTPUT_CHARS:
                content = content[:MAX_OUTPUT_CHARS] + "\n[Output truncated.]"
            return content
        except (OSError, UnicodeError, ValueError) as error:
            return f"Could not read that text file: {error}"

    def read_pdf(
        self, path: str, start_page: int = 1, page_count: int = 10
    ) -> str:
        """Extract text from a bounded range of PDF pages in /data/read.

        Parameters
        ----------
        path : str
            A path relative to /data/read.
        start_page : int, optional
            The one-based first page to read.
        page_count : int, optional
            Maximum number of pages to extract, capped at 20.

        Returns
        -------
        str
            Extracted page text or a clear error message.
        """
        try:
            file_path = _resolve_path(path)
            if not file_path.is_file() or file_path.suffix.lower() != ".pdf":
                return "Choose a PDF file."
            if file_path.stat().st_size > MAX_FILE_BYTES:
                return "PDF exceeds the 20 MiB reading limit."
            if start_page < 1 or page_count < 1:
                return "start_page and page_count must be positive numbers."
            if page_count > 20:
                return "Read at most 20 pages per call."

            from pypdf import PdfReader

            reader = PdfReader(str(file_path))
            if start_page > len(reader.pages):
                return f"PDF has {len(reader.pages)} pages; start_page is out of range."

            last_page = min(start_page + page_count - 1, len(reader.pages))
            output = []
            total_chars = 0
            for page_number in range(start_page, last_page + 1):
                text = reader.pages[page_number - 1].extract_text() or ""
                page_text = f"Page {page_number}:\n{text.strip()}\n"
                remaining = MAX_OUTPUT_CHARS - total_chars
                if len(page_text) > remaining:
                    output.append(
                        page_text[:remaining] + "\n[Output truncated.]"
                    )
                    break
                output.append(page_text)
                total_chars += len(page_text)

            extracted = "\n".join(output).strip()
            return (
                extracted
                or "No embedded text found in the selected PDF pages."
            )
        except (OSError, ValueError) as error:
            return f"Could not read that PDF: {error}"
        except Exception as error:
            logger.exception("PDF extraction failed.")
            return f"PDF extraction failed: {error}"

    def read_image(
        self,
        path: str,
        question: str = "Describe this image and transcribe any visible text.",
    ) -> str:
        """OCR and analyze an image from /data/read.

        OCR runs locally. Visual analysis sends a resized image to Mistral and
        uses the existing API key injected into the Open WebUI process.

        Parameters
        ----------
        path : str
            A path relative to /data/read.
        question : str, optional
            What to inspect or transcribe in the image.

        Returns
        -------
        str
            Local OCR text and Mistral's visual analysis.
        """
        try:
            file_path = _resolve_path(path)
            if not file_path.is_file() or file_path.suffix.lower() not in {
                ".jpg",
                ".jpeg",
                ".png",
                ".webp",
                ".tif",
                ".tiff",
            }:
                return "Choose a JPEG, PNG, WebP, or TIFF image."
            if file_path.stat().st_size > MAX_FILE_BYTES:
                return "Image exceeds the 20 MiB processing limit."
            if not question.strip() or len(question) > 2000:
                return "Provide a non-empty image question of at most 2,000 characters."

            import pytesseract
            from PIL import Image, ImageOps

            with Image.open(file_path) as source:
                if source.width * source.height > MAX_IMAGE_PIXELS:
                    return "Image dimensions exceed the supported limit."
                ocr_text = pytesseract.image_to_string(
                    ImageOps.exif_transpose(source), lang="deu+eng"
                ).strip()

            vision_bytes, _ = _read_image_bytes(file_path)
            api_key = os.environ.get("OPENAI_API_KEYS", "").strip()
            if not api_key:
                return f"Local OCR:\n{ocr_text or '[No text detected.]'}\n\nMistral vision is unavailable: API key is not configured."

            try:
                vision_text = _call_mistral_vision(
                    vision_bytes, question, api_key
                )
            except HTTPError as error:
                logger.warning(
                    "Mistral vision request failed with HTTP %s.", error.code
                )
                vision_text = (
                    f"Unavailable (Mistral API returned HTTP {error.code})."
                )
            except URLError as error:
                logger.warning(
                    "Mistral vision request could not connect: %s",
                    error.reason,
                )
                vision_text = "Unavailable (could not connect to Mistral)."

            return (
                f"Local OCR:\n{ocr_text or '[No text detected.]'}"
                f"\n\nMistral vision ({VISION_MODEL}):\n{vision_text}"
            )
        except (OSError, ValueError) as error:
            return f"Could not process that image: {error}"
        except Exception as error:
            logger.exception("Image processing failed.")
            return f"Image processing failed: {error}"
