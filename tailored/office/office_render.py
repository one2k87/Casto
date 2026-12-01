"""꼬리 마을 사무소 9:16 쇼츠 렌더러 (2026-12-01).

사용: python3 office_render.py <ep_dir> <out.mp4> [--music m.mp3] [--burn ko] [--assets <dir>]
  ep_dir/conti.json  : 이야기(컷별 narr, tag_line)
  ep_dir/render.json : 실제 조립 순서
     {"segments": [
        {"type":"still","img":"cand/c01_0.png","sec":2.3,"cam":"push","narr":"c01"},
        {"type":"video","clip":"c03.mp4","parts":[[0,1.4]],"narr":"c03"}, ...],
      "tag_sec": 2.0, "music_gain": 0.5}
  - still: 카메라(push/zoom_in/shake/slow_push/pan, focus=[x,y]) — 확대는 1.06~1.12배만.
  - 워터마크 보존: 정지 컷은 원본 그림의 반짝이 표시 영역(우하단)을 움직이지 않은 원본 픽셀로 되돌려 붙인다.
    영상 컷은 크기만 바꾸고(720x1280→1080x1920, 같은 비율) 자르지 않는다.
  - narr: 그 세그먼트에서 시작하는 conti 컷 id. 다음 narr 세그먼트 직전까지 유지 → 4개 언어 SRT.
  - --burn ko : 한국어 내레이션을 화면 72% 높이에 굽는다(시험용 B안). 없으면 글자 없이(A안) + tag_line만.
"""
from __future__ import annotations

import json
import math
import re
import os
import random
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS = 1080, 1920, 30
FONT = "/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc"
FONT_IDX = {"ko": 1, "ja": 0, "en": 1, "es": 1}   # Black.ttc: 0=JP 1=KR
# Flow/Nano Banana 정지 그림의 반짝이 표시 위치(비율) — 이 영역은 항상 원본 그대로
MARK = (0.78, 0.86, 0.90, 0.955)


def ease(u):
    u = min(max(u, 0.0), 1.0)
    return 4 * u ** 3 if u < 0.5 else 1 - (-2 * u + 2) ** 3 / 2


def cover(im):
    s = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    l, t = (im.width - W) // 2, (im.height - H) // 2
    return im.crop((l, t, l + W, t + H))


def mark_mask():
    m = Image.new("L", (W, H), 0)
    x0, y0, x1, y1 = MARK
    ImageDraw.Draw(m).rectangle((x0 * W, y0 * H, x1 * W, y1 * H), fill=255)
    return m.filter(ImageFilter.GaussianBlur(14))


def still_frames(seg, base_dir, rng):
    base = cover(Image.open(os.path.join(base_dir, seg["img"])).convert("RGB"))
    big = base.resize((W * 2, H * 2), Image.LANCZOS)          # 확대 품질용
    mask = mark_mask()
    n = max(1, round(seg["sec"] * FPS))
    cam = seg.get("cam", "push")
    fx, fy = seg.get("focus", [0.5, 0.5])
    for i in range(n):
        u = ease(i / max(n - 1, 1))
        dx = dy = 0.0
        if cam == "push":
            s = 1.0 + 0.06 * u
        elif cam == "zoom_in":
            s = 1.0 + 0.12 * u
        elif cam == "slow_push":
            s = 1.0 + 0.035 * u
        elif cam == "pan":
            s = 1.07; dx = (u - 0.5) * 0.05
        elif cam == "shake":
            s = 1.05
            k = math.exp(-i / (FPS * 0.18))
            dx, dy = rng.uniform(-1, 1) * 0.012 * k, rng.uniform(-1, 1) * 0.012 * k
        else:
            s = 1.0
        cw, ch = W / s, H / s
        cx = min(max(fx * W + dx * W, cw / 2), W - cw / 2)
        cy = min(max(fy * H + dy * H, ch / 2), H - ch / 2)
        if cam in ("push", "zoom_in", "slow_push"):           # 초점 쪽으로 서서히
            cx = W / 2 + (cx - W / 2) * u; cy = H / 2 + (cy - H / 2) * u
            cx = min(max(cx, cw / 2), W - cw / 2); cy = min(max(cy, ch / 2), H - ch / 2)
        box = tuple(v * 2 for v in (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2))
        fr = big.resize((W, H), Image.LANCZOS, box=box)
        fr.paste(base, (0, 0), mask)
        yield fr


