"""LINE 스티커 묶음 자동 만들기 (2D 플랫 굿즈 원본 → 제출용 PNG + ZIP).

사용: python3 sticker_pack.py <out_dir> <grid1.png> [grid2.png ...] [--pick 1,2,5,...] [--main N] [--count 8|16|24|32|40]
- 오프화이트 배경의 스티커 표(여러 개가 놓인 그림)에서 배경을 투명으로 바꾸고 스티커를 하나씩 잘라 낸다.
- LINE 규격(creator.line.me/ko/guideline/sticker): 스티커 370×320 이하·짝수·투명 PNG·여백 약 10px, 기본 이미지 240×240, 대화 탭 96×74, ZIP 60MB 이하.
- 제출 화면에서 「AI 사용」을 '예'로 표시해야 한다(LINE 규칙). 카카오는 생성형 AI 제작 이모티콘 제안이 제한되므로 이 묶음은 카카오에 쓰지 않는다.
"""
import sys, os, zipfile
import numpy as np, cv2

def cut(path):
    im = cv2.imread(path, cv2.IMREAD_COLOR)
    h, w = im.shape[:2]
    corners = np.concatenate([im[:12, :12].reshape(-1, 3), im[:12, -12:].reshape(-1, 3), im[-12:, :12].reshape(-1, 3), im[-12:, -12:].reshape(-1, 3)])
    bg = np.median(corners, 0)
    # 배경과 닮은 색을 이미지 가장자리에서부터 채워 나가며(연결된 것만) 배경으로 본다 — 스티커 안의 흰색은 남는다
    diff = np.abs(im.astype(int) - bg).max(2)
    cand = (diff <= 9).astype(np.uint8)
    n, lab = cv2.connectedComponents(cand, connectivity=4)
    edge = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])))
    bgmask = np.isin(lab, [e for e in edge if e != 0] if 0 not in edge or True else [])
    bgmask &= cand.astype(bool)
    fg = (~bgmask).astype(np.uint8)
    fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    n2, lab2, stats, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
    out = []
    for i in range(1, n2):
        x, y, ww, hh, area = stats[i]
        if area < (h * w) * 0.004:  # 작은 조각(워터마크 반짝이·잡티)은 버림
            continue
        m = (lab2 == i).astype(np.uint8) * 255
        m = cv2.GaussianBlur(m, (3, 3), 0)
        rgba = np.dstack([im, m])[y:y + hh, x:x + ww]
        out.append(((y // (h // 3)), x, rgba))
    out.sort(key=lambda t: (t[0], t[1]))
    return [r for _, _, r in out]

def fit(rgba, W, H, margin):
    h, w = rgba.shape[:2]
    s = min((W - 2 * margin) / w, (H - 2 * margin) / h)
    nw, nh = max(2, int(w * s) // 2 * 2), max(2, int(h * s) // 2 * 2)
    small = cv2.resize(rgba, (nw, nh), interpolation=cv2.INTER_AREA)
    can = np.zeros((H, W, 4), np.uint8)
    y0, x0 = (H - nh) // 2, (W - nw) // 2
    can[y0:y0 + nh, x0:x0 + nw] = small
    return can

def main():
    a = sys.argv[1:]
    opt = {}
    for k in ("--pick", "--main", "--count"):
        if k in a:
            i = a.index(k); opt[k] = a[i + 1]; del a[i:i + 2]
    out, grids = a[0], a[1:]
    os.makedirs(out, exist_ok=True)
    allst = [s for g in grids for s in cut(g)]
    print("잘라 낸 스티커", len(allst))
    pick = [int(x) - 1 for x in opt["--pick"].split(",")] if "--pick" in opt else list(range(len(allst)))
    count = int(opt.get("--count", 8))
    sel = [allst[i] for i in pick][:count]
    if len(sel) < count:
        print(f"주의: {count}종이 필요한데 {len(sel)}종뿐 — 그림을 더 만들어야 함")
    files = []
    for n, s in enumerate(sel, 1):
        p = os.path.join(out, f"{n:02d}.png"); cv2.imwrite(p, fit(s, 370, 320, 10)); files.append(p)
    mi = int(opt.get("--main", 1)) - 1
    cv2.imwrite(os.path.join(out, "main.png"), fit(sel[mi], 240, 240, 8)); files.append(os.path.join(out, "main.png"))
    cv2.imwrite(os.path.join(out, "tab.png"), fit(sel[mi], 96, 74, 2)); files.append(os.path.join(out, "tab.png"))
    # 미리보기(어두운 배경 위)
    tiles = [fit(s, 185, 160, 5) for s in sel]
    cols = 4; rows = (len(tiles) + cols - 1) // cols
    prev = np.full((rows * 170 + 10, cols * 195 + 10, 3), (60, 58, 66), np.uint8)
    for i, t in enumerate(tiles):
        r, c = divmod(i, cols); y, x = 10 + r * 170, 10 + c * 195
        al = t[:, :, 3:] / 255.0
        prev[y:y + 160, x:x + 185] = (t[:, :, :3] * al + prev[y:y + 160, x:x + 185] * (1 - al)).astype(np.uint8)
    cv2.imwrite(os.path.join(out, "_preview.jpg"), prev)
    z = os.path.join(out, "line_sticker_pack.zip")
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files: zf.write(f, os.path.basename(f))
    print("완성", z, f"{os.path.getsize(z)/1e6:.1f}MB", len(files), "파일")

if __name__ == "__main__":
    main()
