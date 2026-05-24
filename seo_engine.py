"""Gemini Pro SEO metadata generation for VisionVault AI.

The engine produces a title, a long-form description, and tag suggestions
for a given topic using the Gemini API.
"""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Optional

from dotenv import load_dotenv


@dataclass
class SeoMetadata:
    topic: str
    title: str
    description: str
    tags: list[str]
    generated_at: str


def load_env() -> None:
    load_dotenv()


def configure_gemini() -> None:
    import google.generativeai as genai

    api_key = os.getenv("GEMINI_API_KEY") or os.getenv("LLM_API_KEY")
    if not api_key:
        raise EnvironmentError("Set GEMINI_API_KEY or LLM_API_KEY in your .env file.")
    genai.configure(api_key=api_key)


def get_model_name(override: Optional[str] = None) -> str:
    return override or os.getenv("GEMINI_MODEL", "gemini-1.5-pro")


def build_prompt(topic: str) -> str:
    return (
        "Generate YouTube SEO metadata for a 4K cinematic stock-footage channel. "
        "Return valid JSON only with the keys title, description, tags. "
        f"Topic: {topic}. "
        "Requirements: title should be high-CTR and natural; description should be approximately 500 words, "
        "SEO-focused, and include a clear license note that the footage is offered under Creative Commons Attribution; "
        "tags must fit within 500 characters when joined by commas and should focus on high-volume discovery terms."
    )


def parse_metadata_payload(content: str) -> dict:
    cleaned = content.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.startswith("json"):
            cleaned = cleaned[4:]
        cleaned = cleaned.strip()
    return json.loads(cleaned)


def generate_metadata(topic: str, model: Optional[str] = None) -> SeoMetadata:
    import google.generativeai as genai

    configure_gemini()
    model_name = get_model_name(model)
    model_client = genai.GenerativeModel(
        model_name=model_name,
        system_instruction="You are a precise SEO copywriter for cinematic stock footage.",
    )

    response = model_client.generate_content(
        build_prompt(topic),
        generation_config={"temperature": 0.7, "response_mime_type": "application/json"},
    )

    content = response.text or ""
    payload = parse_metadata_payload(content)
    raw_tags = payload.get("tags", [])
    if isinstance(raw_tags, str):
        tags = [tag.strip() for tag in raw_tags.split(",") if tag.strip()]
    else:
        tags = [tag.strip() for tag in raw_tags if str(tag).strip()]

    generated_at = datetime.now(timezone.utc).isoformat()
    return SeoMetadata(
        topic=topic,
        title=payload["title"].strip(),
        description=payload["description"].strip(),
        tags=tags,
        generated_at=generated_at,
    )


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate Gemini SEO metadata for a VisionVault AI topic.")
    parser.add_argument("--topic", required=True, help="Topic to optimize for")
    parser.add_argument("--model", default=None, help="Override the LLM model name")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    load_env()
    args = parse_args(argv)
    metadata = generate_metadata(args.topic, args.model)
    print(json.dumps(asdict(metadata), indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())