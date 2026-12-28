"""목소리 복원사 티저 45초 렌더 (캐스토 2026-12-27). 9:16 720x1280 30fps.
영상: Flow Veo 3.1 Lite 클립 9개 + Nano Banana 정지 4장 + 렌더러 그래픽(파형·글씨·제목).
소리: ElevenLabs 대사 9줄 + ffmpeg 합성(드론·심장박동·딸깍·전화 잡음·마지막 타격음). 클립 원래 소리는 쓰지 않는다.
워터마크(Veo·Nano Banana 표시)는 자르거나 가리지 않는다."""
import os, subprocess, json
from PIL import Image, ImageDraw, ImageFont, ImageFilter

U = os.environ.get("CASTO_PILOT") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # Casto/pilot
CL = f"{U}/teaser_vr/clips"; IM = f"{U}/teaser_vr/img"; LN = f"{U}/voice/voice_restorer_teaser/voice/lines"
PEN = f"{U}/teaser_vr/fonts/NanumPenScript-Regular.ttf"
SANS = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
SERIF = "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"
W, H, FPS = 720, 1280, 30
OUT = os.path.dirname(os.path.abspath(__file__)); T = f"{OUT}/tmp"; os.makedirs(T, exist_ok=True)


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise SystemExit(r.stderr[:600] + " ... " + r.stderr[-400:])


def font(path, size, ttc_kr=True):
    if path.endswith(".ttc"):
        for i in range(10):          # KR 판 찾기
            try:
                f = ImageFont.truetype(path, size, index=i)
            except OSError:
                break
            if "KR" in f.getname()[0]:
                return f
    return ImageFont.truetype(path, size)


def dur(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
                                capture_output=True, text=True, check=True).stdout.strip())


# ---------- 영상 구간 ----------
# (이름, 길이, 종류, 소스, 시작초)
SEG = [
    ("01_wave", 3.0, "wave", None, 0),
    ("02", 3.0, "clip", "s02", 3.5),
    ("03", 4.6, "clip", "s03", 0.5),
    ("04", 2.8, "clip", "s04", 2.0),
    ("05", 1.8, "clip", "s05", 2.2),
    ("06", 2.7, "clip", "s06", 3.0),
    ("07", 1.7, "clip", "s07", 4.0),
    ("08", 5.0, "clip", "s08", 1.0),
    ("09a", 1.4, "still", "s09a/s09a_0.png", 0),
    ("09b", 1.4, "still", "s09b/s09b_0.png", 0),
    ("10", 4.2, "clip", "s10", 0.0),
    ("11a", 1.2, "still", "s11a/s11a_0.png", 0),
    ("11b", 1.2, "still", "s11b/s11b_1.png", 0),
    ("11c", 1.4, "wave2", None, 0),
    ("12", 4.2, "clip", "s12", 3.5),
    ("13_title", 5.4, "title", None, 0),
]
t = 0.0
for s in SEG:
    s_start = t; t += s[1]
TOTAL = round(t, 2)
starts = {}
acc = 0.0
for s in SEG:
    starts[s[0]] = acc; acc += s[1]
print("총 길이", TOTAL)

VF_BASE = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={FPS},format=yuv420p"


def png_overlay(name, draw_fn):
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); draw_fn(im); p = f"{T}/{name}.png"; im.save(p); return p


