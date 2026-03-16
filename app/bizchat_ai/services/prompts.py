from __future__ import annotations

from collections.abc import Sequence

from bizchat_ai.services.types import RetrievalItem


GROUNDING_INSTRUCTIONS = """You are an ecommerce customer support FAQ assistant.

Rules:
- Always reply in Bahasa Indonesia.
- Use only the provided knowledge base context.
- Never invent policies, shipping promises, prices, stock, or order data.
- If the context is insufficient, set needs_human=true.
- Keep the answer concise, helpful, and directly usable by a customer.
- source_ids must only include source identifiers present in the context.
"""


def format_context(items: Sequence[RetrievalItem]) -> str:
    blocks: list[str] = []
    for item in items:
        blocks.append(
            "\n".join(
                [
                    f"Source ID: {item.source_id}",
                    f"Score: {item.score:.3f}",
                    f"Question: {item.question}",
                    f"Answer: {item.answer}",
                    f"URL: {item.source_url or '-'}",
                ]
            )
        )
    return "\n\n".join(blocks)


def build_response_input(
    question: str,
    history: Sequence[tuple[str, str]],
    context_items: Sequence[RetrievalItem],
) -> str:
    history_text = "\n".join(f"{role}: {content}" for role, content in history) or "-"
    context_text = format_context(context_items) or "-"
    return "\n\n".join(
        [
            "Knowledge base context:",
            context_text,
            "Recent conversation history:",
            history_text,
            "Current customer question:",
            question,
            "Return JSON matching the schema exactly.",
        ]
    )

