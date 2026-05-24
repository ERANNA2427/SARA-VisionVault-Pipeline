"""FFmpeg-based processing for VisionVault AI raw footage.

The processor applies a subtle bottom-right watermark and normalizes audio
levels before writing files into the processed_videos folder.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

DEFAULT_WATERMARK_TEXT = "VisionVault AI"
DEFAULT_VIDEO_EXTENSIONS = {".mp4"}


@dataclass
class ProcessingResult:
    source_path: str
    output_path: str
    status: str
    processed_at: str
    watermark_text: str


def load_env() -> None:
    load_dotenv()


def find_videos(input_dir: Path) -> list[Path]:
    return sorted(
        path for path in input_dir.iterdir() if path.is_file() and path.suffix.lower() in DEFAULT_VIDEO_EXTENSIONS
    )


def build_drawtext_filter(watermark_text: str, font_file: str | None, font_size: int, opacity: float) -> str:
    escaped_text = watermark_text.replace("\\", r"\\").replace(":", r"\:").replace("'", r"\'")
    parts = [f"text='{escaped_text}'", "x=w-tw-24", "y=h-th-24", f"fontsize={font_size}"]
    if font_file:
        parts.append(f"fontfile='{font_file}'")
    else:
        parts.append("font='Arial'")
    parts.append(f"fontcolor=white@{opacity}")
    parts.append("box=1")
    parts.append("boxcolor=black@0.25")
    parts.append("boxborderw=8")
    return "drawtext=" + ":".join(parts)


def build_ffmpeg_command(
    source_path: Path,
    output_path: Path,
    watermark_text: str,
    font_file: str | None,
    font_size: int,
    opacity: float,
) -> list[str]:
    video_filter = build_drawtext_filter(watermark_text, font_file, font_size, opacity)
    audio_filter = "loudnorm=I=-16:LRA=11:TP=-1.5"
    return [
        "ffmpeg",
        "-y",
        "-i",
        str(source_path),
        "-vf",
        video_filter,
        "-af",
        audio_filter,
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-movflags",
        "+faststart",
        str(output_path),
    ]


def process_video(source_path: Path, output_dir: Path, logs_dir: Path) -> ProcessingResult:
    output_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)

    watermark_text = os.getenv("WATERMARK_TEXT", DEFAULT_WATERMARK_TEXT)
    font_file = os.getenv("WATERMARK_FONT_FILE") or None
    font_size = int(os.getenv("WATERMARK_FONT_SIZE", "24"))
    opacity = float(os.getenv("WATERMARK_OPACITY", "0.55"))

    output_path = output_dir / f"{source_path.stem}_processed.mp4"
    command = build_ffmpeg_command(source_path, output_path, watermark_text, font_file, font_size, opacity)

    completed = subprocess.run(command, capture_output=True, text=True, check=False)
    if completed.returncode != 0:
        raise RuntimeError(f"FFmpeg failed for {source_path.name}: {completed.stderr.strip()}")

    log_path = logs_dir / f"{source_path.stem}_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.json"
    payload = ProcessingResult(
        source_path=str(source_path),
        output_path=str(output_path),
        status="processed",
        processed_at=datetime.now(timezone.utc).isoformat(),
        watermark_text=watermark_text,
    )
    log_path.write_text(json.dumps(asdict(payload), indent=2, ensure_ascii=True), encoding="utf-8")
    return payload


def process_batch(input_dir: Path, output_dir: Path, logs_dir: Path) -> list[ProcessingResult]:
    results: list[ProcessingResult] = []
    for video_path in find_videos(input_dir):
        results.append(process_video(video_path, output_dir, logs_dir))
    return results


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Process raw VisionVault AI footage with FFmpeg.")
    parser.add_argument("--input", default="raw_assets", help="Folder containing raw .mp4 assets")
    parser.add_argument("--output", default="processed_videos", help="Folder for processed videos")
    parser.add_argument("--logs", default="metadata_logs", help="Folder for processing logs")
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    load_env()
    args = parse_args(argv)
    input_dir = Path(args.input).expanduser().resolve()
    output_dir = Path(args.output).expanduser().resolve()
    logs_dir = Path(args.logs).expanduser().resolve()

    if not input_dir.exists():
        raise FileNotFoundError(f"Input folder does not exist: {input_dir}")

    results = process_batch(input_dir, output_dir, logs_dir)
    print(json.dumps([asdict(result) for result in results], indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())