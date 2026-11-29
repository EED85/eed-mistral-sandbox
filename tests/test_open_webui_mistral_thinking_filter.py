import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / ".devcontainer"))

from open_webui_mistral_thinking_filter import (  # noqa: E402
    Filter,
    normalize_mistral_content,
)


def test_normalize_mistral_content_splits_thinking_and_text() -> None:
    blocks = [
        {
            "type": "thinking",
            "thinking": [{"type": "text", "text": "Let me "}],
            "closed": True,
        },
        {"type": "text", "text": "OK"},
    ]

    assert normalize_mistral_content(blocks) == ("Let me ", "OK")


def test_normalize_mistral_content_leaves_unknown_shapes_unhandled() -> None:
    assert normalize_mistral_content([{"type": "image", "data": "opaque"}]) is None


def test_stream_moves_thinking_to_reasoning_content() -> None:
    event = {
        "choices": [
            {
                "delta": {
                    "content": [
                        {
                            "type": "thinking",
                            "thinking": [{"type": "text", "text": "Reasoning"}],
                            "closed": True,
                        }
                    ]
                }
            }
        ]
    }

    result = asyncio.run(Filter().stream(event))

    assert result["choices"][0]["delta"] == {
        "content": "",
        "reasoning_content": "Reasoning",
    }


def test_stream_preserves_plain_text_events() -> None:
    event = {"choices": [{"delta": {"content": "Hello"}}]}

    assert asyncio.run(Filter().stream(event)) == event
