from __future__ import annotations

import io
import json
import importlib
import time
from contextlib import redirect_stderr, redirect_stdout
from typing import Any

import pipeline_runner


STATUS_OPTIONS = ["draft", "private", "unlisted", "public"]


def _get_streamlit() -> Any:
	try:
		return importlib.import_module("streamlit")
	except ModuleNotFoundError as exc:  # pragma: no cover - surfaces as a friendly runtime error.
		raise RuntimeError("Streamlit is required to run this dashboard. Install dependencies first.") from exc


def _build_pipeline_argv(
	topic: str,
	status: str,
	select_index: int,
	skip_upload: bool,
	notify_subscribers: bool,
	shorts_remix_enabled: bool,
) -> list[str]:
	argv = [
		"--topic",
		topic,
		"--status",
		status,
		"--select-index",
		str(select_index),
	]
	if skip_upload:
		argv.append("--skip-upload")
	if notify_subscribers:
		argv.append("--notify-subscribers")
	if shorts_remix_enabled:
		argv.append("--shorts-remix-enabled")
	return argv


def _extract_summary(stdout_text: str) -> dict[str, Any] | None:
	payload = stdout_text.strip()
	if not payload:
		return None

	try:
		parsed = json.loads(payload)
	except json.JSONDecodeError:
		parsed = None

	if isinstance(parsed, dict):
		return parsed

	lines = payload.splitlines()
	for start_index, line in enumerate(lines):
		if not line.lstrip().startswith("{"):
			continue
		candidate = "\n".join(lines[start_index:])
		try:
			parsed = json.loads(candidate)
		except json.JSONDecodeError:
			continue
		if isinstance(parsed, dict):
			return parsed

	return None


def _run_pipeline(argv: list[str]) -> tuple[int | None, dict[str, Any] | None, str, str, Exception | None]:
	stdout_buffer = io.StringIO()
	stderr_buffer = io.StringIO()
	error: Exception | None = None
	exit_code: int | None = None

	try:
		with redirect_stdout(stdout_buffer), redirect_stderr(stderr_buffer):
			exit_code = pipeline_runner.main(argv)
	except Exception as exc:  # pragma: no cover - surfaced in Streamlit UI.
		error = exc

	stdout_text = stdout_buffer.getvalue()
	stderr_text = stderr_buffer.getvalue()
	summary = _extract_summary(stdout_text)
	return exit_code, summary, stdout_text, stderr_text, error


def _run_mock_pipeline(
	st: Any,
	topic: str,
	status: str,
	select_index: int,
	skip_upload: bool,
	notify_subscribers: bool,
	shorts_remix_enabled: bool,
) -> dict[str, Any]:
	progress_messages = [
		"Simulating FFmpeg compilation...",
		"Mocking LLM SEO generation...",
		"Faking YouTube payload handshake...",
	]

	status_box = st.empty()
	progress_box = st.empty()
	status_box.info("Starting mock pipeline execution...")

	for message in progress_messages:
		progress_box.write(message)
		time.sleep(1)

	dummy_summary = {
		"mode": "mock",
		"pipeline": "SARA Pipeline",
		"topic": topic,
		"status": status,
		"select_index": select_index,
		"skip_upload": skip_upload,
		"notify_subscribers": notify_subscribers,
		"shorts_remix_enabled": shorts_remix_enabled,
		"stages": {
			"ffmpeg": {"status": "simulated", "duration_seconds": 1.0},
			"seo": {"status": "simulated", "duration_seconds": 1.0},
			"upload": {
				"status": "simulated",
				"duration_seconds": 1.0,
				"video_id": "mock_video_12345",
				"video_url": "https://www.youtube.com/watch?v=mock_video_12345",
			},
		},
		"summary": "Mock mode completed successfully. No external services were called.",
		"mock_latency_seconds": 3.0,
		"generated_at": "2026-05-24T00:00:00Z",
	}

	status_box.success("Mock pipeline completed successfully.")
	progress_box.empty()
	return dummy_summary


