"""꼬리 마을 사무소 목소리 작업 (2026-12-01) — GitHub Actions(clay-stop 워크플로)에서 돈다. 세션은 키를 읽지 않는다.

사용: python3 tailored/office/voice_job.py <ep_dir> <preview.mp4>
  <ep_dir>/voice_job.json 을 읽어
  1) 캐스팅: roles 마다 같은 이름("<prefix><role>")의 내 목소리가 있으면 재사용, 없으면 Voice Design(eleven_ttv_v3)으로
     미리듣기 3개 생성 → <ep_dir>/voice/audition/<role>_<i>.mp3 저장 → pick 번호로 목소리 저장(슬롯 1개씩).
     결과 <ep_dir>/voice/casting.json (voice_id 는 비밀 아님).
  2) 녹음: lines 전체를 text-to-dialogue/with-timestamps(eleven_v4, ko) 한 번에 → 줄별 wav 로 자름
     → <ep_dir>/voice/lines/<id>.wav + <ep_dir>/voice/lines.json. 같은 대본이면 다시 만들지 않는다(sig).
  3) 확인용: 전체 대사 mp3 를 검은 화면에 얹은 <preview.mp4> (텔레그램 전송용).
  시작·끝에 구독 사용량(글자·슬롯)을 로그로 남긴다. 슬롯이 모자라면 만들기 전에 멈춘다.

API(공식 문서 12/1 확인):
  POST /v1/text-to-voice/design  {voice_description, model_id: eleven_ttv_v3, text(100~1000자), seed}
       → previews[{audio_base_64, generated_voice_id, duration_secs}]
  POST /v1/text-to-voice          {voice_name, voice_description, generated_voice_id} → {voice_id}
  POST /v1/text-to-dialogue/with-timestamps {inputs:[{text, voice_id}], model_id, language_code}
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import subprocess
import sys

import requests

API = "https://api.elevenlabs.io"


def H():
    return {"xi-api-key": os.environ["ELEVEN_API_KEY"].strip(), "Content-Type": "application/json"}


def sub_info(tag):
    try:
        s = requests.get(f"{API}/v1/user/subscription", headers=H(), timeout=30).json()
        keep = {k: s.get(k) for k in ("tier", "character_count", "character_limit", "voice_limit", "voice_slots_used",
                                      "voice_add_edit_counter", "max_voice_add_edits", "next_character_count_reset_unix")}
        print(f"[voice] 구독 {tag}: {json.dumps(keep, ensure_ascii=False)}", flush=True)
        return s
    except Exception as e:                                        # 정보 조회 실패는 작업을 막지 않는다
        print(f"[voice] 구독 조회 실패 {tag}: {e}")
        return {}


def my_voices():
    r = requests.get(f"{API}/v1/voices", headers=H(), timeout=60)
    r.raise_for_status()
    return {v["name"]: v["voice_id"] for v in r.json().get("voices", [])}


def pad(text, n=100):
    t = text
    while len(t) < n:
        t += " " + text
    return t[:1000]


def cast(job, vdir):
    roles, prefix = job["roles"], job.get("voice_prefix", "Tailored Office - ")
    cpath = os.path.join(vdir, "casting.json")
    casting = json.load(open(cpath, encoding="utf-8")) if os.path.exists(cpath) else {}
    have = my_voices()
    need = [r for r in roles if not roles[r].get("voice_id") and (prefix + r) not in have and not casting.get(r, {}).get("voice_id")]
    s = sub_info("시작")
    lim, used = s.get("voice_limit"), s.get("voice_slots_used")
    if need and isinstance(lim, int) and isinstance(used, int) and used + len(need) > lim:
        raise SystemExit(f"[voice] 목소리 슬롯 부족: 사용 {used}/{lim}, 새로 {len(need)}개 필요 → 멈춤")
    os.makedirs(os.path.join(vdir, "audition"), exist_ok=True)
    for r, spec in roles.items():
        if spec.get("voice_id"):
            casting[r] = {"voice_id": spec["voice_id"], "source": "지정"}; continue
        if (prefix + r) in have:
            casting.setdefault(r, {}).update({"voice_id": have[prefix + r], "source": "기존 내 목소리"}); continue
        if casting.get(r, {}).get("voice_id"):
            continue
        body = {"voice_description": spec["design"], "model_id": job.get("design_model", "eleven_ttv_v3"),
                "text": pad(spec["sample"]), "seed": spec.get("seed", 7)}
        d = requests.post(f"{API}/v1/text-to-voice/design", params={"output_format": "mp3_44100_128"},
                          headers=H(), json=body, timeout=300)
        if d.status_code != 200:
            raise SystemExit(f"[voice] {r} 디자인 실패 {d.status_code}: {d.text[:300]}")
        prev = d.json()["previews"]
        for i, p in enumerate(prev):
            open(os.path.join(vdir, "audition", f"{r}_{i}.mp3"), "wb").write(base64.b64decode(p["audio_base_64"]))
        k = min(spec.get("pick", 0), len(prev) - 1)
        c = requests.post(f"{API}/v1/text-to-voice", headers=H(), timeout=120,
                          json={"voice_name": prefix + r, "voice_description": spec["design"][:1000],
                                "generated_voice_id": prev[k]["generated_voice_id"],
                                "labels": {"series": "tailored_office", "role": r}})
        if c.status_code != 200:
            raise SystemExit(f"[voice] {r} 저장 실패 {c.status_code}: {c.text[:300]}")
        casting[r] = {"voice_id": c.json()["voice_id"], "source": f"디자인 미리듣기 {k}번", "previews": len(prev),
                      "design": spec["design"]}
        print(f"[voice] ✅ 캐스팅 {r} → 미리듣기 {k}번 저장", flush=True)
        json.dump(casting, open(cpath, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(casting, open(cpath, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return casting


def dur(p):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
                         capture_output=True, text=True).stdout.strip()
    return float(out or 0)


def record(job, vdir, casting):
    alias = job.get("aliases", {})
    def vid(who):
        return casting[alias[who]["voice"] if who in alias else who]["voice_id"]
    lines = job["lines"]
    sig = hashlib.sha1(json.dumps([[l["who"], l["text"], vid(l["who"])] for l in lines], ensure_ascii=False).encode()).hexdigest()[:12]
    meta_p = os.path.join(vdir, "lines.json")
    if os.path.exists(meta_p) and json.load(open(meta_p, encoding="utf-8")).get("sig") == sig:
        print("[voice] 같은 대본·배역 — 녹음 건너뜀"); return meta_p
    r = requests.post(f"{API}/v1/text-to-dialogue/with-timestamps", params={"output_format": "mp3_44100_128"},
                      headers=H(), timeout=600,
                      json={"inputs": [{"text": l["text"], "voice_id": vid(l["who"])} for l in lines],
                            "model_id": job.get("model", "eleven_v4"), "language_code": "ko"})
    if r.status_code != 200:
        raise SystemExit(f"[voice] 녹음 실패 {r.status_code}: {r.text[:300]}")
    j = r.json()
    full = os.path.join(vdir, "dialogue_full.mp3")
    open(full, "wb").write(base64.b64decode(j["audio_base64"]))
    segs = {}
    for s in j.get("voice_segments", []):
        i = s["dialogue_input_index"]; a, b = s["start_time_seconds"], s["end_time_seconds"]
        segs[i] = [min(segs[i][0], a), max(segs[i][1], b)] if i in segs else [a, b]
    os.makedirs(os.path.join(vdir, "lines"), exist_ok=True)
    out = []
    for i, l in enumerate(lines):
        a, b = segs.get(i, [0, 0])
        e = b + 0.10
        if i + 1 < len(lines) and (i + 1) in segs:          # 다음 줄 첫소리가 섞이지 않게(12/1 '잠'·'택' 섞임 실측)
            e = min(e, segs[i + 1][0] - 0.03)
        p = os.path.join(vdir, "lines", f"{l['id']}.wav")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(a - 0.03, 0):.3f}", "-to", f"{e:.3f}", "-i", full,
                        "-af", "afade=t=in:d=0.02,areverse,afade=t=in:d=0.05,areverse", "-ar", "44100", "-ac", "1", p], check=True)
        out.append({"id": l["id"], "who": l["who"], "file": f"lines/{l['id']}.wav", "dur": round(dur(p), 3),
                    "start": round(a, 3), "end": round(b, 3)})
    json.dump({"sig": sig, "model": job.get("model", "eleven_v4"), "lines": out}, open(meta_p, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"[voice] ✅ 녹음 {len(out)}줄, 전체 {dur(full):.1f}초", flush=True)
    return meta_p


def main(ep_dir, preview):
    job = json.load(open(os.path.join(ep_dir, "voice_job.json"), encoding="utf-8"))
    vdir = os.path.join(ep_dir, "voice"); os.makedirs(vdir, exist_ok=True)
    casting = cast(job, vdir)
    record(job, vdir, casting)
    sub_info("끝")
    full = os.path.join(vdir, "dialogue_full.mp3")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x1e1a16:s=360x640:r=10", "-i", full,
                    "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", preview], check=True)
    print(f"[voice] 확인용 {preview}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
