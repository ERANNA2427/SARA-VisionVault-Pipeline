"""Trend monitoring helpers for VisionVault AI.

This module uses pytrends to monitor the seed topics requested by the user
and emits lightweight daily suggestions.
"""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import Optional

from dotenv import load_dotenv
from pytrends.request import TrendReq


SEED_CLUSTERS = {
    "Military Tech": ["Military Technology", "Defense Technology", "Drone Warfare"],
    "Ancient History": ["Ancient History", "Ancient Civilizations", "Archaeology"],
}
DEFAULT_SUGGESTION_COUNT = 3


@dataclass
class TrendSuggestion:
    topic: str
    score: float
    cluster: str
    reason: str
    generated_at: str


def load_env() -> None:
    load_dotenv()


def get_trend_client() -> TrendReq:
    hl = os.getenv("TREND_HL", "en-US")
    return TrendReq(hl=hl, tz=360)


def score_topic(trend_frame) -> float:
    if trend_frame is None or trend_frame.empty:
        return 0.0

    values = trend_frame.iloc[:, 0].dropna()
    if values.empty:
        return 0.0

    recent = values.tail(min(7, len(values)))
    return float(recent.mean())


def _collect_related_queries(client: TrendReq, seed: str, geo: str) -> list[tuple[str, float]]:
    candidates: list[tuple[str, float]] = []
    client.build_payload([seed], timeframe="today 3-m", geo=geo)

    trend_frame = client.interest_over_time()
    seed_score = score_topic(trend_frame)
    candidates.append((seed, seed_score))

    related = client.related_queries()
    data = related.get(seed, {}) if isinstance(related, dict) else {}

    for key in ("top", "rising"):
        frame = data.get(key)
        if frame is None or frame.empty:
            continue
        for _, row in frame.head(5).iterrows():
            query = str(row.get("query", "")).strip()
            raw_value = row.get("value", 0)
            if not query:
                continue
            try:
                value = float(raw_value)
            except (TypeError, ValueError):
                value = 0.0
            candidates.append((query, value))

    return candidates


def suggest_topics(topics: list[str] | None = None, suggestion_count: int = DEFAULT_SUGGESTION_COUNT) -> list[TrendSuggestion]:
    client = get_trend_client()
    suggestions: list[TrendSuggestion] = []
    geo = os.getenv("TREND_GEO", "US")

    candidate_map: dict[str, TrendSuggestion] = {}
    clusters: dict[str, list[str]]
    if topics:
        clusters = {"Custom": topics}
    else:
        clusters = SEED_CLUSTERS

    for cluster_name, seeds in clusters.items():
        for seed in seeds:
            for topic, raw_score in _collect_related_queries(client, seed, geo):
                key = topic.strip().lower()
                if not key:
                    continue
                score = round(float(raw_score), 2)
                reason = f"Derived from {cluster_name} trends in the selected region."
                current = candidate_map.get(key)
                if current is None or score > current.score:
                    candidate_map[key] = TrendSuggestion(
                        topic=topic,
                        score=score,
                        cluster=cluster_name,
                        reason=reason,
                        generated_at=datetime.now(timezone.utc).isoformat(),
                    )

    suggestions = sorted(candidate_map.values(), key=lambda item: item.score, reverse=True)
    if not suggestions:
        fallback = [
            "AI Drone Swarms in Modern Warfare",
            "Hypersonic Missile Systems Explained",
            "Engineering Secrets of Ancient Roman Roads",
        ]
        suggestions = [
            TrendSuggestion(
                topic=topic,
                score=0.0,
                cluster="Fallback",
                reason="Trend API returned no candidates; using curated backup topics.",
                generated_at=datetime.now(timezone.utc).isoformat(),
            )
            for topic in fallback
        ]

    return suggestions[:suggestion_count]


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Suggest daily topic ideas from trend data.")
    parser.add_argument("topics", nargs="*", default=[], help="Optional custom seed topics")
    parser.add_argument("--count", type=int, default=DEFAULT_SUGGESTION_COUNT, help="Number of suggestions to return")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    load_env()
    args = parse_args(argv)
    suggestions = suggest_topics(args.topics, suggestion_count=max(1, args.count))
    print(json.dumps([asdict(item) for item in suggestions], indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())