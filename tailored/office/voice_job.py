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
import math
import os
import subprocess
import sys

import shutil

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
    if need and not job.get("preview_only") and isinstance(lim, int) and isinstance(used, int) and used + len(need) > lim:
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
            if job.get("preview_only"):                          # 미리듣기만이면 한 배역 실패로 전체를 버리지 않는다(12/15 깨알 403)
                print(f"[voice] ⚠️ {r} 디자인 실패 {d.status_code}: {d.text[:300]}", flush=True)
                casting[r] = {"source": "디자인 실패", "error": d.status_code}; continue
            raise SystemExit(f"[voice] {r} 디자인 실패 {d.status_code}: {d.text[:300]}")
        prev = d.json()["previews"]
        for i, p in enumerate(prev):
            open(os.path.join(vdir, "audition", f"{r}_{i}.mp3"), "wb").write(base64.b64decode(p["audio_base_64"]))
        if job.get("preview_only"):                              # 미리듣기만(슬롯 0) — 12/15 Momto 견본
            casting[r] = {"source": "미리듣기만(저장 안 함)", "previews": len(prev), "design": spec["design"]}
            print(f"[voice] 🎧 미리듣기 {r} {len(prev)}개(저장 안 함)", flush=True); continue
        k = min(spec.get("pick", 0), len(prev) - 1)
        c = requests.post(f"{API}/v1/text-to-voice", headers=H(), timeout=120,
                          json={"voice_name": prefix + r, "voice_description": spec["design"][:1000],
                                "generated_voice_id": prev[k]["generated_voice_id"],
                                "labels": {"series": job.get("series", "tailored_office"), "role": r}})
        if c.status_code != 200:
            raise SystemExit(f"[voice] {r} 저장 실패 {c.status_code}: {c.text[:300]}")
        casting[r] = {"voice_id": c.json()["voice_id"], "source": f"디자인 미리듣기 {k}번", "previews": len(prev),
                      "design": spec["design"]}
        print(f"[voice] ✅ 캐스팅 {r} → 미리듣기 {k}번 저장", flush=True)
        json.dump(casting, open(cpath, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(casting, open(cpath, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return casting


NATIVE = {1: "한", 2: "두", 3: "세", 4: "네", 5: "다섯", 6: "여섯", 7: "일곱", 8: "여덟", 9: "아홉", 10: "열", 11: "열한", 12: "열두"}
SINO = ["", "일", "이", "삼", "사", "오", "육", "칠", "팔", "구"]


def sino(n):
    if n == 0:
        return "영"
    t, o = divmod(n, 10)
    return ((SINO[t] if t > 1 else "") + ("십" if t else "") + SINO[o]) or "영"


def speak_ko(text):
    """화면 글자(숫자) → 소리 나는 대로(12/1 사용자: '6시'를 엉터리로 읽음). 시=고유어(여섯 시), 분=한자어(오십오 분)."""
    import re as _re
    t = _re.sub(r"(\d{1,2})\s*시\s*(\d{1,2})\s*분", lambda m: f"{NATIVE.get(int(m[1]), m[1])} 시 {sino(int(m[2]))} 분", text)
    t = _re.sub(r"(\d{1,2})\s*시", lambda m: f"{NATIVE.get(int(m[1]), m[1])} 시", t)
    t = _re.sub(r"(\d{1,2})\s*분", lambda m: f"{sino(int(m[1]))} 분", t)
    return t


def library_candidates(spec, taken, n=3):
    """보이스 라이브러리(실제 한국어 화자 목소리)에서 배역 조건에 맞는 후보 n개. 추가 요금 배수(rate>1)·유료(fiat_rate) 목소리는 뺀다.
    조건이 너무 좁으면 나이 → 성별 순으로 풀어서 다시 찾는다. 걸러진 이유를 로그로 남긴다."""
    pref = [x.lower() for x in spec.get("prefer", [])]
    tries = [{"gender": spec["gender"], "age": spec["age"]}, {"gender": spec["gender"]}, {}]
    for f in tries:
        q = dict({"language": "ko", "page_size": 100, "sort": "cloned_by_count"}, **f)
        r = requests.get(f"{API}/v1/shared-voices", headers=H(), params=q, timeout=60)
        r.raise_for_status()
        vs = r.json().get("voices", [])
        why = {"taken": 0, "rate": 0, "lang": 0, "gender/age": 0}
        out = []
        for v in vs:
            if v["voice_id"] in taken:
                why["taken"] += 1; continue
            if (v.get("rate") or 1.0) > 1.0 or v.get("fiat_rate"):
                why["rate"] += 1; continue
            if spec.get("gender") and (v.get("gender") or "").lower() != spec["gender"]:
                why["gender/age"] += 1; continue
            ko = [x for x in (v.get("verified_languages") or []) if (x.get("language") or "").startswith("ko")]
            if not (v.get("language") or "").startswith("ko"):     # 모국어가 한국어인 화자만(12/1: 미국 화자가 '한국어 가능'으로 걸려 억양 위험)
                why["lang"] += 1; continue
            text = " ".join(str(v.get(k) or "") for k in ("descriptive", "use_case", "description", "name")).lower()
            score = sum(2 for w in pref if w in text) + math.log10(1 + (v.get("cloned_by_count") or 0))
            if f.get("age") is None and (v.get("age") or "") == spec.get("age"):
                score += 3
            prev = (ko[0].get("preview_url") if ko and ko[0].get("preview_url") else v.get("preview_url"))
            out.append((score, v, prev))
        print(f"[voice] 라이브러리 검색 {f or '조건 없음'}: {len(vs)}개 중 후보 {len(out)}, 제외 {why}", flush=True)
        if len(out) >= 1:
            out.sort(key=lambda x: -x[0])
            return out[:n]
    return []


def cast_library(job, vdir, casting):
    prefix = job.get("voice_prefix", "Tailored Office - ")
    have = my_voices()
    taken = set()                                        # 이번 실행에서 다른 배역이 고른 목소리만 제외(재실행해도 같은 배정 유지)
    os.makedirs(os.path.join(vdir, "audition_lib"), exist_ok=True)
    meta = {}
    for r, spec in job["roles"].items():
        lib = spec.get("library")
        if not lib:
            continue
        name = prefix + r + " (lib)"
        cands = library_candidates(lib, taken)
        meta[r] = []
        for i, (sc, v, prev) in enumerate(cands):
            if prev:
                try:
                    open(os.path.join(vdir, "audition_lib", f"{r}_{i}.mp3"), "wb").write(requests.get(prev, timeout=60).content)
                except Exception as e:
                    print(f"[voice] 미리듣기 받기 실패 {r}_{i}: {e}")
            meta[r].append({k: v.get(k) for k in ("name", "voice_id", "public_owner_id", "gender", "age", "accent", "descriptive",
                                                   "use_case", "category", "cloned_by_count", "description")})
        k = min(lib.get("pick", 0), len(cands) - 1)
        if k < 0:
            raise SystemExit(f"[voice] {r}: 라이브러리 후보 없음")
        v = cands[k][1]
        if name in have and casting.get(r, {}).get("library_id") == v["voice_id"]:
            vid = have[name]
        else:
            a = requests.post(f"{API}/v1/voices/add/{v['public_owner_id']}/{v['voice_id']}", headers=H(), timeout=60,
                              json={"new_name": name})
            if a.status_code != 200:
                raise SystemExit(f"[voice] {r} 라이브러리 추가 실패 {a.status_code}: {a.text[:300]}")
            vid = a.json()["voice_id"]
        old = casting.get(r, {})
        casting[r] = {"voice_id": vid, "library_id": v["voice_id"], "source": f"라이브러리 후보 {k}번 · {v.get('name')}",
                      "design_voice_id": old.get("design_voice_id") or (old.get("voice_id") if "디자인" in str(old.get("source")) else None)}
        taken.add(v["voice_id"])
        print(f"[voice] ✅ 라이브러리 캐스팅 {r} → {k}번 {v.get('name')}", flush=True)
    json.dump(meta, open(os.path.join(vdir, "audition_lib", "candidates.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(casting, open(os.path.join(vdir, "casting.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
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
    say = [l.get("say") or speak_ko(l["text"]) for l in lines]      # 소리용 글(숫자는 한글로)
    settings = job.get("settings")
    sig = hashlib.sha1(json.dumps([[l["who"], t, vid(l["who"])] for l, t in zip(lines, say)] + [settings], ensure_ascii=False).encode()).hexdigest()[:12]
    meta_p = os.path.join(vdir, "lines.json")
    if os.path.exists(meta_p) and json.load(open(meta_p, encoding="utf-8")).get("sig") == sig:
        print("[voice] 같은 대본·배역 — 녹음 건너뜀"); return meta_p
    r = requests.post(f"{API}/v1/text-to-dialogue/with-timestamps", params={"output_format": "mp3_44100_128"},
                      headers=H(), timeout=600,
                      json=dict({"inputs": [{"text": t, "voice_id": vid(l["who"])} for l, t in zip(lines, say)],
                                 "model_id": job.get("model", "eleven_v4"), "language_code": "ko",
                                 "apply_text_normalization": job.get("text_normalization", "off")},
                                **({"settings": settings} if settings else {})))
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
        out.append({"id": l["id"], "who": l["who"], "say": say[i], "file": f"lines/{l['id']}.wav", "dur": round(dur(p), 3),
                    "start": round(a, 3), "end": round(b, 3)})
    json.dump({"sig": sig, "model": job.get("model", "eleven_v4"), "lines": out}, open(meta_p, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"[voice] ✅ 녹음 {len(out)}줄, 전체 {dur(full):.1f}초", flush=True)
    return meta_p


def sts_pass(job, vdir, casting):
    """사용자가 직접 연기한 녹음(voice/rec/<id>.wav)이 있는 줄은 Voice Changer로 캐릭터 목소리로 바꿔 덮어쓴다(12/1 사용자 결정).
    POST /v1/voice-changer/{voice_id} (multipart: audio, model_id=eleven_multilingual_sts_v2, remove_background_noise)
    비용: 오디오 1분당 1,000자. 결과 voice/sts/<id>.wav(캐시: 녹음 파일 해시+목소리+설정이 같으면 다시 안 부름) → lines/<id>.wav."""
    rec_dir = os.path.join(vdir, "rec")
    if not os.path.isdir(rec_dir):
        return 0
    alias = job.get("aliases", {})
    cfg = job.get("sts", {})
    model = cfg.get("model", "eleven_multilingual_sts_v2")
    os.makedirs(os.path.join(vdir, "sts"), exist_ok=True)
    cache_p = os.path.join(vdir, "sts", "cache.json")
    cache = json.load(open(cache_p, encoding="utf-8")) if os.path.exists(cache_p) else {}
    meta_p = os.path.join(vdir, "lines.json")
    meta = json.load(open(meta_p, encoding="utf-8"))
    by_id = {x["id"]: x for x in meta["lines"]}
    n = 0
    for l in job["lines"]:
        src = os.path.join(rec_dir, f"{l['id']}.wav")
        if not os.path.exists(src):
            continue
        who = l["who"]; role = alias[who]["voice"] if who in alias else who
        v = casting[role]["voice_id"]
        pre = (job["roles"].get(role, {}).get("pre_pitch") or 0) if who not in alias else 0
        key = hashlib.sha1(open(src, "rb").read() + json.dumps([v, model, pre, cfg.get("voice_settings")]).encode()).hexdigest()[:16]
        out = os.path.join(vdir, "sts", f"{l['id']}.wav")
        if cache.get(l["id"]) != key or not os.path.exists(out):
            up = src
            if pre:                                           # 음높이를 미리 조금 옮겨 두면 남↔여 변환이 덜 어색하다(배역 설정)
                up = os.path.join(vdir, "sts", f"_{l['id']}_pre.wav")
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-af",
                                f"asetrate=44100*{2 ** (pre / 12):.5f},aresample=44100,atempo={1 / 2 ** (pre / 12):.5f}", up], check=True)
            data = {"model_id": model, "remove_background_noise": str(cfg.get("remove_background_noise", True)).lower()}
            if cfg.get("voice_settings"):
                data["voice_settings"] = json.dumps(cfg["voice_settings"])
            hdr = {"xi-api-key": os.environ["ELEVEN_API_KEY"].strip()}
            r = requests.post(f"{API}/v1/voice-changer/{v}", params={"output_format": "mp3_44100_128"}, headers=hdr,
                              data=data, files={"audio": (os.path.basename(up), open(up, "rb"), "audio/wav")}, timeout=300)
            if r.status_code != 200:
                raise SystemExit(f"[voice] {l['id']} 목소리 바꾸기 실패 {r.status_code}: {r.text[:300]}")
            mp3 = out[:-4] + ".mp3"
            open(mp3, "wb").write(r.content)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", mp3, "-ar", "44100", "-ac", "1", out], check=True)
            os.remove(mp3)
            cache[l["id"]] = key; n += 1
            print(f"[voice] ✅ 연기 → {role} 목소리: {l['id']}", flush=True)
        dst = os.path.join(vdir, "lines", f"{l['id']}.wav")
        shutil.copyfile(out, dst)
        by_id[l["id"]].update({"dur": round(dur(dst), 3), "source": "연기+목소리 바꾸기"})
    json.dump(cache, open(cache_p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(meta, open(meta_p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"[voice] 목소리 바꾸기 새로 {n}줄", flush=True)
    return n


def main(ep_dir, preview):
    job = json.load(open(os.path.join(ep_dir, "voice_job.json"), encoding="utf-8"))
    vdir = os.path.join(ep_dir, "voice"); os.makedirs(vdir, exist_ok=True)
    casting = cast(job, vdir) if job.get("casting", "design") == "design" else \
        (json.load(open(os.path.join(vdir, "casting.json"), encoding="utf-8")) if os.path.exists(os.path.join(vdir, "casting.json")) else {})
    if job.get("preview_only"):                                   # 녹음·저장 없이 미리듣기만 이어 붙인 확인용 영상
        sub_info("끝")
        aud = sorted(f for f in os.listdir(os.path.join(vdir, "audition")) if f.endswith(".mp3"))
        lst = os.path.join(vdir, "audition", "_list.txt")
        open(lst, "w").write("".join(f"file '{f}'\n" for f in aud))
        allp = os.path.join(vdir, "audition_all.mp3")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c:a", "libmp3lame", "-b:a", "128k", allp], check=True)
        os.remove(lst)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x1e1a16:s=360x640:r=10", "-i", allp,
                        "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", preview], check=True)
        print(f"[voice] 확인용 {preview} (미리듣기 {len(aud)}개)"); return
    if any(r.get("library") for r in job["roles"].values()):
        casting = cast_library(job, vdir, casting)
    record(job, vdir, casting)
    sts_pass(job, vdir, casting)
    sub_info("끝")
    full = os.path.join(vdir, "dialogue_full.mp3")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0x1e1a16:s=360x640:r=10", "-i", full,
                    "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", preview], check=True)
    print(f"[voice] 확인용 {preview}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
