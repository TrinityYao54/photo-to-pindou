#!/usr/bin/env python3
"""照片 -> 拼豆 v3。

相对 v2 的三处改动，都是为了解决"缩小看太刺眼"：
1. 量化后对色号网格做众数滤波，把孤立杂点并进邻域，形成大色块；
2. 珠子改成熨接后的圆角方块，哑光低对比，不再挖暗孔打高光；
3. 图纸改成四边带行列号的平面格式。
"""

import argparse, json, os
from collections import Counter
import numpy as np
from PIL import Image, ImageOps, ImageDraw, ImageFont, ImageEnhance, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(HERE, "..", "references")

CJK = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
CJK_B = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
FB = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FB_B = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def font(sz, bold=False):
    for p in ([CJK_B, FB_B] if bold else [CJK, FB]):
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, sz)
            except Exception:
                pass
    return ImageFont.load_default()


def srgb_to_lab(rgb):
    rgb = np.asarray(rgb, dtype=np.float64) / 255.0
    lin = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124564, 0.3575761, 0.1804375],
                  [0.2126729, 0.7151522, 0.0721750],
                  [0.0193339, 0.1191920, 0.9503041]])
    xyz = (lin @ m.T) / np.array([0.95047, 1.0, 1.08883])
    eps, kap = 216 / 24389, 24389 / 27
    f = np.where(xyz > eps, np.cbrt(xyz), (kap * xyz + 16) / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]),
                     200 * (f[..., 1] - f[..., 2])], -1)


