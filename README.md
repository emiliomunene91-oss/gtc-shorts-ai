# auto-shorts-ai

Automated Python pipeline for **Tech News Review** that downloads source videos, plans candidate moments, renders **9:16 vertical YouTube Shorts** with blurred backgrounds, generates per-clip `.srt` captions and hashtags, uploads via **YouTube Data API v3** (defaulting to `private`), and optionally cleans up local media after upload.

## Pipeline Overview

1. **Ingest (`clip_from_url.py`)** — Downloads source media with `yt-dlp` into `raw_videos/`, validates outputs, runs transcription/planning and rendering, and optionally chains into `upload_batch.py`.
2. **Transcribe & Plan (`transcribe_and_plan.py`)** — Uses `faster-whisper` to detect speech and output clip windows into `work/<stem>_plan.json`.
3. **Render (`render_clips.py`)** — Uses `FFmpeg` to compose `1080x1920` (`9:16`) clips with a blurred background and centered foreground (`libx264` + `AAC`) in `clips/`.
4. **Caption, Upload & Cleanup (`upload_batch.py`)** — Re-transcribes each rendered clip to an `.srt` file, builds topic + account hashtags, uploads via YouTube Data API v3 (`videos.insert` + `captions.insert`), tracks completed filenames in `uploaded.txt`, and optionally deletes local media for completed stems with `--cleanup`.

## Project Layout

```text
gtc-shorts-ai/
├── clip_from_url.py          # Main CLI entry point
├── transcribe_and_plan.py    # Speech transcription & clip planning
├── render_clips.py           # 9:16 FFmpeg batch renderer
├── upload_batch.py           # SRT generation, hashtags, YouTube upload, cleanup
├── uploaded.txt              # Deduplication log of uploaded clip filenames
├── secrets/                  # Local-only OAuth credentials (gitignored)
│   ├── client_secret.json    # Google Cloud OAuth Desktop client JSON
│   └── token.json            # Cached OAuth token (generated on first login)
├── raw_videos/               # Downloaded source videos (temporary)
├── work/                     # Plan JSONs and per-clip SRT files (temporary)
└── clips/                    # Rendered 9:16 MP4 Shorts (temporary)
```

## Setup

### Ubuntu / Linux

1. **Install `ffmpeg` and Python 3.12+:**
   ```bash
   sudo apt update
   sudo apt install -y ffmpeg python3-venv python3-pip
   ```
2. **Create and activate the virtual environment:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```
3. **Install Python dependencies:**
   ```bash
   pip install --upgrade pip
   pip install yt-dlp faster-whisper google-api-python-client google-auth-oauthlib
   ```
4. **Verify `ffmpeg` and `secrets/`:**
   ```bash
   ffmpeg -version
   mkdir -p secrets
   ```

### Windows (PowerShell)

1. **Install Python 3.12+ and `ffmpeg`:**
   - Install Python from `python.org` (check **Add python.exe to PATH**).
   - Install `ffmpeg` via `winget`:
     ```powershell
     winget install --id Gyan.FFmpeg -e
     ```
   - Open a **new** PowerShell window and verify `ffmpeg` is on `PATH`:
     ```powershell
     ffmpeg -version
     ```
2. **Create and activate the virtual environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
   *(If PowerShell blocks activation scripts, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once.)*
3. **Install Python dependencies:**
   ```powershell
   python -m pip install --upgrade pip
   pip install yt-dlp faster-whisper google-api-python-client google-auth-oauthlib
   ```
4. **Create the `secrets/` folder:**
   ```powershell
   mkdir secrets
   ```

### Google Cloud & YouTube Data API v3 (Both OSes)

1. Enable **YouTube Data API v3** in your Google Cloud project.
2. Configure the OAuth consent screen and add your channel/account email under **Test users** while in Testing mode.
3. Create a **Desktop app** OAuth client ID and save the downloaded JSON as `secrets\client_secret.json` (Windows) or `secrets/client_secret.json` (Ubuntu).

## Usage

### Dry run (preview titles, hashtags, and SRT paths)
```bash
python upload_batch.py <VIDEO_STEM> --account-tags TechNewsReview GTC --dry-run
```

### Render only (skip upload)
```bash
python clip_from_url.py "[https://youtu.be/](https://youtu.be/)<VIDEO_ID>" 3 --no-upload
```

### Full run: download, render, upload as `private`, and clean local media
```bash
python clip_from_url.py "[https://youtu.be/](https://youtu.be/)<VIDEO_ID>" 3 --privacy private --account-tags TechNewsReview GTC --cleanup
```

### Upload already-rendered clips
```bash
python upload_batch.py <VIDEO_STEM> --privacy private --account-tags TechNewsReview GTC
```

## Safety & Security Notes

- **Never commit `secrets/` or `token.json`.** Add `secrets/`, `raw_videos/`, `work/`, `clips/`, and `uploaded.txt` (if you want local history ignored) to `.gitignore`.
- **Keep `--privacy private` during testing** so you can verify framing, captions, and channel routing in YouTube Studio before publishing.
- **Rights & compliance:** Automation does not grant copyright clearance. Prefer licensed sources, official permissions, or original animated commentary to avoid strikes or reused-content flags.
