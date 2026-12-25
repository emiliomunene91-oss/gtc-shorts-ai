import argparse
import subprocess
import sys
from pathlib import Path

RAW_DIR = Path("raw_videos")
WORK_DIR = Path("work")
CLIPS_DIR = Path("clips")


def download_youtube(url: str) -> Path:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    output_template = str(RAW_DIR / "%(id)s.%(ext)s")
    cmd = [
        sys.executable, "-m", "yt_dlp",
        "-f", "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b",
        "--merge-output-format", "mp4",
        "-o", output_template,
        "--print", "after_move:filepath",
        url,
    ]
    result = subprocess.run(cmd, text=True, capture_output=True)
    if result.returncode != 0:
        err = (result.stderr or result.stdout or "").strip()
        raise RuntimeError(f"yt-dlp failed (exit {result.returncode}):\n{err}")

    lines = [ln.strip() for ln in result.stdout.splitlines() if ln.strip()]
    if not lines:
        raise RuntimeError("yt-dlp finished without printing an output path.")

    video_path = Path(lines[-1])
    if not video_path.exists():
        matches = sorted(RAW_DIR.glob(f"{video_path.stem}.*"))
        if not matches:
            raise FileNotFoundError(f"Download finished but no file found for {video_path.stem}")
        video_path = matches[0]
    return video_path


def main():
    parser = argparse.ArgumentParser(description="Download, clip, render, private-upload, and clean up YouTube Shorts.")
    parser.add_argument("url", nargs="?", help="YouTube video URL")
    parser.add_argument("max_clips", nargs="?", type=int, default=5, help="How many Shorts to plan (default: 5)")
    parser.add_argument("--privacy", default="private", choices=["private", "unlisted", "public"])
    parser.add_argument("--account-tags", nargs="*", default=["TechNewsReview", "GTC"])
    parser.add_argument("--no-upload", action="store_true", help="Render only; skip upload_batch.py")
    parser.add_argument("--cleanup", action="store_true", help="Delete local video/clip/plan/SRT files after upload succeeds")
    args = parser.parse_args()

    url = args.url or input("Paste YouTube link: ").strip()
    if not url:
        print("No URL provided.")
        sys.exit(1)

    max_clips = args.max_clips
    if args.url is None:
        count_in = input(f"How many Shorts? [default {max_clips}]: ").strip()
        if count_in:
            max_clips = int(count_in)

    print(f"Downloading: {url}")
    video_path = download_youtube(url)
    print(f"Saved to: {video_path}")

    stem = video_path.stem
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    plan_json = WORK_DIR / f"{stem}_plan.json"

    print(f"Transcribing and picking top {max_clips} moments...")
    subprocess.run(
        [sys.executable, "transcribe_and_plan.py", str(video_path), str(plan_json), str(max_clips)],
        check=True,
    )
    if not plan_json.exists() or plan_json.stat().st_size == 0:
        raise RuntimeError(f"Plan file was not created: {plan_json}")

    print("Rendering 9:16 YouTube Shorts...")
    subprocess.run(
        [sys.executable, "render_clips.py", str(video_path), str(plan_json), str(CLIPS_DIR)],
        check=True,
    )

    rendered = sorted(CLIPS_DIR.glob(f"{stem}_short_*.mp4"))
    if not rendered:
        raise RuntimeError(f"No clips were rendered into {CLIPS_DIR}/ for {stem}")

    print(f"\nDone! Rendered {len(rendered)} Shorts:")
    for clip in rendered:
        print(f"  - {clip}")

    if not args.no_upload:
        print(f"\nUploading {len(rendered)} Shorts as {args.privacy}...")
        cmd = [
            sys.executable,
            "upload_batch.py",
            stem,
            "--privacy",
            args.privacy,
            "--account-tags",
            *args.account_tags,
        ]
        if args.cleanup:
            cmd.append("--cleanup")
        subprocess.run(cmd, check=True)


if __name__ == "__main__":
    main()