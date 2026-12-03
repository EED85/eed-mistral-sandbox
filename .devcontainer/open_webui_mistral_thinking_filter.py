"""Normalize Mistral structured thinking chunks for Open WebUI."""

import logging
from typing import Any

logger = logging.getLogger(__name__)


def normalize_mistral_content(content: Any) -> tuple[str, str] | None:
    """Split Mistral thinking/text blocks into Open WebUI string fields.

    Parameters
    ----------
    content : Any
        The streamed ``delta.content`` value received from the provider.

    Returns
    -------
    tuple[str, str] | None
        The joined reasoning and visible text, or ``None`` if the blocks use
        an unrecognized shape.
    """
    if not isinstance(content, list):
        return None

    reasoning_parts: list[str] = []
    text_parts: list[str] = []

    for block in content:
        if not isinstance(block, dict):
            return None

        block_type = block.get("type")
        if block_type == "thinking":
            thinking = block.get("thinking")
            if not isinstance(thinking, list):
                return None

            for part in thinking:
                if (
                    not isinstance(part, dict)
                    or part.get("type") != "text"
                    or not isinstance(part.get("text"), str)
                ):
                    return None
                reasoning_parts.append(part["text"])
        elif block_type == "text":
            text = block.get("text")
            if not isinstance(text, str):
                return None
            text_parts.append(text)
        else:
            return None

    return "".join(reasoning_parts), "".join(text_parts)


class Filter:
    """Convert Mistral streaming blocks to OpenAI-compatible text fields."""

    async def stream(self, event: dict[str, Any]) -> dict[str, Any]:
        """Normalize recognized structured content in a streamed event.

        Parameters
        ----------
        event : dict[str, Any]
            A streamed Chat Completions event from the model provider.

        Returns
        -------
        dict[str, Any]
            The event with recognized thinking and text blocks normalized.
        """
        choices = event.get("choices")
        if not isinstance(choices, list):
            return event

        for choice in choices:
            if not isinstance(choice, dict):
                continue

            delta = choice.get("delta")
            if not isinstance(delta, dict):
                continue

            normalized = normalize_mistral_content(delta.get("content"))
            if normalized is None:
                continue

            reasoning, text = normalized
            delta["content"] = text
            if reasoning:
                existing_reasoning = delta.get("reasoning_content")
                if isinstance(existing_reasoning, str):
                    reasoning = existing_reasoning + reasoning
                delta["reasoning_content"] = reasoning

            logger.debug("Normalized structured Mistral response content.")

        return event
