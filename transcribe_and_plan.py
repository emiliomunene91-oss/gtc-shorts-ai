import json
import sys
from pathlib import Path
from faster_whisper import WhisperModel

HOOK_TERMS = {"mistake", "secret", "why", "never", "stop", "rule", "lesson", "truth", "fix", "how"}

def plan_clips(video_path: str, out_json: str, window_sec: float = 45.0, max_clips: int = 3):
    model = WhisperModel("small", device="cpu", compute_type="int8")
    segments, _ = model.transcribe(video_path, vad_filter=True)

    seg_list = [
        {"start": float(s.start), "end": float(s.end), "text": s.text.strip()}
        for s in segments
    ]
    if not seg_list:
        Path(out_json).write_text("[]")
        return

    total_end = seg_list[-1]["end"]
    candidates = []
    start = 0.0
    while start + 20.0 <= total_end:
        end = min(start + window_sec, total_end)
        chunk = [s for s in seg_list if s["end"] > start and s["start"] < end]
        text = " ".join(s["text"] for s in chunk)
        words = text.lower().split()
        score = sum(1 for w in words if w.strip(".,!?\"'") in HOOK_TERMS) + min(len(words) / 40.0, 3.0)
        candidates.append({"start": round(start, 2), "end": round(end, 2), "score": round(score, 2), "text": text[:240]})
        start += 25.0

    # Pick top non-overlapping windows
    picked = []
    for c in sorted(candidates, key=lambda x: x["score"], reverse=True):
        if all(c["end"] <= p["start"] or c["start"] >= p["end"] for p in picked):
            picked.append(c)
        if len(picked) >= max_clips:
            break

    picked.sort(key=lambda x: x["start"])
    Path(out_json).write_text(json.dumps(picked, indent=2))

if __name__ == "__main__":
    plan_clips(sys.argv[1], sys.argv[2])