"""Single-command orchestrator for VisionVault AI pipeline.

This runner executes:
1) FFmpeg processing for raw assets
2) LLM SEO metadata generation
3) YouTube upload for a selected processed output
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from typing import Optional

from processor import load_env as load_processor_env
from processor import process_batch
from seo_engine import generate_metadata
from uploader import UploadRequest, upload_video


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the full VisionVault AI pipeline.")
    parser.add_argument("--topic", required=True, help="Topic for SEO metadata generation")
    parser.add_argument("--input", default="raw_assets", help="Input raw asset directory")
    parser.add_argument("--output", default="processed_videos", help="Processed output directory")
    parser.add_argument("--logs", default="metadata_logs", help="Metadata log directory")
    parser.add_argument(
        "--status",
        default="private",
        choices=["draft", "private", "unlisted", "public"],
        help="YouTube upload visibility. draft is mapped to private.",
    )
    parser.add_argument(
        "--select-index",
        type=int,
        default=0,
        help="Processed video index to upload after sorting by name (default: 0).",
    )
    parser.add_argument(
        "--skip-upload",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Run processing + SEO generation only, without uploading.",
    )
    parser.add_argument(
        "--notify-subscribers",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Notify subscribers where applicable.",
    )
    parser.add_argument(
        "--shorts-remix-enabled",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Store a Shorts remixing preference in metadata.",
    )
    return parser.parse_args(argv)


def choose_output_video(processed_results: list, select_index: int) -> Path:
    if not processed_results:
        raise RuntimeError("No raw .mp4 files were found to process.")
    if select_index < 0 or select_index >= len(processed_results):
        raise IndexError(f"select-index {select_index} is out of range for {len(processed_results)} processed videos")
    return Path(processed_results[select_index].output_path).expanduser().resolve()


def main(argv: Optional[list[str]] = None) -> int:
    args = parse_args(argv)
    load_processor_env()

    input_dir = Path(args.input).expanduser().resolve()
    output_dir = Path(args.output).expanduser().resolve()
    logs_dir = Path(args.logs).expanduser().resolve()

    if not input_dir.exists():
        raise FileNotFoundError(f"Input folder does not exist: {input_dir}")

    processed_results = process_batch(input_dir, output_dir, logs_dir)
    selected_video = choose_output_video(processed_results, args.select_index)
    metadata = generate_metadata(args.topic)

    summary = {
        "processed": [asdict(item) for item in processed_results],
        "selected_video": str(selected_video),
        "seo": asdict(metadata),
    }

    if args.skip_upload:
        print(json.dumps(summary, indent=2, ensure_ascii=True))
        return 0

    upload_request = UploadRequest(
        video_path=str(selected_video),
        title=metadata.title,
        description=metadata.description,
        tags=metadata.tags,
        topic=args.topic,
        privacy_status=args.status,
        shorts_remix_enabled=args.shorts_remix_enabled,
        notify_subscribers=args.notify_subscribers,
    )

    upload_result = upload_video(upload_request)
    summary["upload"] = asdict(upload_result)
    print(json.dumps(summary, indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
