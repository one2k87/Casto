"""글자 없는 LINE 스티커 묶음에 언어별 짧은 문구를 얹는다(문구는 AI가 아니라 편집으로 넣어 깔끔).
사용: python3 sticker_text.py <plain_dir> <captions.json> <lang> <out_dir>
"""
import sys, os, json, zipfile, shutil
import numpy as np, cv2
from PIL import Image, ImageDraw, ImageFont
FONT = '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc'
IDX = {'ja': 0, 'ko': 1, 'en': 1}
COL = (52, 46, 70)
def main(src, cap, lang, out):
    caps = json.load(open(cap, encoding='utf-8'))[lang]
    os.makedirs(out, exist_ok=True)
    files = []
    for i, t in enumerate(caps, 1):
        im = Image.open(os.path.join(src, f'{i:02d}.png')).convert('RGBA')
        bb = im.getbbox(); body = im.crop(bb)
        W, H, top = 370, 320, 74
        s = min((W - 20) / body.width, (H - top - 10) / body.height)
        body = body.resize((int(body.width * s) // 2 * 2, int(body.height * s) // 2 * 2), Image.LANCZOS)
        can = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        can.alpha_composite(body, ((W - body.width) // 2, H - 10 - body.height))
        d = ImageDraw.Draw(can)
        size = 46
        while True:
            f = ImageFont.truetype(FONT, size, index=IDX.get(lang, 1))
            l, tt, r, b = d.textbbox((0, 0), t, font=f, stroke_width=7)
            if r - l <= W - 24 or size <= 22: break
            size -= 2
        x = (W - (r - l)) // 2 - l; y = 10 + (top - 10 - (b - tt)) // 2 - tt
        d.text((x, y), t, font=f, fill=COL, stroke_width=7, stroke_fill=(255, 255, 255, 255))
        p = os.path.join(out, f'{i:02d}.png'); can.save(p); files.append(p)
    for n in ('main.png', 'tab.png'):
        shutil.copy(os.path.join(src, n), os.path.join(out, n)); files.append(os.path.join(out, n))
    tiles = [Image.open(f).convert('RGBA') for f in files[:len(caps)]]
    cols = 6; rows = (len(tiles) + cols - 1) // cols
    prev = Image.new('RGB', (cols * 190 + 10, rows * 168 + 10), (60, 58, 66))
    for k, tl in enumerate(tiles):
        r, c = divmod(k, cols); tl = tl.resize((185, 160))
        prev.paste(tl, (10 + c * 190, 10 + r * 168), tl)
    prev.save(os.path.join(out, '_preview.jpg'), quality=88)
    z = os.path.join(out, f'line_sticker_pack_{lang}.zip')
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
        for f in files: zf.write(f, os.path.basename(f))
    print('완성', z, f'{os.path.getsize(z)/1e6:.1f}MB')
if __name__ == '__main__':
    main(*sys.argv[1:5])
