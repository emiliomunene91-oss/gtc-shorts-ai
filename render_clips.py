import json
import subprocess
import sys
from pathlib import Path

FILTER_9_16 = (
    "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
    "crop=1080:1920,boxblur=20:5[bg];"
    "[0:v]scale=1080:-2:force_original_aspect_ratio=decrease[fg];"
    "[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1,format=yuv420p[v]"
)

def render_all(video_path: str, plan_json: str, out_dir: str):
    video = Path(video_path)
    plan_file = Path(plan_json)
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    if not video.exists():
        raise FileNotFoundError(f"Missing source video: {video}")
    if not plan_file.exists():
        raise FileNotFoundError(f"Missing plan JSON: {plan_file}")

    plan = json.loads(plan_file.read_text())
    if not plan:
        raise RuntimeError(f"Plan JSON is empty: {plan_file}")

    stem = video.stem
    rendered_count = 0

    for i, item in enumerate(plan, start=1):
        start = float(item["start"])
        end = float(item["end"])
        duration = end - start
        if not (5.0 <= duration <= 180.0):
            print(f"Skipping clip {i}: duration {duration:.1f}s out of bounds")
            continue

        dest = out_path / f"{stem}_short_{i:02d}.mp4"
        print(f"[{i}/{len(plan)}] Rendering {dest.name} ({start}s -> {end}s)...")
        cmd = [
            "ffmpeg", "-y",
            "-ss", str(start),
            "-t", str(duration),
            "-i", str(video),
            "-filter_complex", FILTER_9_16,
            "-map", "[v]", "-map", "0:a?",
            "-c:v", "libx264", "-crf", "21", "-preset", "veryfast",
            "-c:a", "aac", "-b:a", "128k",
            str(dest),
        ]
        subprocess.run(cmd, check=True)
        rendered_count += 1
        print(f"Saved: {dest}")

    if rendered_count == 0:
        raise RuntimeError("No clips were rendered.")

if __name__ == "__main__":
    if len(sys.argv) < 4:
        print("Usage: python render_clips.py <video> <plan.json> <out_dir>")
        sys.exit(1)
    render_all(sys.argv[1], sys.argv[2], sys.argv[3])
