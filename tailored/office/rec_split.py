"""직접 연기한 녹음 한 파일 → 대사 줄별 파일로 자동 자르기 (2026-12-01).

사용: python3 rec_split.py <녹음 파일(m4a/mp3/wav…)> <ep_dir> [--only L04,L05] [--model small]
  <ep_dir>/voice_job.json 의 lines 순서대로 읽었다고 보고, 받아쓰기(faster-whisper)로 줄을 찾아
  <ep_dir>/voice/rec/<id>.wav (44.1kHz 모노, 앞뒤 여유·페이드·음량 맞춤)로 저장하고 rec/split_report.json 을 남긴다.
녹음 규칙(녹음 대본 페이지와 같음):
  - 대본 순서대로, 한 줄 읽고 2초 쉬기. 번호·배역 이름은 읽지 않는다.
  - 틀리면 "다시" 라고 말하고 그 줄을 처음부터 다시 → 앞의 틀린 시도는 버리고 마지막 시도를 쓴다.
  - 건너뛴 줄은 기존 AI 목소리가 그대로 남는다.
--only: 일부 줄만 다시 녹음한 파일일 때 그 줄들만 순서대로 찾는다.
"""
from __future__ import annotations

import difflib
import json
import os
import re
import subprocess
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from voice_job import speak_ko  # noqa: E402


def norm(t: str) -> str:
    t = re.sub(r"\[[^\]]*\]", "", t)
    t = speak_ko(t)
    return re.sub(r"[^가-힣a-zA-Z]", "", t)


def num2ko(t: str) -> str:
    """받아쓰기가 숫자로 적은 것(6시, 5시 55분)을 대본과 같은 소리로 맞춘다."""
    return speak_ko(t)


def main(src, ep_dir, only=None, model="small", silence_db=-35):
    job = json.load(open(os.path.join(ep_dir, "voice_job.json"), encoding="utf-8"))
    lines = [l for l in job["lines"] if not only or l["id"] in only]
    out_dir = os.path.join(ep_dir, "voice", "rec")
    os.makedirs(out_dir, exist_ok=True)
    wav = os.path.join(out_dir, "_source.wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-ac", "1", "-ar", "44100", wav], check=True)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", wav, "-f", "s16le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True, check=True).stdout
    audio = np.frombuffer(raw, np.int16).astype(np.float32) / 32768

    # 1) 침묵(0.7초 이상)으로 말 덩어리를 나눈다 → 2) 덩어리마다 따로 받아쓰기(받아쓰기가 여러 줄을 한 덩어리로 합치는 것 방지)
    sd = subprocess.run(["ffmpeg", "-hide_banner", "-i", wav, "-af", f"silencedetect=noise={silence_db}dB:d=0.7", "-f", "null", "-"],
                        capture_output=True, text=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", sd)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", sd)]
    total0 = len(audio) / 16000
    regions, cur = [], 0.0
    for a, b in zip(starts, ends + [total0] * (len(starts) - len(ends))):
        if a - cur > 0.15:
            regions.append((cur, a))
        cur = b
    if total0 - cur > 0.15:
        regions.append((cur, total0))
    from faster_whisper import WhisperModel
    w = WhisperModel(model, device="cpu", compute_type="int8")
    segs = []
    for a, b in regions:
        chunk = audio[int(max(a - 0.1, 0) * 16000): int((b + 0.1) * 16000)]
        tx = "".join(s.text for s in w.transcribe(chunk, language="ko", beam_size=5)[0]).strip()
        if tx:
            segs.append({"a": a, "b": b, "t": tx})
    print(f"[split] 말 덩어리 {len(regions)}개, 받아쓴 것 {len(segs)}개")

    # 줄 순서대로 조각을 붙여 가며 대본과 가장 비슷한 묶음을 찾는다. "다시"가 나오면 그 줄을 다시 찾는다.
    picks, i, k = {}, 0, 0
    while i < len(lines) and k < len(segs):
        t = norm(segs[k]["t"])
        if t in ("다시", "다시요", "다시할게요") or (t.startswith("다시") and len(t) <= 4):
            if i > 0 and lines[i - 1]["id"] in picks:          # 방금 줄을 버리고 다시
                i -= 1
                picks.pop(lines[i]["id"], None)
            k += 1
            continue
        target = norm(lines[i]["text"])
        best, best_j, acc = 0.0, k, ""
        for j in range(k, min(k + 4, len(segs))):
            if norm(segs[j]["t"]).startswith("다시"):
                break
            acc += norm(segs[j]["t"])
            r = difflib.SequenceMatcher(None, acc, target).ratio()
            if r > best:
                best, best_j = r, j
        nxt = norm(lines[i + 1]["text"]) if i + 1 < len(lines) else ""
        r_next = difflib.SequenceMatcher(None, norm(segs[k]["t"]), nxt).ratio() if nxt else 0
        if best < 0.45 and r_next > best:                       # 이 줄을 건너뛰고 읽은 것
            print(f"[split] {lines[i]['id']} 건너뜀(녹음 없음) — 기존 목소리 유지")
            i += 1
            continue
        if best < 0.3:                                          # 잡담·잡음 조각
            k += 1
            continue
        picks[lines[i]["id"]] = {"a": segs[k]["a"], "b": segs[best_j]["b"], "heard": " ".join(s["t"] for s in segs[k:best_j + 1]),
                                 "ratio": round(best, 2)}
        i += 1
        k = best_j + 1

    total = len(audio) / 16000
    report = []
    for l in lines:
        p = picks.get(l["id"])
        if not p:
            report.append({"id": l["id"], "ok": False, "text": l["text"]}); continue
        a, b = max(p["a"] - 0.15, 0), min(p["b"] + 0.25, total)
        dst = os.path.join(out_dir, f"{l['id']}.wav")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.3f}", "-to", f"{b:.3f}", "-i", wav, "-af",
                        "highpass=f=70,afade=t=in:d=0.03,areverse,afade=t=in:d=0.08,areverse", dst], check=True)
        vd = subprocess.run(["ffmpeg", "-hide_banner", "-i", dst, "-af", "volumedetect", "-f", "null", "-"],
                            capture_output=True, text=True).stderr
        mv = float(re.search(r"mean_volume: (-?[\d.]+) dB", vd).group(1))
        tmp = dst[:-4] + "_n.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", dst, "-af", f"volume={-20 - mv:.2f}dB,alimiter=limit=0.95", tmp], check=True)
        os.replace(tmp, dst)
        report.append({"id": l["id"], "ok": True, "text": l["text"], "heard": p["heard"], "ratio": p["ratio"],
                       "sec": round(b - a, 2)})
    json.dump({"source": os.path.basename(src), "lines": report}, open(os.path.join(out_dir, "split_report.json"), "w",
              encoding="utf-8"), ensure_ascii=False, indent=1)
    os.remove(wav)
    for r in report:
        mark = "✅" if r["ok"] and r["ratio"] >= 0.6 else ("⚠" if r["ok"] else "—")
        print(f"[split] {mark} {r['id']} {r['text']}  ←  {r.get('heard', '(없음)')}  ({r.get('ratio', '')})")
    return report


if __name__ == "__main__":
    a = sys.argv[1:]
    only = a[a.index("--only") + 1].split(",") if "--only" in a else None
    model = a[a.index("--model") + 1] if "--model" in a else "small"
    pos = [x for i, x in enumerate(a) if not x.startswith("--") and (i == 0 or not a[i - 1].startswith("--"))]
    main(pos[0], pos[1], only, model)