def _inject_theme(st: Any) -> None:
	st.markdown(
		"""
		<style>
		:root {
			color-scheme: dark;
		}

		.stApp {
			background:
				radial-gradient(circle at top left, rgba(32, 56, 86, 0.42), transparent 32%),
				radial-gradient(circle at top right, rgba(18, 81, 120, 0.24), transparent 28%),
				linear-gradient(180deg, #07111f 0%, #0a1526 52%, #050b14 100%);
			color: #e8eef9;
		}

		section[data-testid="stSidebar"] {
			background: linear-gradient(180deg, rgba(8, 18, 33, 0.98), rgba(11, 22, 39, 0.94));
			border-right: 1px solid rgba(148, 163, 184, 0.16);
		}

		.block-container {
			padding-top: 2rem;
			padding-bottom: 2.5rem;
		}

		.hero-card {
			padding: 1.4rem 1.5rem;
			border-radius: 24px;
			border: 1px solid rgba(148, 163, 184, 0.16);
			background: linear-gradient(135deg, rgba(14, 28, 48, 0.94), rgba(8, 16, 29, 0.82));
			box-shadow: 0 24px 70px rgba(0, 0, 0, 0.28);
			margin-bottom: 1rem;
		}

		.hero-kicker {
			text-transform: uppercase;
			letter-spacing: 0.22em;
			font-size: 0.72rem;
			color: #7dd3fc;
			margin-bottom: 0.55rem;
		}

		.hero-card h1 {
			font-size: 2.25rem;
			line-height: 1.05;
			margin: 0 0 0.5rem 0;
			color: #f8fbff;
		}

		.hero-card p {
			margin: 0;
			color: rgba(226, 232, 240, 0.82);
			font-size: 1rem;
		}

		div[data-testid="stButton"] button {
			min-height: 4.5rem;
			border-radius: 18px;
			border: 1px solid rgba(125, 211, 252, 0.28);
			background: linear-gradient(135deg, #38bdf8 0%, #2563eb 56%, #1d4ed8 100%);
			color: #f8fbff;
			font-size: 1.2rem;
			font-weight: 800;
			letter-spacing: 0.02em;
			box-shadow: 0 18px 46px rgba(37, 99, 235, 0.34);
		}

		div[data-testid="stButton"] button:hover {
			border-color: rgba(186, 230, 253, 0.56);
			box-shadow: 0 20px 56px rgba(37, 99, 235, 0.45);
		}

		div[data-testid="stMetric"] {
			background: rgba(8, 18, 33, 0.7);
			border: 1px solid rgba(148, 163, 184, 0.16);
			border-radius: 18px;
			padding: 0.4rem 0.7rem;
		}

		div[data-testid="stJson"] {
			border-radius: 18px;
			border: 1px solid rgba(148, 163, 184, 0.16);
			overflow: hidden;
		}

		.sidebar-note {
			padding: 0.9rem 1rem;
			border-radius: 16px;
			background: rgba(15, 23, 42, 0.72);
			border: 1px solid rgba(125, 211, 252, 0.16);
			color: rgba(226, 232, 240, 0.82);
		}
		</style>
		""",
		unsafe_allow_html=True,
	)


