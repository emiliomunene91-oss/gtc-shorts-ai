import argparse
import json
import re
import sys
from pathlib import Path

from faster_whisper import WhisperModel
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
]

TOPIC_HASHTAGS = {
    "ted": ["#TED", "#TEDtalk"],
    "reverse": ["#ReverseEngineering", "#BinaryAnalysis"],
    "security": ["#CyberSecurity", "#InfoSec", "#AppSec"],
    "vulnerability": ["#CyberSecurity", "#BugBounty"],
    "ai": ["#AI", "#ArtificialIntelligence"],
    "model": ["#AI", "#LLM"],
    "programming": ["#Coding", "#Programming", "#SoftwareEngineering"],
    "code": ["#Coding", "#Dev"],
}


def get_youtube_client(secrets_dir: Path):
    token_path = secrets_dir / "token.json"
    client_secret = secrets_dir / "client_secret.json"
    creds = None

    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not client_secret.exists():
                raise FileNotFoundError(f"Missing {client_secret}")
            flow = InstalledAppFlow.from_client_secrets_file(str(client_secret), SCOPES)
            creds = flow.run_local_server(port=0)
        token_path.write_text(creds.to_json(), encoding="utf-8")

    return build("youtube", "v3", credentials=creds)


def format_srt_time(sec: float) -> str:
    ms = int(round(max(0.0, sec) * 1000))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def transcribe_clip_srt(clip_path: Path, srt_path: Path, model: WhisperModel) -> str:
    segments, _ = model.transcribe(str(clip_path), vad_filter=True)
    lines = []
    texts = []
    idx = 1
    for seg in segments:
        txt = seg.text.strip()
        if not txt:
            continue
        texts.append(txt)
        lines.append(f"{idx}\n{format_srt_time(seg.start)} --> {format_srt_time(seg.end)}\n{txt}\n")
        idx += 1
    srt_path.write_text("\n".join(lines), encoding="utf-8")
    return " ".join(texts).strip()


def build_hashtags(transcript: str, account_tags: list[str]) -> list[str]:
    lower = transcript.lower()
    tags = ["#Shorts"]

    for tag in account_tags:
        clean = "#" + re.sub(r"[^A-Za-z0-9]", "", tag.lstrip("#"))
        if clean != "#" and clean not in tags:
            tags.append(clean)

    for kw, kw_tags in TOPIC_HASHTAGS.items():
        if re.search(rf"\b{re.escape(kw)}\b", lower):
            for t in kw_tags:
                if t not in tags:
                    tags.append(t)

    words = [w.lower() for w in re.findall(r"[A-Za-z]{5,}", lower)]
    stop = {"about", "there", "their", "which", "would", "could", "really", "because", "things", "models"}
    freq = {}
    for w in words:
        if w not in stop:
            freq[w] = freq.get(w, 0) + 1
    for w, _ in sorted(freq.items(), key=lambda x: x[1], reverse=True)[:3]:
        ht = "#" + w.capitalize()
        if ht not in tags:
            tags.append(ht)

    return tags[:10]


def make_title(transcript: str, hashtags: list[str], index: int) -> str:
    base = transcript.split(".")[0].strip() if transcript else f"Clip {index}"
    base = re.sub(r"\s+", " ", base)[:65].rstrip()
    suffix = " ".join(hashtags[:2])
    title = f"{base} {suffix}".strip()
    return title[:100]


def load_uploaded(log_path: Path) -> set[str]:
    if not log_path.exists():
        return set()
    return {line.strip() for line in log_path.read_text(encoding="utf-8").splitlines() if line.strip()}