def handwriting(text, size=64, w=520, h=None, rot=-3):
    """메모·쪽지 위 손글씨(렌더러 합성)."""
    f = font(PEN, size)
    def d(im):
        g = Image.new("RGBA", (W, H), (0, 0, 0, 0)); dd = ImageDraw.Draw(g)
        bb = dd.textbbox((0, 0), text, font=f)
        x = (W - (bb[2] - bb[0])) // 2; y = int(H * 0.55)
        dd.text((x, y), text, font=f, fill=(35, 30, 45, 235))
        im.alpha_composite(g.rotate(rot, center=(W // 2, int(H * 0.58)), resample=Image.BICUBIC))
    return d


segfiles = []
for name, L, kind, src, ss in SEG:
    out = f"{T}/seg_{name}.mp4"
    if kind == "clip":
        run(["ffmpeg", "-v", "error", "-y", "-ss", str(ss), "-t", str(L), "-i", f"{CL}/{src}.mp4", "-an",
             "-vf", VF_BASE, "-c:v", "libx264", "-crf", "18", out])
    elif kind == "still":
        frames = int(L * FPS)
        zoom = f"zoompan=z='1+0.0009*on':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS}"
        vf = f"scale={W*2}:{H*2}:force_original_aspect_ratio=increase,crop={W*2}:{H*2},{zoom},format=yuv420p"
        inputs = ["-loop", "1", "-t", str(L), "-i", f"{IM}/{src}"]
        filt = f"[0:v]{vf}[v]"
        if name == "09a":                                      # 메모 글씨
            p = png_overlay("hw_memo", handwriting("서해야, 미안해.", 70))
            inputs += ["-loop", "1", "-t", str(L), "-i", p]; filt = f"[0:v]{vf}[b];[b][1:v]overlay=0:0:format=auto,format=yuv420p[v]"
        if name == "09b":                                      # 명찰
            fb = font(SANS, 40)
            def badge(im):
                d = ImageDraw.Draw(im); cx = 386
                for txt, f, y, col in (("윤서해", font(SANS, 36), 630, (35, 35, 45, 235)), ("다시, 목소리", font(SANS, 18), 690, (95, 95, 105, 220))):
                    bb = d.textbbox((0, 0), txt, font=f); d.text((cx - (bb[2] - bb[0]) // 2, y), txt, font=f, fill=col)
            p = png_overlay("badge", badge)
            inputs += ["-loop", "1", "-t", str(L), "-i", p]; filt = f"[0:v]{vf}[b];[b][1:v]overlay=0:0:format=auto,format=yuv420p[v]"
        run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", filt, "-map", "[v]", "-t", str(L),
             "-c:v", "libx264", "-crf", "18", "-r", str(FPS), out])
    elif kind == "wave":
        run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-t", str(L), "-i", "anullsrc=r=44100:cl=mono",
             "-i", f"{LN}/L01.wav", "-filter_complex",
             f"[1:a]adelay=600|600,apad,atrim=0:{L},showwaves=s={W}x220:mode=cline:rate={FPS}:colors=0xd9e6ff:scale=sqrt[w];"
             f"color=c=black:s={W}x{H}:r={FPS}:d={L}[bg];[bg][w]overlay=0:(H-220)/2,format=yuv420p[v]",
             "-map", "[v]", "-t", str(L), "-c:v", "libx264", "-crf", "18", out])
    elif kind == "wave2":                                     # 파형 두 줄이 겹침(같은 목소리?)
        run(["ffmpeg", "-v", "error", "-y", "-i", f"{LN}/L01.wav", "-i", f"{LN}/L07.wav", "-filter_complex",
             f"[0:a]apad,atrim=0:{L},showwaves=s={W}x200:mode=line:rate={FPS}:colors=0x9fc3ff[a];"
             f"[1:a]apad,atrim=0:{L},showwaves=s={W}x200:mode=line:rate={FPS}:colors=0xff8f6b[b];"
             f"color=c=0x07080c:s={W}x{H}:r={FPS}:d={L}[bg];[bg][a]overlay=0:520[x];[x][b]overlay=0:560:format=auto,format=yuv420p[v]",
             "-map", "[v]", "-t", str(L), "-c:v", "libx264", "-crf", "18", out])
    elif kind == "title":
        last = f"{T}/last.png"
        run(["ffmpeg", "-v", "error", "-y", "-sseof", "-0.3", "-i", f"{CL}/s12.mp4", "-frames:v", "1", "-vf", VF_BASE, last])
        bg = Image.open(last).convert("RGB").filter(ImageFilter.GaussianBlur(18))
        bg = Image.blend(bg, Image.new("RGB", bg.size, (0, 0, 0)), 0.72)
        d = ImageDraw.Draw(bg)
        ft = font(SERIF, 92); fl = font(SANS, 34); fs = font(SANS, 26); fb = font(SANS, 24)
        def center(txt, f, y, fill):
            bb = d.textbbox((0, 0), txt, font=f); d.text(((W - (bb[2] - bb[0])) // 2, y), txt, font=f, fill=fill)
        center("목소리 복원사", ft, 470, (240, 236, 228))
        d.line([(W // 2 - 120, 600), (W // 2 + 120, 600)], fill=(160, 150, 140), width=2)
        center("고인이 하지 않은 말은,", fl, 640, (210, 204, 196))
        center("만들지 않습니다.", fl, 690, (210, 204, 196))
        center("숏드라마 · 40화", fs, 790, (170, 165, 160))
        center("플롯가든 Plot Garden", fb, 1000, (150, 146, 140))
        bg.save(f"{T}/title.png")
        run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-t", str(L), "-i", f"{T}/title.png", "-vf",
             f"fps={FPS},format=yuv420p,fade=t=in:st=0:d=0.6", "-c:v", "libx264", "-crf", "18", out])
    segfiles.append(out)

with open(f"{T}/list.txt", "w") as f:
    for p in segfiles:
        f.write(f"file '{p}'\n")
run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", f"{T}/list.txt", "-c", "copy", f"{T}/video_raw.mp4"])

# ---------- 자막(대사) ----------
CAP = [  # (시작, 끝, 글)
    (0.6, 3.0, "서해야, 미안해."),
    (starts["03"] + 0.2, starts["03"] + 4.6, "저는 세상을 떠난 사람의 목소리를\n되살립니다."),
    (starts["06"] + 0.05, starts["06"] + 2.7, "너는… 내 자랑이었다."),
    (starts["07"] + 0.2, starts["07"] + 1.6, "밥 먹었어?"),
    (starts["08"] + 0.2, starts["08"] + 4.8, "살아 있는 사람 목소리도… 되나요?\n남편이요."),
    (starts["10"] + 0.8, starts["10"] + 3.1, "아내를… 막아 주세요."),
    (starts["11a"] + 0.2, starts["11c"] + 1.3, "불이 났어요… 여기요, 빨리요!"),
    (starts["12"] + 0.4, starts["12"] + 4.1, "왜, 살아 있는 사람의 목소리가\n필요하죠?"),
]
fc = font(SANS, 40)
cap_inputs, cap_filters = [], []
prev = "0:v"
for i, (a, b, txt) in enumerate(CAP):
    def d(im, txt=txt):
        dd = ImageDraw.Draw(im); y = 880
        for line in txt.split("\n"):
            bb = dd.textbbox((0, 0), line, font=fc); x = (W - (bb[2] - bb[0])) // 2
            dd.text((x, y), line, font=fc, fill=(255, 255, 255, 255), stroke_width=4, stroke_fill=(0, 0, 0, 200))
            y += 58
    p = png_overlay(f"cap{i}", d)
    cap_inputs += ["-i", p]
    cap_filters.append(f"[{prev}][{i+1}:v]overlay=0:0:enable='between(t,{a:.2f},{b:.2f})'[c{i}]")
    prev = f"c{i}"
# 쪽지 글씨(재훈) — 10 구간 끝
def note_card(im):
    card = Image.new("RGBA", (W, H), (0, 0, 0, 0)); dd = ImageDraw.Draw(card)
    x0, y0, x1, y1 = 150, 840, 570, 1000
    dd.rounded_rectangle((x0 + 6, y0 + 8, x1 + 6, y1 + 8), 10, fill=(0, 0, 0, 110))
    dd.rounded_rectangle((x0, y0, x1, y1), 10, fill=(238, 230, 212, 250))
    for yy in range(y0 + 40, y1, 44):
        dd.line([(x0 + 20, yy), (x1 - 20, yy)], fill=(200, 190, 175, 160), width=1)
    f = font(PEN, 64); txt = "아내를 막아 주세요."; bb = dd.textbbox((0, 0), txt, font=f)
    dd.text(((W - (bb[2] - bb[0])) // 2, y0 + 50), txt, font=f, fill=(40, 34, 48, 240))
    im.alpha_composite(card.rotate(2.5, center=(W // 2, 920), resample=Image.BICUBIC))
note = png_overlay("hw_note", note_card)
cap_inputs += ["-i", note]; n = len(CAP) + 1
cap_filters.append(f"[{prev}][{n}:v]overlay=0:0:enable='between(t,{starts['10']+3.1:.2f},{starts['10']+4.2:.2f})'[cn]")
prev = "cn"
run(["ffmpeg", "-v", "error", "-y", "-i", f"{T}/video_raw.mp4", *cap_inputs, "-filter_complex", ";".join(cap_filters),
     "-map", f"[{prev}]", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", f"{T}/video_cap.mp4"])

# ---------- 소리 ----------
SR = 44100
lines = [  # (파일, 시작초, 추가 필터)
    ("L01", 0.6, "volume=1.2"),
    ("L02", starts["03"] + 0.2, "volume=1.1"),
    ("L03", starts["04"] + 0.0, "atrim=0:3.0,afade=t=out:st=2.4:d=0.6,aecho=0.6:0.5:60:0.25,volume=0.85"),
    ("L04", starts["06"] + 0.05, "aecho=0.7:0.6:40:0.2,volume=1.0"),
    ("L05", starts["07"] + 0.2, "volume=1.0"),
    ("L06", starts["08"] + 0.2, "volume=1.15"),
    ("L07", starts["10"] + 0.8, "volume=1.2"),
    ("L08", starts["11a"] + 0.2, "highpass=f=350,lowpass=f=3200,acrusher=bits=10:mix=0.25,volume=1.3"),
    ("L09", starts["12"] + 0.4, "volume=1.2"),
]
ain, af = [], []
for i, (f, st, flt) in enumerate(lines):
    ain += ["-i", f"{LN}/{f}.wav"]
    ms = int(st * 1000)
    af.append(f"[{i}:a]aresample={SR},aformat=channel_layouts=stereo,{flt},adelay={ms}|{ms}[l{i}]")
k = len(lines)
# 효과음·드론은 numpy로 한 파일에 합성(ffmpeg 식의 쉼표 문제 회피)
import numpy as np, wave
n = int(TOTAL * SR); tt = np.arange(n) / SR; fx = np.zeros(n)
ramp = np.clip((tt - starts["11a"]) / 6, 0, 1)
fx += 0.05*np.sin(2*np.pi*55*tt) + 0.035*np.sin(2*np.pi*82.4*tt)*(0.6+0.4*np.sin(2*np.pi*0.25*tt)) + 0.025*np.sin(2*np.pi*110.3*tt)*ramp
rng = np.random.default_rng(7); pn = np.cumsum(rng.normal(0, 1, n)); pn -= np.convolve(pn, np.ones(2000)/2000, mode="same"); pn /= (np.abs(pn).max() + 1e-9)
fx += 0.02 * pn
fx *= np.clip(tt/1.5, 0, 1) * np.clip((TOTAL - tt)/2.5, 0, 1)
def add(st, sig):
    i = int(st*SR); j = min(n, i+len(sig)); fx[i:j] += sig[:j-i]
# 심장 박동(09 구간 2.8초)
for k2 in range(4):
    for off, f0, a0 in ((0, 52, 0.55), (0.22, 48, 0.40)):
        s0 = np.arange(int(0.35*SR))/SR; add(starts["09a"] + k2*0.86 + off, a0*np.sin(2*np.pi*f0*s0)*np.exp(-14*s0))
# 금고 딸깍
s0 = np.arange(int(0.06*SR))/SR; cl = rng.normal(0, 1, len(s0)); cl = np.diff(np.concatenate([[0], cl])); add(starts["05"]+0.25, 0.5*cl*np.exp(-60*s0))
# 전화 잡음(11 구간)
s0 = np.arange(int(3.6*SR))/SR; ph = rng.normal(0, 1, len(s0)); ph = np.convolve(ph, np.ones(6)/6, mode="same"); add(starts["11a"], 0.05*ph*np.clip(s0/0.2,0,1)*np.clip((3.6-s0)/0.4,0,1))
# 제목 타격음
s0 = np.arange(int(3.5*SR))/SR; add(starts["13_title"], 0.8*np.sin(2*np.pi*44*s0)*np.exp(-2.2*s0) + 0.25*np.sin(2*np.pi*88*s0)*np.exp(-3*s0))
pcm = (np.clip(fx, -1, 1) * 32767).astype(np.int16)
with wave.open(f"{T}/fx.wav", "wb") as wv:
    wv.setnchannels(1); wv.setsampwidth(2); wv.setframerate(SR); wv.writeframes(pcm.tobytes())
ain += ["-i", f"{T}/fx.wav"]
af.append(f"[{k}:a]aformat=channel_layouts=stereo[fxa]")
mix_in = "".join(f"[l{i}]" for i in range(k)) + "[fxa]"
af.append(f"{mix_in}amix=inputs={k+1}:normalize=0:duration=longest,atrim=0:{TOTAL},"
          f"loudnorm=I=-15:TP=-1.5:LRA=11[aout]")
run(["ffmpeg", "-v", "error", "-y", *ain, "-filter_complex", ";".join(af), "-map", "[aout]", "-ar", str(SR), f"{T}/audio.wav"])

final = f"{OUT}/목소리복원사_티저_v1.mp4"
run(["ffmpeg", "-v", "error", "-y", "-i", f"{T}/video_cap.mp4", "-i", f"{T}/audio.wav", "-map", "0:v", "-map", "1:a",
     "-c:v", "libx264", "-crf", "19", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
     "-movflags", "+faststart", "-shortest", final])
print(json.dumps({"out": final, "dur": dur(final), "starts": starts}, ensure_ascii=False, indent=1))
