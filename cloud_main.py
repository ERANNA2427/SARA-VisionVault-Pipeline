"""Cloud Function entrypoint for the fully automated VisionVault AI pipeline.

Pipeline steps:
1) Find top military trend topic
2) Generate an 8-second 4K video via Veo API
3) Generate SEO metadata via Gemini Pro
4) Upload to YouTube (Creative Commons)
5) Post a viral-style top-level comment

This module is designed for Google Cloud Functions (Gen 2) with Cloud Scheduler.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

import google.auth
from google.auth.transport.requests import AuthorizedSession
from googleapiclient.errors import HttpError

from seo_engine import generate_metadata
from trend_scraper import suggest_topics
from uploader import UploadRequest, build_youtube_service, upload_video


def _env(name: str, default: Optional[str] = None) -> str:
    value = os.getenv(name, default)
    if value is None:
        raise EnvironmentError(f"Missing required environment variable: {name}")
    return value


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def select_top_military_topic() -> str:
    military_seeds = ["Military Technology", "Defense Technology", "Drone Warfare", "Naval Combat Systems"]
    suggestions = suggest_topics(military_seeds, suggestion_count=1)
    if not suggestions:
        return "Military Technology"
    return suggestions[0].topic


def _get_authorized_session() -> AuthorizedSession:
    creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    return AuthorizedSession(creds)


def _veo_predict_url(project_id: str, location: str, model_name: str) -> str:
    return (
        f"https://{location}-aiplatform.googleapis.com/v1/projects/{project_id}/locations/{location}/"
        f"publishers/google/models/{model_name}:predict"
    )


def _veo_operation_url(location: str, operation_name: str) -> str:
    return f"https://{location}-aiplatform.googleapis.com/v1/{operation_name}"


def _download_file(url: str, target_path: Path) -> None:
    import requests

    response = requests.get(url, timeout=300)
    response.raise_for_status()
    target_path.write_bytes(response.content)


def generate_veo_video(topic: str, output_path: Path) -> Dict[str, Any]:
    """Generate an 8s 4K MP4 with Veo and save it to output_path.

    Expected environment variables:
    - GOOGLE_CLOUD_PROJECT
    - VEO_LOCATION (default: us-central1)
    - VEO_MODEL (default: veo-3.1-generate-preview)
    """

    project_id = _env("GOOGLE_CLOUD_PROJECT")
    location = _env("VEO_LOCATION", "us-central1")
    model_name = _env("VEO_MODEL", "veo-3.1-generate-preview")
    timeout_seconds = int(_env("VEO_TIMEOUT_SECONDS", "900"))

    prompt = (
        f"Ultra cinematic 4K stock footage about {topic}. "
        "8 seconds, documentary realism, stable camera motion, dramatic lighting, no text overlays."
    )

    payload = {
        "instances": [
            {
                "prompt": prompt,
                "durationSeconds": 8,
                "resolution": "3840x2160",
                "aspectRatio": "16:9",
            }
        ]
    }

    session = _get_authorized_session()
    predict_url = _veo_predict_url(project_id, location, model_name)
    predict_resp = session.post(predict_url, json=payload, timeout=120)
    predict_resp.raise_for_status()
    predict_data = predict_resp.json()

    operation_name = predict_data.get("name")
    if not operation_name:
        raise RuntimeError(f"Veo predict response missing operation name: {predict_data}")

    op_url = _veo_operation_url(location, operation_name)
    started = time.time()
    while True:
        op_resp = session.get(op_url, timeout=120)
        op_resp.raise_for_status()
        op_data = op_resp.json()

        if op_data.get("done"):
            error = op_data.get("error")
            if error:
                raise RuntimeError(f"Veo generation failed: {error}")

            response = op_data.get("response", {})
            predictions = response.get("predictions", [])
            if not predictions:
                raise RuntimeError(f"Veo operation completed without predictions: {op_data}")

            candidate = predictions[0]
            video_uri = candidate.get("videoUri") or candidate.get("uri") or candidate.get("outputUri")
            if not video_uri:
                raise RuntimeError(f"No video URI in Veo response: {candidate}")

            _download_file(video_uri, output_path)
            return {
                "operation": operation_name,
                "video_uri": video_uri,
                "output_path": str(output_path),
            }

        if time.time() - started > timeout_seconds:
            raise TimeoutError(f"Timed out waiting for Veo operation: {operation_name}")

        time.sleep(10)


def build_viral_comment(topic: str, title: str) -> str:
    return (
        f"{title} just dropped. Which moment in this {topic.lower()} sequence hit hardest for you? "
        "Comment your take and share this with one history or defense fan."
    )


def post_top_level_comment(video_id: str, text: str) -> Dict[str, Any]:
    service = build_youtube_service()
    request = service.commentThreads().insert(
        part="snippet",
        body={
            "snippet": {
                "videoId": video_id,
                "topLevelComment": {"snippet": {"textOriginal": text}},
            }
        },
    )
    response = request.execute()
    return {
        "comment_thread_id": response.get("id"),
        "comment_id": response.get("snippet", {}).get("topLevelComment", {}).get("id"),
    }


def pin_comment_best_effort(video_id: str, comment_id: Optional[str]) -> Dict[str, Any]:
    """YouTube Data API does not currently support pinning comments programmatically.

    We return a structured result so orchestration logs remain explicit.
    """

    return {
        "video_id": video_id,
        "comment_id": comment_id,
        "pinned": False,
        "reason": "YouTube Data API does not expose a pin-comment endpoint.",
    }


def run_pipeline() -> Dict[str, Any]:
    topic = select_top_military_topic()

    with tempfile.TemporaryDirectory() as tmp_dir:
        video_path = Path(tmp_dir) / "veo_output.mp4"
        veo_result = generate_veo_video(topic, video_path)

        seo = generate_metadata(topic)
        requested_status = "public" if _env_bool("AUTO_PUBLISH", default=False) else "private"

        upload_request = UploadRequest(
            video_path=str(video_path),
            title=seo.title,
            description=seo.description,
            tags=seo.tags,
            topic=topic,
            privacy_status=requested_status,
            license="creativeCommon",
            shorts_remix_enabled=_env_bool("SHORTS_REMIX_ENABLED", default=False),
            notify_subscribers=_env_bool("NOTIFY_SUBSCRIBERS", default=False),
        )

        upload_result = upload_video(upload_request)

        comment_text = build_viral_comment(topic, seo.title)
        comment_result = post_top_level_comment(upload_result.video_id, comment_text)
        pin_result = pin_comment_best_effort(upload_result.video_id, comment_result.get("comment_id"))

    return {
        "topic": topic,
        "veo": veo_result,
        "seo": asdict(seo),
        "upload": asdict(upload_result),
        "comment": comment_result,
        "pin": pin_result,
        "completed_at": datetime.now(timezone.utc).isoformat(),
    }


def main(request):  # Google Cloud Functions HTTP signature
    """Cloud Scheduler-triggerable HTTP function.

    Deploy example:
    gcloud functions deploy visionvault-autopilot --gen2 --runtime=python312 --region=us-central1 --entry-point=main --trigger-http --allow-unauthenticated

    Cloud Scheduler should call this endpoint with POST and optional auth.
    """

    if request.method not in {"POST", "GET"}:
        return (json.dumps({"error": "Method not allowed"}), 405, {"Content-Type": "application/json"})

    try:
        result = run_pipeline()
        return (json.dumps(result, ensure_ascii=True), 200, {"Content-Type": "application/json"})
    except HttpError as exc:
        payload = {"error": "YouTube API error", "detail": str(exc)}
        return (json.dumps(payload, ensure_ascii=True), 502, {"Content-Type": "application/json"})
    except Exception as exc:
        payload = {"error": "Pipeline failed", "detail": str(exc)}
        return (json.dumps(payload, ensure_ascii=True), 500, {"Content-Type": "application/json"})