def cleanup_stem_files(stem: str, clips_dir: Path, work_dir: Path, raw_dir: Path, uploaded: set[str]):
    clips = sorted(clips_dir.glob(f"{stem}_short_*.mp4"))
    remaining = [c for c in clips if c.name not in uploaded]
    if remaining:
        print(f"Skipping cleanup for {stem}: {len(remaining)} clip(s) still not uploaded.")
        return

    for clip in clips:
        clip.unlink(missing_ok=True)
        srt = work_dir / f"{clip.stem}.srt"
        srt.unlink(missing_ok=True)

    plan_file = work_dir / f"{stem}_plan.json"
    plan_file.unlink(missing_ok=True)

    for raw_file in raw_dir.glob(f"{stem}.*"):
        raw_file.unlink(missing_ok=True)

    print(f"Cleaned local media for {stem} (kept uploaded.txt and secrets/).")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stem", help="Video ID/stem, e.g. AwqbYqltMbI")
    parser.add_argument("--clips-dir", default="clips")
    parser.add_argument("--work-dir", default="work")
    parser.add_argument("--raw-dir", default="raw_videos")
    parser.add_argument("--secrets-dir", default="secrets")
    parser.add_argument("--privacy", default="private", choices=["private", "unlisted", "public"])
    parser.add_argument("--account-tags", nargs="*", default=["TechNewsReview", "GTC"])
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--cleanup", action="store_true", help="Delete local video/clip/plan/SRT files after all clips upload")
    args = parser.parse_args()

    clips_dir = Path(args.clips_dir)
    work_dir = Path(args.work_dir)
    raw_dir = Path(args.raw_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    clips = sorted(clips_dir.glob(f"{args.stem}_short_*.mp4"))
    if not clips:
        print(f"No clips found for {args.stem} in {clips_dir}/")
        sys.exit(1)

    plan_path = work_dir / f"{args.stem}_plan.json"
    plan_data = json.loads(plan_path.read_text(encoding="utf-8")) if plan_path.exists() else []

    log_path = Path("uploaded.txt")
    uploaded = load_uploaded(log_path)

    model = WhisperModel("small", device="cpu", compute_type="int8")
    youtube = None if args.dry_run else get_youtube_client(Path(args.secrets_dir))

    for i, clip in enumerate(clips, start=1):
        if clip.name in uploaded:
            print(f"Skipping already uploaded: {clip.name}")
            continue

        srt_path = work_dir / f"{clip.stem}.srt"
        transcript = transcribe_clip_srt(clip, srt_path, model)
        if not transcript and i - 1 < len(plan_data):
            transcript = plan_data[i - 1].get("text", "")

        hashtags = build_hashtags(transcript, args.account_tags)
        title = make_title(transcript, hashtags, i)
        description = (
            f"{transcript[:400]}\n\n"
            f"Source: https://youtu.be/{args.stem}\n"
            f"{' '.join(hashtags)}"
        )
        api_tags = [h.lstrip("#") for h in hashtags]

        print(f"\n[{i}/{len(clips)}] {clip.name}")
        print(f"  Title: {title}")
        print(f"  Hashtags: {' '.join(hashtags)}")
        print(f"  SRT: {srt_path}")

        if args.dry_run:
            continue

        body = {
            "snippet": {
                "title": title,
                "description": description,
                "tags": api_tags,
                "categoryId": "28",
            },
            "status": {
                "privacyStatus": args.privacy,
                "selfDeclaredMadeForKids": False,
            },
        }
        media = MediaFileUpload(str(clip), mimetype="video/mp4", resumable=True)
        resp = youtube.videos().insert(part="snippet,status", body=body, media_body=media).execute()
        video_id = resp["id"]
        print(f"  Uploaded Short ID: {video_id}")

        if srt_path.exists() and srt_path.stat().st_size > 0:
            cap_media = MediaFileUpload(str(srt_path), mimetype="application/octet-stream", resumable=False)
            youtube.captions().insert(
                part="snippet",
                body={
                    "snippet": {
                        "videoId": video_id,
                        "language": "en",
                        "name": "English",
                        "isDraft": False,
                    }
                },
                media_body=cap_media,
            ).execute()
            print(f"  Attached captions: {srt_path.name}")

        with log_path.open("a", encoding="utf-8") as f:
            f.write(f"{clip.name}\n")
        uploaded.add(clip.name)

    if args.cleanup and not args.dry_run:
        cleanup_stem_files(args.stem, clips_dir, work_dir, raw_dir, uploaded)


if __name__ == "__main__":
    main()