"""YouTube upload workflow for VisionVault AI.

This module handles OAuth 2.0 authentication, uploads processed videos,
sets review-friendly defaults, and writes a local metadata manifest.

Notes:
- YouTube Data API does not provide a true "draft" publish state.
- The script maps draft-review uploads to privacyStatus="private".
- Shorts remix preferences are stored in the upload manifest because the
  public Data API does not expose a direct toggle for that setting.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import time
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, Optional

from dotenv import load_dotenv
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload
from seo_engine import generate_metadata

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]
DEFAULT_CATEGORY_ID = "27"  # Education
DEFAULT_LICENSE = "creativeCommon"
DEFAULT_PRIVACY_STATUS = "private"
MAX_RETRIES = 5
RETRY_BASE_SECONDS = 2.0


@dataclass
class UploadRequest:
    video_path: str
    title: str
    description: str
    tags: list[str]
    topic: str
    privacy_status: str = "private"
    shorts_remix_enabled: bool = False
    notify_subscribers: bool = False
    made_for_kids: bool = False
    category_id: str = DEFAULT_CATEGORY_ID
    license: str = DEFAULT_LICENSE


@dataclass
class UploadResult:
    video_id: str
    video_url: str
    manifest_path: str
    uploaded_at: str


def load_env() -> None:
    load_dotenv()


def getenv_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def is_auto_publish_enabled() -> bool:
    return getenv_bool("AUTO_PUBLISH", default=False)


def get_env_path(name: str, default: str) -> Path:
    value = os.getenv(name, default)
    return Path(value).expanduser().resolve()


def get_credentials() -> Credentials:
    client_secret_file = get_env_path("YOUTUBE_CLIENT_SECRETS_FILE", "client_secret.json")
    token_file = get_env_path("YOUTUBE_TOKEN_FILE", "token.json")

    creds: Optional[Credentials] = None
    if token_file.exists():
        creds = Credentials.from_authorized_user_file(str(token_file), SCOPES)

    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    elif not creds or not creds.valid:
        if not client_secret_file.exists():
            raise FileNotFoundError(
                f"OAuth client file not found: {client_secret_file}. Set YOUTUBE_CLIENT_SECRETS_FILE."
            )
        flow = InstalledAppFlow.from_client_secrets_file(str(client_secret_file), SCOPES)
        creds = flow.run_local_server(port=0)
        token_file.parent.mkdir(parents=True, exist_ok=True)
        token_file.write_text(creds.to_json(), encoding="utf-8")

    return creds


def build_youtube_service():
    creds = get_credentials()
    return build("youtube", "v3", credentials=creds)


def normalize_privacy_status(status: str) -> str:
    normalized = (status or "").strip().lower()
    if normalized in {"draft", "private"}:
        return "private"
    if normalized in {"unlisted", "public"}:
        return normalized
    raise ValueError("privacy_status must be one of: draft, private, unlisted, public")


def chunk_tags(tags: Iterable[str], max_chars: int = 500) -> list[str]:
    selected: list[str] = []
    current_length = 0
    for tag in tags:
        clean_tag = tag.strip()
        if not clean_tag:
            continue
        projected = current_length + len(clean_tag) + (1 if selected else 0)
        if projected > max_chars:
            break
        selected.append(clean_tag)
        current_length = projected
    return selected


def make_manifest_path(video_path: Path, metadata_logs_dir: Path) -> Path:
    metadata_logs_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return metadata_logs_dir / f"{video_path.stem}_{timestamp}.json"


def write_upload_manifest(request: UploadRequest, manifest_path: Path, video_id: str | None = None) -> None:
    auto_publish = is_auto_publish_enabled()
    effective_privacy_status = "public" if auto_publish else "private"
    payload: Dict[str, Any] = {
        "topic": request.topic,
        "video_path": request.video_path,
        "title": request.title,
        "description": request.description,
        "tags": request.tags,
        "privacy_status": request.privacy_status,
        "effective_privacy_status": effective_privacy_status,
        "auto_publish": auto_publish,
        "category_id": request.category_id,
        "license": request.license,
        "shorts_remix_enabled": request.shorts_remix_enabled,
        "notify_subscribers": request.notify_subscribers,
        "made_for_kids": request.made_for_kids,
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
    }
    if video_id:
        payload["video_id"] = video_id
        payload["video_url"] = f"https://www.youtube.com/watch?v={video_id}"

    manifest_path.write_text(json.dumps(payload, indent=2, ensure_ascii=True), encoding="utf-8")


def upload_video(request: UploadRequest) -> UploadResult:
    video_path = Path(request.video_path).expanduser().resolve()
    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")

    auto_publish = is_auto_publish_enabled()
    privacy_status = "public" if auto_publish else "private"
    service = build_youtube_service()

    metadata_logs_dir = get_env_path("METADATA_LOGS_DIR", "metadata_logs")
    manifest_path = make_manifest_path(video_path, metadata_logs_dir)

    body = {
        "snippet": {
            "title": request.title,
            "description": request.description,
            "tags": chunk_tags(request.tags),
            "categoryId": request.category_id,
        },
        "status": {
            "privacyStatus": privacy_status,
            "license": request.license,
            "selfDeclaredMadeForKids": request.made_for_kids,
        },
    }

    media = MediaFileUpload(str(video_path), chunksize=1024 * 1024 * 8, resumable=True)
    request_kwargs = {
        "part": "snippet,status",
        "body": body,
        "media_body": media,
        "notifySubscribers": request.notify_subscribers,
    }

    response = None
    last_error: Exception | None = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            insert_request = service.videos().insert(**request_kwargs)
            response = None
            while response is None:
                _, response = insert_request.next_chunk()
            break
        except HttpError as exc:
            last_error = exc
            if attempt >= MAX_RETRIES:
                raise
            sleep_for = RETRY_BASE_SECONDS ** attempt
            logging.warning("Upload attempt %s failed; retrying in %.1f seconds.", attempt, sleep_for)
            time.sleep(sleep_for)
        except Exception as exc:
            last_error = exc
            if attempt >= MAX_RETRIES:
                raise
            sleep_for = RETRY_BASE_SECONDS ** attempt
            logging.warning("Upload attempt %s failed; retrying in %.1f seconds.", attempt, sleep_for)
            time.sleep(sleep_for)

    if not response:
        raise RuntimeError("Upload did not return a response") from last_error

    video_id = response.get("id")
    if not video_id:
        raise RuntimeError("Upload succeeded but no video ID was returned")

    write_upload_manifest(request, manifest_path, video_id=video_id)

    return UploadResult(
        video_id=video_id,
        video_url=f"https://www.youtube.com/watch?v={video_id}",
        manifest_path=str(manifest_path),
        uploaded_at=datetime.now(timezone.utc).isoformat(),
    )


def build_request_from_args(args: argparse.Namespace) -> UploadRequest:
    tags = [tag.strip() for tag in args.tags.split(",") if tag.strip()] if args.tags else []
    title = args.title
    description = args.description

    if not title or not description or not tags:
        generated = generate_metadata(args.topic)
        title = title or generated.title
        description = description or generated.description
        if not tags:
            tags = generated.tags

    return UploadRequest(
        video_path=args.video,
        title=title,
        description=description,
        tags=tags,
        topic=args.topic,
        privacy_status=args.status,
        shorts_remix_enabled=args.shorts_remix_enabled,
        notify_subscribers=args.notify_subscribers,
        made_for_kids=args.made_for_kids,
    )


def parse_args(argv: Optional[list[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Upload a processed VisionVault AI video to YouTube.")
    parser.add_argument("--video", required=True, help="Path to the processed .mp4 file")
    parser.add_argument("--topic", required=True, help="Topic used for the upload manifest")
    parser.add_argument("--title", default="", help="YouTube title. Auto-generated when omitted.")
    parser.add_argument("--description", default="", help="YouTube description. Auto-generated when omitted.")
    parser.add_argument("--tags", default="", help="Comma-separated tags. Auto-generated when omitted.")
    parser.add_argument(
        "--status",
        default=DEFAULT_PRIVACY_STATUS,
        choices=["draft", "private", "unlisted", "public"],
        help="Requested upload visibility; AUTO_PUBLISH env flag controls final public/private behavior.",
    )
    parser.add_argument(
        "--shorts-remix-enabled",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Track whether Shorts remixing should be allowed.",
    )
    parser.add_argument(
        "--notify-subscribers",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Notify subscribers on publish where applicable.",
    )
    parser.add_argument(
        "--made-for-kids",
        action=argparse.BooleanOptionalAction,
        default=False,
        help="Mark the upload as made for kids.",
    )
    return parser.parse_args(argv)


def main(argv: Optional[list[str]] = None) -> int:
    load_env()
    args = parse_args(argv)
    request = build_request_from_args(args)

    try:
        result = upload_video(request)
    except Exception as exc:
        logging.exception("Upload failed: %s", exc)
        return 1

    print(json.dumps(asdict(result), indent=2, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
