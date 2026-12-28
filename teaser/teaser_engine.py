"""티저 엔진 (캐스토 2026-12-27) — spec.json 하나로 티저를 만든다. 고칠 때는 spec만 바꾸고 버전을 올린다.
사용: python3 teaser_engine.py spec.json           # 렌더 + 자동 검사
shots 종류: clip(영상) · still(사진, 천천히 확대) · wave(검은 화면 파형) · card(글씨 카드) · title(제목) · black
소리 4겹: lines(대사) · sfx(효과음) · native(영상 원래 소리) · music(음악, 대사 때 자동으로 줄어듦)
워터마크(Veo·Nano Banana)는 자르거나 가리지 않는다(확대 1.06 이하, 자막은 화면 가운데 아래)."""
import json, os, subprocess, sys
import cv2, numpy as np
from PIL import Image, ImageDraw, ImageFont

SP = json.load(open(sys.argv[1], encoding="utf-8"))
W, H, FPS, SR = 720, 1280, 30, 48000
SANS = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"; SERIF = "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"
ROOT = os.environ.get("CASTO_DIR") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # Casto 폴더. 엔진을 다른 곳에 복사해 돌리면 CASTO_DIR로 알려 준다
P = lambda p: p.replace("$C", SP["paths"]["C"]).replace("$L", SP["paths"]["L"]).replace("$ROOT", ROOT)


def font(path, size):
    if path.endswith(".ttc"):
        for i in range(12):
            try: f = ImageFont.truetype(path, size, index=i)
            except OSError: break
            if "KR" in f.getname()[0]: return f
    return ImageFont.truetype(path, size)


def audio(p, ss=0, dur=None, hp=None, lp=None, af=None):
    flt = [x for x in (f"highpass=f={hp}" if hp else None, f"lowpass=f={lp}" if lp else None, af) if x]
    c = ["ffmpeg", "-v", "error", "-ss", str(ss)] + (["-t", str(dur)] if dur else []) + ["-i", P(p), "-vn"] + (["-af", ",".join(flt)] if flt else []) + ["-f", "f32le", "-ac", "2", "-ar", str(SR), "-"]
    return np.frombuffer(subprocess.run(c, capture_output=True, check=True).stdout, np.float32).reshape(-1, 2).copy()


# ---- 시간표 ----
t = 0.0; T0 = {}
for s in SP["shots"]:
    s["n0"] = round(t * FPS); t += s["len"]; s["n1"] = round(t * FPS); T0[s["id"]] = s["n0"] / FPS
TOTAL = SP["shots"][-1]["n1"] / FPS
def at(e):
    if isinstance(e, (int, float)): return float(e)
    a, _, b = e.partition("+"); return T0[a] + float(b or 0)


# ---- 그림 ----
def cover(im):
    h, w = im.shape[:2]; k = max(W / w, H / h); im = cv2.resize(im, (round(w * k), round(h * k)), interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    y, x = (im.shape[0] - H) // 2, (im.shape[1] - W) // 2; return im[y:y + H, x:x + W]
def zoom(im, z, fx=.5, fy=.5):
    M = np.float32([[z, 0, W * fx * (1 - z)], [0, z, H * fy * (1 - z)]]); return cv2.warpAffine(im, M, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
def text_layer(lines, size, fpath, y, fill, stroke=0, gap=1.32, track=0):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im); f = font(fpath, size)
    for ln in lines:
        w = sum(d.textlength(c, font=f) + track for c in ln) - track; x = (W - w) / 2
        if track:
            for c in ln: d.text((x, y), c, font=f, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0, 210)); x += d.textlength(c, font=f) + track
        else: d.text((x, y), ln, font=f, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0, 210))
        y += size * gap
    a = np.array(im).astype(np.float32); return a[..., :3], a[..., 3:] / 255
def put(fr, layer, a=1.0):
    return fr * (1 - layer[1] * a) + layer[0] * layer[1] * a
