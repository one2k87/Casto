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


def text_png(text, path, size=64, lang="ko", box=False):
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
    im = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if box:
        d.rounded_rectangle((0, 0, tw - 1, th - 1), radius=22, fill=(30, 26, 22, 150))
    y = 12
    for l, b in zip(lines, ws):
        w = b[2] - b[0]
        d.text(((tw - w) / 2 - b[0], y - b[1]), l, font=f, fill=(255, 250, 238),
               stroke_width=0 if box else 6, stroke_fill=(40, 32, 26))
        y += b[3] - b[1] + 24
    im.save(path)
    return tw, th


def stamp(t):
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def render(ep_dir, out, music=None, burn=None):
    conti = json.load(open(os.path.join(ep_dir, "conti.json"), encoding="utf-8"))
    plan = json.load(open(os.path.join(ep_dir, "render.json"), encoding="utf-8"))
    narr = {c["id"]: c.get("narr") or {} for c in conti["cuts"]}
    work = out + "_work"; os.makedirs(work, exist_ok=True)
    rng = random.Random(7)
    parts, starts, t = [], [], 0.0
    for k, seg in enumerate(plan["segments"]):
        p = os.path.join(work, f"s{k:02d}.mp4")
        if seg["type"] == "still":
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
            sh("-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", p)
            d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
                                     capture_output=True, text=True).stdout)
        starts.append(t); t += d; parts.append(p)
        print(f"[office] seg{k} {seg.get('img') or seg.get('clip')} {d:.2f}s", flush=True)
    total = t
    lst = os.path.join(work, "all.txt")
    open(lst, "w").write("".join(f"file '{os.path.abspath(q)}'\n" for q in parts))
    raw = os.path.join(work, "raw.mp4")
    sh("-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", raw)

    # 내레이션 구간
    spans = []
    for k, seg in enumerate(plan["segments"]):
        cid = seg.get("narr")
        if cid and any(narr.get(cid, {}).values()):
            if spans:
                spans[-1][1] = min(starts[k] - 0.1, spans[-1][0] + 6.5)
            spans.append([starts[k] + 0.1, (starts[k + 1] if k + 1 < len(starts) else total) - 0.1, narr[cid]])
    for lang in ("ko", "en", "ja", "es"):
        with open(f"{os.path.splitext(out)[0]}.{lang}.srt", "w", encoding="utf-8") as f:
            n = 0
            for a, b, tx in spans:
                if tx.get(lang):
                    n += 1; f.write(f"{n}\n{stamp(a)} --> {stamp(b)}\n{tx[lang]}\n\n")

    # 글자 오버레이(태그 줄 + 선택적 자막)
    ins, filt, last = [], [], "[0:v]"
    tag = conti.get("tag_line", {}).get(burn or "ko")
    ov = []
    if tag:
        tp = os.path.join(work, "tag.png"); tw, th = text_png(tag, tp, 58, burn or "ko", box=True)
        ov.append((tp, 60, 150, 0.15, plan.get("tag_sec", 2.0)))
    if burn:
        for i, (a, b, tx) in enumerate(spans):
            if not tx.get(burn):
                continue
            cp = os.path.join(work, f"cap{i}.png"); cw, chh = text_png(tx[burn], cp, 62, burn)
            ov.append((cp, (W - cw) // 2, int(H * 0.70), a, b))
    for i, (p, x, y, a, b) in enumerate(ov):
        ins += ["-i", p]
        nxt = f"[v{i}]"
        filt.append(f"{last}[{i + 1}:v]overlay={x}:{y}:enable='between(t,{a:.2f},{b:.2f})'{nxt}")
        last = nxt
    mi = len(ov) + 1
    if music:
        ins += ["-i", music]
        g = plan.get("music_gain", 0.5)
        filt.append(f"[{mi}:a]atrim=0:{total:.2f},volume={g},afade=t=in:d=0.4,afade=t=out:st={total - 1.4:.2f}:d=1.4[a]")
    fc = ";".join(filt)
    cmd = ["-i", raw, *ins]
    if fc:
        cmd += ["-filter_complex", fc]
    cmd += ["-map", last if ov else "0:v"]
    if music:
        cmd += ["-map", "[a]", "-c:a", "aac", "-b:a", "160k"]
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
