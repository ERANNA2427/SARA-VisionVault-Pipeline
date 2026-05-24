# VisionVault AI Pipeline

VisionVault AI is a Python-based backend pipeline for producing and uploading 4K cinematic stock-footage content with a repeatable, review-friendly workflow.

## Goals

- Ingest raw `.mp4` assets from `raw_assets/`
- Process videos with FFmpeg for watermarking and audio normalization
- Generate SEO metadata from a topic prompt with an LLM API
- Upload via the YouTube Data API with OAuth 2.0
- Track trend ideas from lightweight trend sources
- Keep secrets and API keys isolated in `.env`

## Project Layout

```text
.
├── raw_assets/
├── processed_videos/
├── metadata_logs/
├── tests/
├── processor.py
├── seo_engine.py
├── trend_scraper.py
├── uploader.py
├── pipeline_runner.py
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

## Pipeline Overview

### 1) Asset Processing

A processing script should scan `raw_assets/` for `.mp4` files, then:

- Apply a subtle bottom-right `VisionVault AI` watermark
- Normalize audio levels with FFmpeg loudness filters
- Write the finished file into `processed_videos/`
- Record a processing log in `metadata_logs/`

Suggested FFmpeg filters:

- Video watermark: `drawtext` or a small PNG overlay
- Audio normalization: `loudnorm`

Run the processor with:

```bash
python processor.py --input raw_assets --output processed_videos --logs metadata_logs
```

### 2) AI SEO Engine

A metadata generator should accept a topic and produce:

- A high-CTR title
- A 500-word SEO description with licensing information
- Up to 500 characters of tags

Recommended output format:

- `title`
- `description`
- `tags`
- `topic`
- `generated_at`

Run the metadata generator with:

```bash
python seo_engine.py --topic "Ancient History"
```

### 3) YouTube Upload Flow

The uploader should:

- Authenticate with OAuth 2.0
- Upload a processed `.mp4`
- Set category to Education (`categoryId = 27`)
- Set license to Creative Commons Attribution (`creativeCommon`)
- Support review-mode uploads as `private`
- Preserve a draft review intent in the metadata log
- Allow a Shorts remix preference to be stored for post-upload review

Important note: YouTube Data API does not expose a true draft status. For human review, use `private` as the upload state and track the intent in your metadata log.

Run the uploader with:

```bash
python uploader.py --video processed_videos/example.mp4 --topic "Ancient History" --title "..." --description "..." --tags "..." --status private
```

Run the full pipeline with one command:

```bash
python pipeline_runner.py --topic "Ancient History" --status draft
```

Dry run (process + SEO only):

```bash
python pipeline_runner.py --topic "US Military Technology" --skip-upload
```

### 4) Trend Scraper

A lightweight trend helper can monitor topic signals such as:

- US Military Technology
- Ancient History

Recommended options:

- `pytrends` for Google Trends
- `beautifulsoup4` for scrape-safe pages

Run the trend scraper with:

```bash
python trend_scraper.py
```

### 5) Security

Keep secrets out of source control:

- Store API keys in `.env`
- Keep `client_secret.json` outside versioned output folders
- Never commit OAuth tokens or raw key files

Recommended environment variables:

- `YOUTUBE_CLIENT_SECRETS_FILE`
- `YOUTUBE_TOKEN_FILE`
- `METADATA_LOGS_DIR`
- `LLM_API_KEY`
- `LLM_API_BASE_URL`
- `LLM_MODEL`
- `OPENAI_API_KEY` if using OpenAI-compatible APIs
- `TREND_GEO`
- `WATERMARK_TEXT`
- `WATERMARK_FONT_FILE`

Copy `.env.example` to `.env` and fill in your local values. Keep client secrets, OAuth tokens, and API keys out of source control.

You can also use `OPENAI_API_KEY` if your metadata model is OpenAI-compatible.

## Setup

1. Create and activate a virtual environment.
2. Install dependencies from `requirements.txt`.
3. Place your OAuth client file in a secure location.
4. Copy your secrets into a local `.env` file.
5. Run the uploader against a processed video and generated metadata.

## Testing

Run unit tests with:

```bash
pytest
```

## Upload Notes

Recommended upload defaults:

- Privacy: `private` for review uploads
- Category: Education
- License: Creative Commons - Attribution
- Shorts remixing preference: tracked in metadata until a post-upload API-supported workflow is confirmed

## Next Modules To Add

- `processor.py` for FFmpeg-based video preparation
- `seo_engine.py` for LLM metadata generation
- `trend_scraper.py` for trend monitoring
- `uploader.py` for YouTube upload automation

## Operational Caution

This repository should only be used for content you own or are licensed to distribute. Upload automation should always preserve human review checkpoints before public release.