def sh(*a):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)


def text_png(text, path, size=64, lang="ko", box=False, name=None, color=(255, 250, 238)):
    f = ImageFont.truetype(FONT, size, index=FONT_IDX.get(lang, 1))
    d0 = ImageDraw.Draw(Image.new("L", (1, 1)))
    lines, maxw = [], W * 0.84
    for para in text.split("\n"):                      # 폭 넘으면 줄바꿈(띄어쓰기 기준, 없으면 글자 기준)
        toks = para.split(" ") if " " in para else list(para)
        sep = " " if " " in para else ""
        cur = ""
        for tk in toks:
            cand = (cur + sep + tk) if cur else tk
            if cur and d0.textlength(cand, font=f) > maxw:
                lines.append(cur); cur = tk
            else:
                cur = cand
        lines.append(cur)
    ws = [d0.textbbox((0, 0), l, font=f, stroke_width=6) for l in lines]
    tw = max(b[2] - b[0] for b in ws) + 40
    th = sum(b[3] - b[1] for b in ws) + 24 * len(lines) + 16
    nh = 0
    if name:                                            # 말하는 캐릭터 이름표(색 = 캐릭터 색)
        fn = ImageFont.truetype(FONT, int(size * 0.72), index=FONT_IDX.get(lang, 1))
        nb = d0.textbbox((0, 0), name, font=fn)
        nw, nh = nb[2] - nb[0] + 36, nb[3] - nb[1] + 22
        tw = max(tw, nw)
    im = Image.new("RGBA", (tw, th + nh + (10 if nh else 0)), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if box:
        d.rounded_rectangle((0, 0, tw - 1, th - 1), radius=22, fill=(30, 26, 22, 150))
    y = 12
    if name:
        x0 = (tw - nw) / 2
        d.rounded_rectangle((x0, 0, x0 + nw, nh), radius=nh // 2, fill=color + (235,))
        d.text((x0 + 18 - nb[0], (nh - (nb[3] - nb[1])) / 2 - nb[1]), name, font=fn, fill=(38, 30, 24))
        y = nh + 10 + 12
    for l, b in zip(lines, ws):
        w = b[2] - b[0]
        d.text(((tw - w) / 2 - b[0], y - b[1]), l, font=f, fill=(255, 250, 238),
               stroke_width=0 if box else 6, stroke_fill=(40, 32, 26))
        y += b[3] - b[1] + 24
    im.save(path)
    return im.size


def stamp(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def _hex(c):
    c = c.lstrip("#"); return tuple(int(c[k:k + 2], 16) for k in (0, 2, 4))


def load_voice(ep_dir):
    """voice_job.json + voice/lines.json → {id: {who, name, color, fx, file, dur, text_ko, sub}} (없으면 None)."""
    jp, lp = os.path.join(ep_dir, "voice_job.json"), os.path.join(ep_dir, "voice", "lines.json")
    if not (os.path.exists(jp) and os.path.exists(lp)):
        return None
    job = json.load(open(jp, encoding="utf-8")); rec = {x["id"]: x for x in json.load(open(lp, encoding="utf-8"))["lines"]}
    out = {}
    for l in job["lines"]:
        who = l["who"]; al = job.get("aliases", {}).get(who)
        spec = al or job["roles"][who]
        r = rec[l["id"]]
        out[l["id"]] = {"who": who, "name": None if who == "narrator" else spec.get("name_ko"),
                        "color": _hex(spec.get("color", "#FFF8EC")), "fx": (al or {}).get("fx"),
                        "file": os.path.join(ep_dir, "voice", r["file"]), "dur": r["dur"],
                        "ko": re.sub(r"\s+", " ", re.sub(r"\[[^\]]*\]", "", l["text"])).strip(), "sub": l.get("sub", {})}
    return out


def voice_fx(src, dst, fx):
    """whale: 낮고 크게(피치 -4반음 정도 + 넓은 울림)."""
    if fx == "whale":
        af = "asetrate=44100*0.86,aresample=44100,atempo=1.08,aecho=0.8:0.6:70|140:0.22|0.14,volume=1.3"
    else:
        af = "anull"
    sh("-i", src, "-af", af, "-ar", "44100", "-ac", "1", dst)
    return dst



def make_sfx(kind, path, sr=44100):
    """효과음을 숫자로 만든다(외부 음원·키 없음). bell=퇴근 종, click=스위치, thud=서류 '착', tick=시계."""
    rng = np.random.default_rng(3)
    if kind == "bell":
        t = np.arange(int(sr * 2.6)) / sr
        x = sum(a * np.sin(2 * np.pi * f * t) * np.exp(-t * d) for f, a, d in
                ((880, 1.0, 1.6), (880 * 2.76, 0.35, 3.0), (880 * 5.4, 0.12, 5.0), (1318.5, 0.5, 1.9)))
        x[: int(sr * 0.004)] *= np.linspace(0, 1, int(sr * 0.004))
        x *= 0.32
    elif kind == "click":
        n = int(sr * 0.06); t = np.arange(n) / sr
        x = rng.normal(0, 1, n) * np.exp(-t * 120) * 0.5 + np.sin(2 * np.pi * 2200 * t) * np.exp(-t * 200) * 0.3
    elif kind == "thud":
        n = int(sr * 0.35); t = np.arange(n) / sr
        noise = np.convolve(rng.normal(0, 1, n), np.ones(40) / 40, "same")
        x = (np.sin(2 * np.pi * 95 * t) * np.exp(-t * 18) * 0.7 + noise * np.exp(-t * 35) * 2.2) * 0.6
    elif kind == "tick":
        n = int(sr * 0.03); t = np.arange(n) / sr
        x = np.sin(2 * np.pi * 3200 * t) * np.exp(-t * 300) * 0.12
    else:
        raise ValueError(kind)
    x = np.clip(x, -1, 1)
    import wave
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((x * 32767).astype(np.int16).tobytes())
    return path


def render(ep_dir, out, music=None, burn=None):
    conti = json.load(open(os.path.join(ep_dir, "conti.json"), encoding="utf-8"))
    plan = json.load(open(os.path.join(ep_dir, "render.json"), encoding="utf-8"))
    narr = {c["id"]: c.get("narr") or {} for c in conti["cuts"]}
    voice = load_voice(ep_dir) if plan.get("voice", True) else None
    work = out + "_work"; os.makedirs(work, exist_ok=True)
    tempo = plan.get("voice_tempo", 1.0)                 # 대사 전체 빠르기(1.08 = 8% 빠르게, 음높이 유지)
    if voice and tempo != 1.0:
        for lid, ln in voice.items():
            dst = os.path.join(work, f"t_{lid}.wav")
            sh("-i", ln["file"], "-af", f"atempo={tempo}", dst)
            ln["file"], ln["dur"] = dst, round(ln["dur"] / tempo, 3)
    rng = random.Random(7)
    gap, lead, tail = plan.get("gap", 0.1), plan.get("lead", 0.12), plan.get("tail", 0.25)
    parts, starts, t, events, sfx_events = [], [], 0.0, [], []          # events: (start, end, line)
    for k, seg in enumerate(plan["segments"]):
        p = os.path.join(work, f"s{k:02d}.mp4")
        # 이 세그먼트의 대사 배치(at = 세그먼트 안 시작 초, 없으면 앞 대사 뒤에 이어서)
        placed, cur = [], lead
        for item in (seg.get("lines") or []) if voice else []:
            lid, at = (item, None) if isinstance(item, str) else (item["id"], item.get("at"))
            a = max(cur, at if at is not None else cur)
            placed.append((a, voice[lid])); cur = a + voice[lid]["dur"] + gap
        need = (cur - gap + tail) if placed else 0
        if seg["type"] == "still":
            seg = dict(seg, sec=max(seg["sec"], need))
            enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                                    "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
                                    "-pix_fmt", "yuv420p", p], stdin=subprocess.PIPE)
            for fr in still_frames(seg, ep_dir, rng):
                enc.stdin.write(np.asarray(fr).tobytes())
            enc.stdin.close(); enc.wait()
            d = max(1, round(seg["sec"] * FPS)) / FPS
        else:
            src = os.path.join(ep_dir, seg["clip"])
            subs = []
            for j, (a, b) in enumerate(seg["parts"]):
                q = os.path.join(work, f"s{k:02d}_{j}.mp4")
                sh("-ss", str(a), "-to", str(b), "-i", src, "-an", "-vf", f"scale={W}:{H}:flags=lanczos,fps={FPS}",
                   "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p", q)
                subs.append(q)
            lst = os.path.join(work, f"s{k:02d}.txt")
            open(lst, "w").write("".join(f"file '{os.path.abspath(q)}'\n" for q in subs))
            sh("-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", p + ".raw.mp4")
            d0 = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p + ".raw.mp4"],
                                      capture_output=True, text=True).stdout)
            if need > d0 + 0.05:                        # 대사가 더 길면: 최대 2배 느리게(스톱모션이라 자연스러움) + 남으면 마지막 프레임 정지
                k = min(need / d0, seg.get("max_slow", 2.0))
                rest = max(need - d0 * k, 0)
                vf = f"setpts=PTS*{k:.4f},fps={FPS}" + (f",tpad=stop_mode=clone:stop_duration={rest:.2f}" if rest > 0.02 else "")
                sh("-i", p + ".raw.mp4", "-vf", vf, "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p", p)
                d = d0 * k + rest
            else:
                os.replace(p + ".raw.mp4", p); d = d0
        for a, ln in placed:
            events.append([t + a, t + a + ln["dur"], ln])
        for fx in seg.get("sfx", []):
            sfx_events.append((t + fx["at"], fx["kind"], fx.get("gain", 1.0)))
        starts.append(t); t += d; parts.append(p)
        print(f"[office] seg{k} {seg.get('img') or seg.get('clip')} {d:.2f}s 대사 {len(placed)}", flush=True)
    total = t
    lst = os.path.join(work, "all.txt")
    open(lst, "w").write("".join(f"file '{os.path.abspath(q)}'\n" for q in parts))
    raw = os.path.join(work, "raw.mp4")
    sh("-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", raw)

    # 자막 구간: 목소리가 있으면 대사 단위, 없으면 콘티 narr
    spans = []
    if voice:
        for n, (a, b, ln) in enumerate(events):
            nxt = events[n + 1][0] if n + 1 < len(events) else total
            end = min(max(b + 0.5, a + 1.0), nxt - 0.05, total - 0.05)
            spans.append([a, end, dict(ln["sub"], ko=ln["ko"]), ln])
    else:
        for k, seg in enumerate(plan["segments"]):
            cid = seg.get("narr")
            if cid and any(narr.get(cid, {}).values()):
                if spans:
                    spans[-1][1] = min(starts[k] - 0.1, spans[-1][0] + 6.5)
                spans.append([starts[k] + 0.1, (starts[k + 1] if k + 1 < len(starts) else total) - 0.1, narr[cid], None])
    for lang in ("ko", "en", "ja", "es"):
        with open(f"{os.path.splitext(out)[0]}.{lang}.srt", "w", encoding="utf-8") as f:
            n = 0
            for a, b, tx, ln in spans:
                if tx.get(lang):
                    n += 1
                    who = (ln or {}).get("name")
                    body = tx[lang] if not who or lang != "ko" else f"{who}: {tx[lang]}"
                    f.write(f"{n}\n{stamp(a)} --> {stamp(b)}\n{body}\n\n")

    # 화면 글자(태그 줄 + 선택적 자막)
    ins, filt, last = [], [], "[0:v]"
    tag = conti.get("tag_line", {}).get(burn or "ko")
    ov = []
    if tag:
        tp = os.path.join(work, "tag.png"); text_png(tag, tp, 58, burn or "ko", box=True)
        ov.append((tp, 60, 150, 0.15, plan.get("tag_sec", 2.0)))
    if burn:
        for i, (a, b, tx, ln) in enumerate(spans):
            if not tx.get(burn):
                continue
            cp = os.path.join(work, f"cap{i}.png")
            cw, chh = text_png(tx[burn], cp, 62, burn, name=(ln or {}).get("name") if burn == "ko" else None,
                               color=(ln or {}).get("color", (255, 250, 238)))
            ov.append((cp, (W - cw) // 2, int(H * 0.69) - (chh - 100 if (ln or {}).get("name") else 0) // 2, a, b))
    for i, (p, x, y, a, b) in enumerate(ov):
        ins += ["-i", p]
        filt.append(f"{last}[{i + 1}:v]overlay={x}:{y}:enable='between(t,{a:.2f},{b:.2f})'[v{i}]")
        last = f"[v{i}]"
    nxt_in = len(ov) + 1
    alabels = []
    if voice and events:                                 # 대사 트랙
        vl = []
        for n, (a, b, ln) in enumerate(events):
            src = ln["file"]
            if ln.get("fx"):
                src = voice_fx(src, os.path.join(work, f"fx{n}.wav"), ln["fx"])
            if plan.get("line_level"):                    # 배역마다 다른 목소리 크기를 맞춤(평균 음량 기준)
                vd = subprocess.run(["ffmpeg", "-hide_banner", "-i", src, "-af", "volumedetect", "-f", "null", "-"],
                                    capture_output=True, text=True).stderr
                mv = float(re.search(r"mean_volume: (-?[\d.]+) dB", vd).group(1))
                gp = os.path.join(work, f"lvl{n}.wav")
                sh("-i", src, "-af", f"volume={plan['line_level'] - mv:.2f}dB,alimiter=limit=0.95", gp)
                src = gp
            if plan.get("room"):                          # 같은 방에서 말하는 느낌(짧은 울림 + 너무 깨끗한 고음 살짝 깎기)
                rp = os.path.join(work, f"room{n}.wav")
                sh("-i", src, "-af", "highpass=f=90,lowpass=f=12500,aecho=0.85:0.5:22|41:0.12|0.07,apad=pad_dur=0.25", rp)
                src = rp
            ins += ["-i", src]
            ms = int(a * 1000)
            filt.append(f"[{nxt_in}:a]adelay={ms}|{ms},apad[vl{n}]"); vl.append(f"[vl{n}]"); nxt_in += 1
        filt.append("".join(vl) + f"amix=inputs={len(vl)}:normalize=0:duration=longest,atrim=0:{total:.2f},asplit=2[vox][vkey]")
    if sfx_events:
        sl = []
        for n, (a, kind, g) in enumerate(sfx_events):
            ins += ["-i", make_sfx(kind, os.path.join(work, f"sfx_{kind}.wav"))]
            ms = int(max(a, 0) * 1000)
            filt.append(f"[{nxt_in}:a]adelay={ms}|{ms},volume={g},apad[sx{n}]"); sl.append(f"[sx{n}]"); nxt_in += 1
        filt.append("".join(sl) + f"amix=inputs={len(sl)}:normalize=0:duration=longest,atrim=0:{total:.2f}[sfx]")
        alabels.append("[sfx]")
    if plan.get("room_tone"):                             # 사무실 공기 소리(아주 작게) — 대사 사이 '디지털 무음' 없애기
        filt.append(f"anoisesrc=d={total:.2f}:c=brown:r=44100:a=0.02,lowpass=f=900,volume={plan['room_tone']}[tone]")
        alabels.append("[tone]")
    if music:
        ins += ["-i", music]
        g = plan.get("music_gain", 0.5) * (0.6 if voice else 1.0)
        filt.append(f"[{nxt_in}:a]atrim=0:{total:.2f},volume={g},afade=t=in:d=0.4,afade=t=out:st={total - 1.4:.2f}:d=1.4[bgm0]")
        if voice and events:                             # 대사 나올 때 음악을 살짝 낮춤
            filt.append("[bgm0][vkey]sidechaincompress=threshold=0.03:ratio=5:attack=20:release=350[bgm]")
        else:
            filt.append("[bgm0]anull[bgm]")
        alabels.append("[bgm]")
    if voice and events:
        alabels.append("[vox]")
    if alabels:
        filt.append("".join(alabels) + f"amix=inputs={len(alabels)}:normalize=0:duration=first,loudnorm=I=-15:TP=-1.5:LRA=11,aresample=48000[a]")
    cmd = ["-i", raw, *ins]
    if filt:
        cmd += ["-filter_complex", ";".join(filt)]
    cmd += ["-map", last if ov else "0:v"]
    if alabels:
        cmd += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
    cmd += ["-c:v", "libx264", "-crf", "19", "-preset", "medium", "-pix_fmt", "yuv420p", "-t", f"{total:.2f}", out]
    sh(*cmd)
    print(f"[office] ✅ {out} ({total:.1f}s)")
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    def opt(k):
        return a[a.index(k) + 1] if k in a else None
    pos = [x for i, x in enumerate(a) if not x.startswith("--") and (i == 0 or not a[i - 1].startswith("--"))]
    render(pos[0], pos[1], music=opt("--music"), burn=opt("--burn"))