ease = lambda x: float(np.clip(x, 0, 1) ** 2 * (3 - 2 * np.clip(x, 0, 1)))
rng = np.random.default_rng(3); GR = [cv2.resize(rng.normal(0, 1, (H // 2, W // 2)).astype(np.float32), (W, H)) for _ in range(8)]
WCACHE = {}
def wave_frame(fr, src, tt, y, color, amp=1.0, bars=72):
    if src not in WCACHE:
        x = audio(src)[:, 0]; n = SR // 60; e = np.sqrt((x[:len(x) // n * n].reshape(-1, n) ** 2).mean(1)); WCACHE[src] = e / (e.max() + 1e-9)
    e = WCACHE[src]; bw = 6; gap = (W - 120) / bars
    for b in range(bars):
        k = int((tt - abs(b - bars / 2) * .012) * 60); v = e[k] if 0 <= k < len(e) else 0
        j = .35 + .65 * abs(np.sin(b * 12.9898 + k * .35)); taper = np.cos((b - bars / 2) / bars * np.pi) ** .7 if abs(b - bars / 2) < bars / 2 else 0
        h = 2 + v ** .8 * 190 * j * taper * amp; x = int(60 + b * gap)
        cv2.rectangle(fr, (x, int(y - h)), (x + bw, int(y + h)), color, -1)
    return fr


def frames(s):
    n = s["n1"] - s["n0"]; k = s["type"]; z0, z1 = s.get("zoom", [1, 1]); fx, fy = s.get("focus", [.5, .5]); fade = s.get("fade_in", 0)
    if k == "clip":
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(s.get("ss", 0)), "-i", P(s["src"]), "-frames:v", str(n), "-vf", f"fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, check=True).stdout
        A = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
        if not len(A): raise SystemExit(f"[티저] 컷 {s['id']}: {s['src']} 에서 그림을 한 장도 못 읽었다(시작 {s.get('ss', 0)}초가 영상 길이를 넘었는지 확인)")
    if k in ("still", "card", "title"): bg = cover(np.array(Image.open(P(s["src"])).convert("RGB"))) if s.get("src") else np.zeros((H, W, 3), np.uint8)
    if k == "card": L = [text_layer([l], s.get("size", 66), SERIF, s.get("y", 540) + i * s.get("size", 66) * 1.5, (238, 234, 226, 255), track=2) for i, l in enumerate(s["lines"])]
    if k == "title":
        big = text_layer([s["title"]], 104, SERIF, 500, (244, 240, 232, 255), track=4); tag = text_layer(s["tag"], 36, SANS, 690, (214, 208, 200, 255), gap=1.45); sm = text_layer([s["credit"]], 25, SANS, 860, (165, 160, 154, 255)); ai = text_layer([s["ai"]], 21, SANS, 1090, (135, 131, 126, 255))
    for i in range(n):
        u = i / max(n - 1, 1); tt = i / FPS
        if k == "clip": fr = A[min(i, len(A) - 1)].astype(np.float32)
        elif k == "still": fr = zoom(bg, z0 + (z1 - z0) * u, fx, fy).astype(np.float32) * s.get("gain", 1)
        elif k == "wave":
            fr = np.zeros((H, W, 3), np.uint8); fr[:] = (5, 6, 9)
            for w in s["waves"]: fr = wave_frame(fr, w["src"], tt - w.get("delay", 0), w["y"], tuple(w["color"]), w.get("amp", 1))
            fr = fr.astype(np.float32)
            glow = cv2.GaussianBlur(fr, (0, 0), 14); fr = np.minimum(fr + glow * .9, 255)
        elif k == "card":
            fr = zoom(bg, 1 + .05 * u).astype(np.float32) * .55
            for j, l in enumerate(L): fr = put(fr, l, ease((tt - .06 - j * s.get("step", .35)) / .16))
        elif k == "title":
            fr = zoom(bg, 1.05 - .04 * u).astype(np.float32) * .38
            fl = max(0, 1 - tt / .18); fr = put(fr, big, ease(tt / .1)); fr += 70 * fl
            g = (W // 2 - int(150 * ease((tt - .3) / .5)), W // 2 + int(150 * ease((tt - .3) / .5))); fr[656:658, g[0]:g[1]] = (170, 160, 148)
            fr = put(put(fr, tag, ease((tt - .7) / .3)), sm, ease((tt - 1.2) / .3)); fr = put(fr, ai, ease((tt - 1.2) / .3))
        else: fr = np.zeros((H, W, 3), np.float32)
        if fade: fr = fr * ease(tt / fade)
        fo = s.get("fade_out", 0)
        if fo: fr = fr * ease((s["len"] - tt) / fo)
        yield fr


# ---- 자막 ----
CAPS = []
for c in SP["caps"]:
    CAPS.append((at(c["at"]), at(c["at"]) + c["len"], text_layer(c["text"].split("\n"), c.get("size", 42), SANS, c.get("y", 900 if "\n" not in c["text"] else 872), tuple(c.get("fill", [255, 255, 255, 255])), stroke=4)))

out = SP["out"]; os.makedirs("tmp", exist_ok=True)
enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "21", "-preset", "medium", "-pix_fmt", "yuv420p", "tmp/v.mp4"], stdin=subprocess.PIPE)
g = 0
for s in SP["shots"]:
    for fr in frames(s):
        fr = fr + GR[(g * 5) % 8][..., None] * 2.0 * (0 if s["type"] == "black" else 1)
        for a, b, l in CAPS:
            if a <= g / FPS < b: fr = put(fr, l, min(1, (g / FPS - a) / .1 + .2))
        enc.stdin.write(np.clip(fr, 0, 255).astype(np.uint8).tobytes()); g += 1
enc.stdin.close()
if enc.wait() != 0: raise SystemExit("[티저] 영상 인코딩 실패(ffmpeg)")

# ---- 소리 ----
N = int(TOTAL * SR); mk = lambda: np.zeros((N, 2), np.float32); VO, FX, MU = mk(), mk(), mk(); db = lambda x: 10 ** (x / 20)
def fades(x, i, o):
    n = len(x); a, b = min(int(i * SR), n), min(int(o * SR), n)
    if a: x[:a] *= np.linspace(0, 1, a)[:, None]
    if b: x[n - b:] *= np.linspace(1, 0, b)[:, None]
    return x
def place(bus, x, t0):
    i = int(t0 * SR)
    if i < 0: x = x[-i:]; i = 0                    # 시작보다 앞선 소리는 앞을 자른다
    x = x[:max(0, N - i)]; bus[i:i + len(x)] += x
def loud(x):                                      # 말이 나는 구간만의 크기
    m = np.sqrt((x ** 2).mean(1)); w = m[m > m.max() * .1] if m.size else m
    if not w.size: return 0.0                      # 무음이면 키우지 않는다
    return 20 * np.log10(np.sqrt((w ** 2).mean()) + 1e-9)
for l in SP["lines"]:
    x = audio(l["file"], l.get("ss", 0), l.get("dur"), l.get("hp"), l.get("lp"), l.get("af")); x *= db(l.get("lufs", -17) - loud(x)); x = np.tanh(x * 1.1) / 1.1
    place(VO, fades(x, .01, l.get("fo", .04)), at(l["at"]))
for e in SP["sfx"]:
    x = audio(e["file"], e.get("ss", 0), e.get("dur"), e.get("hp"), e.get("lp")); x *= db(e.get("peak", -12)) / (np.abs(x).max() + 1e-9); place(FX, fades(x, e.get("fi", .005), e.get("fo", .15)), at(e["at"]))
m = SP["music"]; x = audio(m["file"], m.get("ss", 0)); x *= db(m.get("peak", -8)) / (np.abs(x).max() + 1e-9); place(MU, fades(x, .3, .5), at(m["at"]))
env = np.sqrt(np.maximum(0, cv2.blur((VO ** 2).sum(1).reshape(-1, 1), (1, int(.12 * SR) | 1)))).ravel(); duck = cv2.blur((env > .02).astype(np.float32).reshape(-1, 1), (1, int(.3 * SR) | 1)).ravel(); MU *= (1 - duck * (1 - db(-m.get("duck", 7))))[:, None]
ts = np.arange(N) / SR; mg = np.interp(ts, [at(a) for a, _ in m["auto"]], [db(b) if b > -60 else 0 for _, b in m["auto"]]); MU *= mg[:, None]
for a, b in SP.get("mute", []):                   # 40ms 동안 줄인 뒤 완전히 끈다
    i, j = max(0, int(at(a) * SR)), min(N, int(at(b) * SR))
    if j <= i: continue
    k = min(2000, j - i); FX[i:i + k] *= np.linspace(1, 0, k)[:, None]; FX[i + k:j] = 0; MU[i:j] = 0
mix = VO + FX + MU
import wave
def wr(p, x):
    with wave.open(p, "wb") as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())
wr("tmp/mix.wav", mix * min(1, .98 / (np.abs(mix).max() + 1e-9))); wr("tmp/mu.wav", MU); wr("tmp/vo.wav", VO); wr("tmp/fx.wav", FX)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "tmp/v.mp4", "-i", "tmp/mix.wav", "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out], check=True)

# ---- 자동 검사(T7) ----
x = audio(out, hp=200).mean(1); sec = [round(float(20 * np.log10(np.sqrt((x[i * SR:(i + 1) * SR] ** 2).mean()) + 1e-9)), 1) for i in range(int(len(x) / SR))]
L = [s["len"] for s in SP["shots"]]
rep = {"길이": round(TOTAL, 2), "컷": len(L), "평균컷": round(TOTAL / len(L), 2), "조용한초(-40dB이하,200Hz위)": [i for i, v in enumerate(sec) if v < -40], "초별": sec, "시작": {k: round(v, 2) for k, v in T0.items()}}
json.dump(rep, open(out.rsplit(".", 1)[0] + ".check.json", "w"), ensure_ascii=False, indent=1); print(json.dumps(rep, ensure_ascii=False))