def hx(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def load_palette(path):
    p = json.load(open(path, encoding="utf-8"))
    cols = [{"id": c.get("id") or c["code"], "name": c.get("name", ""),
             "hex": c["hex"] if "hex" in c else "#%02X%02X%02X" % tuple(c["rgb"])}
            for c in p["colors"]]
    return p.get("name", "色卡"), cols


def prepare(img, grid_size, crop, boost, contrast, smooth):
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        img = Image.alpha_composite(Image.new("RGBA", img.size, (255,) * 4), img)
    img = img.convert("RGB")

    if crop != "none":
        s = min(img.size)
        l = (img.width - s) // 2
        t = {"center": (img.height - s) // 2,
             "top": max(0, int((img.height - s) * 0.2))}[crop]
        img = img.crop((l, t, l + s, t + s))

    if smooth:
        img = img.filter(ImageFilter.MedianFilter(5))
    if contrast != 1.0:
        img = ImageEnhance.Contrast(img).enhance(contrast)
    if boost != 1.0:
        img = ImageEnhance.Color(img).enhance(boost)

    gw, gh = grid_size
    img = img.resize((gw * 12, gh * 12), Image.LANCZOS)
    return img.resize((gw, gh), Image.BOX)


def quantize(small, pal_lab):
    arr = np.asarray(small, dtype=np.float64)
    lab = srgb_to_lab(arr.reshape(-1, 3))
    d = ((lab[:, None, :] - pal_lab[None, :, :]) ** 2).sum(-1)
    return d.argmin(1).reshape(arr.shape[:2])


def limit_colors(idx, pal_lab, n):
    if n <= 0:
        return idx
    uniq = np.unique(idx)
    if len(uniq) <= n:
        return idx
    keep = [k for k, _ in Counter(idx.flatten()).most_common(n)]
    kl = pal_lab[keep]
    out = idx.copy()
    for k in uniq:
        if k not in keep:
            out[idx == k] = keep[int(((pal_lab[k] - kl) ** 2).sum(-1).argmin())]
    return out


def declutter(idx, rounds=1, size=3, isolation=1):
    """只清除孤立杂点，保留成片的小结构。

    这是治"刺眼"的关键。量化后渐变区域会散布大量孤立杂色，
    缩小看就是高频噪点。但不能无差别做众数滤波——眉毛、眼睛
    往往只占 2-3 格，全局众数会把它们一起抹掉。
    所以只替换"周围同色邻居数 <= isolation"的格子：
    真正的杂点会被并进邻域，成片的五官因为彼此相邻而被保住。
    """
    out = idx.copy()
    for _ in range(rounds):
        cur = out.copy()
        same = np.zeros_like(cur)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy == 0 and dx == 0:
                    continue
                same += (np.roll(np.roll(cur, dy, 0), dx, 1) == cur).astype(int)
        padded = np.pad(cur, size // 2, mode="edge")
        windows = np.lib.stride_tricks.sliding_window_view(padded, (size, size))
        mode = np.empty_like(cur)
        for y in range(cur.shape[0]):
            for x in range(cur.shape[1]):
                mode[y, x] = np.bincount(windows[y, x].ravel()).argmax()
        out = np.where(same <= isolation, mode, cur)
    return out


def render_preview(idx, colors, out, cell=40, bg="#FFFFFF", ss=3, seam=0.012):
    """熨接后的拼豆：圆角方块彼此挨紧、哑光、极低内部对比。

    缝隙要小。真实熨过的拼豆是熔成一整片的，缝留宽了会变成
    一格格分离的瓷砖，既不像实物，缩小看还会多出一层网格噪声。
    """
    gh, gw = idx.shape
    pad = int(cell * 0.7)
    width = gw * cell + pad * 2
    height = gh * cell + pad * 2
    im = Image.new("RGB", (width * ss, height * ss), hx(bg))
    d = ImageDraw.Draw(im)
    gap = cell * seam * ss
    rad = cell * 0.24 * ss

    for y in range(gh):
        for x in range(gw):
            c = np.array(hx(colors[idx[y, x]]["hex"]), float)
            x0 = (pad + x * cell) * ss + gap
            y0 = (pad + y * cell) * ss + gap
            x1 = (pad + (x + 1) * cell) * ss - gap
            y1 = (pad + (y + 1) * cell) * ss - gap
            # 先铺满整格的暗色底，圆角缝隙透出的就是本色阴影而不是白底
            d.rectangle([x0, y0, x1, y1], fill=tuple(np.clip(c * 0.80, 0, 255).astype(int)))
            d.rounded_rectangle([x0, y0, x1, y1], radius=rad,
                                fill=tuple(c.astype(int)),
                                outline=tuple(np.clip(c * 0.93, 0, 255).astype(int)),
                                width=max(1, int(cell * ss * 0.035)))
            r = (x1 - x0) * 0.17
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            d.ellipse([cx - r, cy - r, cx + r, cy + r],
                      outline=tuple(np.clip(c * 0.90, 0, 255).astype(int)),
                      width=max(1, int((x1 - x0) * 0.055)))
            d.line([x0 + rad * 0.6, y0 + (y1 - y0) * 0.14,
                    x1 - rad * 0.6, y0 + (y1 - y0) * 0.14],
                   fill=tuple(np.clip(c * 1.06 + 6, 0, 255).astype(int)),
                   width=max(1, int((y1 - y0) * 0.06)))
    im.resize((width, height), Image.LANCZOS).save(out, quality=95)
    return out


def render_chart(idx, colors, out, counts, title, subtitle, cell=26):
    """参考小红书通行款：四边行列号 + 淡格线 + 底部备料清单。"""
    gh, gw = idx.shape
    RULE = 22
    M = 40
    head = 96
    grid_w = gw * cell
    grid_h = gh * cell
    ncol = max(4, min(8, grid_w // 150))
    rows = (len(counts) + ncol - 1) // ncol
    legend_h = rows * 54 + 30
    W = M * 2 + RULE * 2 + grid_w
    H = head + RULE * 2 + grid_h + 34 + legend_h + M

    im = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(im)
    d.text((M, 26), title, fill=(24, 22, 20), font=font(30, True))
    d.text((M, 66), subtitle, fill=(140, 134, 128), font=font(17))

    gx, gy = M + RULE, head + RULE
    fr = font(max(7, int(cell * 0.42)))
    fc = font(max(7, int(cell * 0.36)), True)

    for y in range(gh):
        for x in range(gw):
            col = colors[idx[y, x]]
            rgb = hx(col["hex"])
            x0, y0 = gx + x * cell, gy + y * cell
            d.rectangle([x0, y0, x0 + cell, y0 + cell], fill=rgb)
            lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
            t = col["id"]
            bb = d.textbbox((0, 0), t, font=fc)
            d.text((x0 + (cell - bb[2] + bb[0]) / 2, y0 + (cell - bb[3] + bb[1]) / 2 - 1),
                   t, fill=(30, 30, 30) if lum > 135 else (240, 240, 240), font=fc)

    for i in range(gw + 1):
        w = 2 if i % 10 == 0 else 1
        c = (95, 95, 95) if i % 10 == 0 else (215, 215, 215)
        d.line([gx + i * cell, gy, gx + i * cell, gy + grid_h], fill=c, width=w)
    for i in range(gh + 1):
        w = 2 if i % 10 == 0 else 1
        c = (95, 95, 95) if i % 10 == 0 else (215, 215, 215)
        d.line([gx, gy + i * cell, gx + grid_w, gy + i * cell], fill=c, width=w)

    for i in range(gw):
        s = str(i + 1)
        bb = d.textbbox((0, 0), s, font=fr)
        ox = gx + i * cell + (cell - bb[2] + bb[0]) / 2
        col = (120, 120, 120)
        d.text((ox, gy - RULE + 4), s, fill=col, font=fr)
        d.text((ox, gy + grid_h + 5), s, fill=col, font=fr)
    for i in range(gh):
        s = str(i + 1)
        bb = d.textbbox((0, 0), s, font=fr)
        oy = gy + i * cell + (cell - bb[3] + bb[1]) / 2
        col = (120, 120, 120)
        d.text((gx - RULE + 4, oy), s, fill=col, font=fr)
        d.text((gx + grid_w + 6, oy), s, fill=col, font=fr)

    ly = gy + grid_h + RULE + 26
    cw = (W - M * 2) // ncol
    fl = font(15, True)
    fn = font(14)
    for i, (cid, n) in enumerate(counts):
        col = next(c for c in colors if c["id"] == cid)
        cx, cy = M + (i % ncol) * cw, ly + (i // ncol) * 54
        rgb = hx(col["hex"])
        d.rounded_rectangle([cx, cy, cx + cw - 14, cy + 44], radius=6,
                            fill=rgb, outline=(225, 225, 225))
        lum = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]
        tc = (30, 30, 30) if lum > 135 else (245, 245, 245)
        d.text((cx + 10, cy + 3), cid, fill=tc, font=fl)
        d.text((cx + 10, cy + 22), f"{n} 颗", fill=tc, font=fn)

    im.save(out, quality=95)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("-o", "--outdir", default=".")
    ap.add_argument("-m", "--mode", default="both", choices=["preview", "chart", "both"])
    ap.add_argument(
        "-g", "--grid", default="48",
        help="方图用单个数字；矩形可写 72x48。--crop none + 单数字会自动保留原比例",
    )
    ap.add_argument("-p", "--palette", default=os.path.join(REF, "mard-289.json"))
    ap.add_argument("--crop", default="center", choices=["center", "top", "none"])
    ap.add_argument("--max-colors", type=int, default=16)
    ap.add_argument("--declutter", type=int, default=1, help="众数滤波轮数，0 关闭")
    ap.add_argument("--boost", type=float, default=1.10)
    ap.add_argument("--contrast", type=float, default=1.05)
    ap.add_argument("--no-smooth", action="store_true")
    ap.add_argument("--title", default="拼豆图纸")
    ap.add_argument("--tag", default="")
    a = ap.parse_args()

    pname, colors = load_palette(a.palette)
    pal_lab = srgb_to_lab(np.array([hx(c["hex"]) for c in colors], float))

    source = ImageOps.exif_transpose(Image.open(a.image))
    if "x" in a.grid.lower():
        parts = a.grid.lower().split("x")
        if len(parts) != 2:
            ap.error("--grid 矩形格式应为 宽x高，例如 72x48")
        grid_size = tuple(int(v) for v in parts)
    else:
        n = int(a.grid)
        if a.crop == "none":
            ratio = source.width / source.height
            grid_size = (n, max(1, round(n / ratio))) if ratio >= 1 else (
                max(1, round(n * ratio)), n
            )
        else:
            grid_size = (n, n)
    if min(grid_size) < 4:
        ap.error("网格宽高都必须至少为 4")

    small = prepare(source, grid_size, a.crop, a.boost, a.contrast, not a.no_smooth)
    idx = limit_colors(quantize(small, pal_lab), pal_lab, a.max_colors)
    if a.declutter > 0:
        idx = declutter(idx, a.declutter)
        idx = limit_colors(idx, pal_lab, a.max_colors)
    counts = [(colors[k]["id"], int(n)) for k, n in Counter(idx.flatten()).most_common()]

    os.makedirs(a.outdir, exist_ok=True)
    base = os.path.splitext(os.path.basename(a.image))[0] + (f"_{a.tag}" if a.tag else "")
    gw, gh = grid_size
    sub = f"尺寸 {gw}×{gh}  ·  MARD {len(counts)} 色  ·  {gw * gh} 颗"
    print(f"[{pname}] {sub}")
    if a.mode in ("preview", "both"):
        print(render_preview(idx, colors, os.path.join(a.outdir, f"{base}_预览.png")))
    if a.mode in ("chart", "both"):
        print(render_chart(idx, colors, os.path.join(a.outdir, f"{base}_图纸.png"),
                           counts, a.title, sub))


if __name__ == "__main__":
    main()
