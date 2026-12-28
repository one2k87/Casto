"""티저 소리 모듈(T5) — 효과음·현장음·음악을 ElevenLabs로 만든다. GitHub Actions(clay-stop)에서 돈다.

사용: python3 teaser_audio.py <dir> <preview.mp4>   (<dir>/audio_job.json 이 있으면 clay_stop.py 가 넘긴다)
audio_job.json: {"sfx": [{"id","text","sec"}], "music": [{"id","prompt","sec"}]}
결과: <dir>/voice/sfx/<id>.mp3, <dir>/voice/music/<id>.mp3 + manifest.json (같은 문구면 다시 만들지 않는다).
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys

import requests

API = "https://api.elevenlabs.io"


def main(d, preview):
    key = os.environ["ELEVEN_API_KEY"].strip()
    head = {"xi-api-key": key, "Content-Type": "application/json"}
    job = json.load(open(os.path.join(d, "audio_job.json"), encoding="utf-8"))
    out = os.path.join(d, "voice")
    mp = os.path.join(out, "audio_manifest.json")
    man = json.load(open(mp, encoding="utf-8")) if os.path.exists(mp) else {}

    def used(tag):
        try:
            s = requests.get(f"{API}/v1/user/subscription", headers=head, timeout=30).json()
            man.setdefault("_usage", []).append({"tag": tag, "count": s.get("character_count"), "limit": s.get("character_limit"),
                                                 "slots": s.get("voice_slots_used")})
        except Exception as e:                              # 조회 실패는 작업을 막지 않는다
            print("[audio] 구독 조회 실패", e)

    def save():                                            # 하나 만들 때마다 저장한다(중간에 멈춰도 다시 만들어 과금되지 않게)
        os.makedirs(out, exist_ok=True)
        with open(mp + ".tmp", "w", encoding="utf-8") as f:
            json.dump(man, f, ensure_ascii=False, indent=1)
        os.replace(mp + ".tmp", mp)

    used("시작")
    files, fails = [], []
    for kind in ("sfx", "music"):
        os.makedirs(os.path.join(out, kind), exist_ok=True)
        for it in job.get(kind, []):
            text = it.get("text") or it["prompt"]
            sig = hashlib.sha1(f"{text}|{it['sec']}".encode()).hexdigest()[:12]
            p = os.path.join(out, kind, f"{it['id']}.mp3")
            mk = f"{kind}/{it['id']}"                       # 종류별 열쇠(예전 기록은 id만 있어 함께 본다)
            files.append(p)
            if sig in (man.get(mk), man.get(it["id"])) and os.path.exists(p):
                continue
            try:
                if kind == "sfx":
                    r = requests.post(f"{API}/v1/sound-generation", params={"output_format": "mp3_44100_128"}, headers=head, timeout=180,
                                      json={"text": text, "duration_seconds": it["sec"], "prompt_influence": it.get("influence", 0.5)})
                else:
                    r = requests.post(f"{API}/v1/music", params={"output_format": "mp3_44100_128"}, headers=head, timeout=600,
                                      json={"prompt": text, "music_length_ms": int(it["sec"] * 1000)})
            except requests.RequestException as e:
                fails.append(mk); files.pop()
                print(f"[audio] ⚠️ {mk} 통신 실패 {type(e).__name__}", flush=True)
                continue
            if r.status_code != 200:
                fails.append(mk); files.pop()
                print(f"[audio] ⚠️ {it['id']} 실패 {r.status_code}: {r.text[:200]}", flush=True)
                continue
            with open(p, "wb") as f:
                f.write(r.content)
            man[mk] = sig; save()
            print(f"[audio] ✅ {kind} {it['id']}", flush=True)
    used("끝")
    man["_fails"] = fails
    save()
    if not files:
        raise SystemExit("[audio] 만든 소리가 없다")
    lst = os.path.join(out, "_list.txt")
    open(lst, "w").write("".join(f"file '{os.path.abspath(f)}'\n" for f in files))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x101014:s=360x640:r=10", "-f", "concat", "-safe", "0", "-i", lst,
                    "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "44100", preview], check=True)
    os.remove(lst)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