def render_app() -> None:
	st = _get_streamlit()

	st.set_page_config(
		page_title="SARA Pipeline Dashboard",
		page_icon="🚀",
		layout="wide",
		initial_sidebar_state="expanded",
	)

	_inject_theme(st)

	if "last_summary" not in st.session_state:
		st.session_state.last_summary = None
	if "last_error" not in st.session_state:
		st.session_state.last_error = None
	if "last_stdout" not in st.session_state:
		st.session_state.last_stdout = ""
	if "last_stderr" not in st.session_state:
		st.session_state.last_stderr = ""

	st.sidebar.markdown("## Pipeline Controls")
	st.sidebar.markdown(
		'<div class="sidebar-note">Draft status is normalized by the backend to private upload review mode.</div>',
		unsafe_allow_html=True,
	)
	st.sidebar.divider()
	topic = st.sidebar.text_input(
		"Topic",
		value="Cinematic stock footage",
		help="Topic used for SEO generation and upload metadata.",
	)
	status = st.sidebar.selectbox(
		"Visibility status",
		options=STATUS_OPTIONS,
		index=1,
		help="Draft maps to private review mode in the backend.",
	)
	select_index = st.sidebar.number_input(
		"Select index",
		min_value=0,
		max_value=9999,
		value=0,
		step=1,
		help="Processed video index selected after sorting by name.",
	)
	skip_upload = st.sidebar.checkbox(
		"Skip upload",
		value=False,
		help="Run processing and SEO generation only.",
	)
	enable_dry_run = st.sidebar.checkbox(
		"Enable Dry-Run (Mock Mode)",
		value=False,
		help="Simulate the pipeline locally without FFmpeg, LLM, or upload side effects.",
	)
	notify_subscribers = st.sidebar.checkbox(
		"Notify subscribers",
		value=False,
		help="Pass the notification flag through to the uploader.",
	)
	shorts_remix_enabled = st.sidebar.checkbox(
		"Shorts remix enabled",
		value=False,
		help="Store the Shorts remix preference in the metadata.",
	)

	st.markdown(
		"""
		<div class="hero-card">
			<div class="hero-kicker">VisionVault AI</div>
			<h1>SARA Pipeline Control Center</h1>
			<p>A polished Streamlit front end for orchestrating processing, SEO generation, and review-ready uploads from one place.</p>
		</div>
		""",
		unsafe_allow_html=True,
	)

	top_left, top_middle, top_right = st.columns(3)
	with top_left:
		st.metric("Topic", topic or "Not set")
	with top_middle:
		st.metric("Visibility", status)
	with top_right:
		st.metric("Selected index", int(select_index))

	action_col, spacer = st.columns([2.2, 0.8])
	with action_col:
		trigger = st.button("🚀 Trigger SARA Pipeline", type="primary", use_container_width=True)
	with spacer:
		st.caption("Uses the backend CLI contract and captures the final JSON summary.")

	if trigger:
		if not topic.strip():
			st.error("Topic is required before launching the pipeline.")
		elif enable_dry_run:
			st.info("Dry-run enabled: the backend will not be called.")
			with st.spinner("SARA Pipeline is running processing, generating SEO, and updating logs..."):
				summary = _run_mock_pipeline(
					st,
					topic=topic.strip(),
					status=status,
					select_index=int(select_index),
					skip_upload=skip_upload,
					notify_subscribers=notify_subscribers,
					shorts_remix_enabled=shorts_remix_enabled,
				)

			st.session_state.last_summary = summary
			st.session_state.last_stdout = json.dumps(summary, indent=2, ensure_ascii=True)
			st.session_state.last_stderr = ""
			st.session_state.last_error = None
			st.success("Mock pipeline completed successfully. Dummy JSON response shown below.")
		else:
			argv = _build_pipeline_argv(
				topic=topic.strip(),
				status=status,
				select_index=int(select_index),
				skip_upload=skip_upload,
				notify_subscribers=notify_subscribers,
				shorts_remix_enabled=shorts_remix_enabled,
			)

			with st.spinner("SARA Pipeline is running processing, generating SEO, and updating logs..."):
				exit_code, summary, stdout_text, stderr_text, error = _run_pipeline(argv)

			st.session_state.last_summary = summary
			st.session_state.last_stdout = stdout_text
			st.session_state.last_stderr = stderr_text
			st.session_state.last_error = error

			if error is not None:
				st.error(f"Pipeline execution failed: {error}")
				st.exception(error)
			elif exit_code not in (None, 0):
				st.error(f"Pipeline exited with status code {exit_code}.")
			elif summary is not None:
				st.success("Pipeline completed successfully. JSON summary captured below.")
			else:
				st.success("Pipeline completed, but no JSON summary was captured. Raw output is shown below.")

	if st.session_state.last_summary is not None:
		st.subheader("Latest Pipeline Summary")
		st.json(st.session_state.last_summary)
		st.success("Most recent run is available in the dashboard.")
	elif st.session_state.last_error is None and not trigger:
		st.info("Run the pipeline to generate a summary and upload manifest details.")

	with st.expander("Execution Details", expanded=False):
		st.write("CLI arguments passed to the backend:")
		st.code(
			" ".join(
				[
					"python",
					"pipeline_runner.py",
					*(
						_build_pipeline_argv(
							topic=topic.strip() or "<topic>",
							status=status,
							select_index=int(select_index),
							skip_upload=skip_upload,
							notify_subscribers=notify_subscribers,
							shorts_remix_enabled=shorts_remix_enabled,
						)
					),
				]
			),
			language="bash",
		)

		if st.session_state.last_stdout:
			st.write("Captured stdout:")
			st.code(st.session_state.last_stdout, language="json")

		if st.session_state.last_stderr:
			st.write("Captured stderr:")
			st.code(st.session_state.last_stderr, language="text")


def main() -> None:
	render_app()


if __name__ == "__main__":
	main()
