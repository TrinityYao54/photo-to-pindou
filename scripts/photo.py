#!/usr/bin/env python3
"""把拼豆渲染成"我在家拼完了随手拍一张"的实物照。

让人相信这是实物的，按重要性排是这几层：
1. 不规则轮廓——真实作品是抠出来熨的，不是满幅方块；
2. 落影——有厚度的东西压在背景上必然有软影；
3. 统一光向——单一光源，整片有明暗渐变，不是每颗豆高光都一样；
4. 相机感——轻微旋转、背景虚化、暗角、颗粒；
5. 背景材质——最容易做，但前四层不做的话换什么背景都假。
"""

import argparse, json, os
from collections import Counter
import numpy as np
from scipy import ndimage
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance, ImageChops

HERE = os.path.dirname(os.path.abspath(__file__))
REF = os.path.join(HERE, "..", "references")


# ---------- 色彩 ----------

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
    return [{"id": c.get("id") or c["code"],
             "hex": c["hex"] if "hex" in c else "#%02X%02X%02X" % tuple(c["rgb"])}
            for c in p["colors"]]


# ---------- 网格 ----------

def to_grid(rgba, grid):
    """降采样到格子，同时得到每格的颜色和"这格有没有豆"。"""
    rgb = rgba.convert("RGB").resize((grid * 12,) * 2, Image.LANCZOS).resize((grid,) * 2, Image.BOX)
    a = rgba.split()[-1].resize((grid * 12,) * 2, Image.LANCZOS).resize((grid,) * 2, Image.BOX)
    return np.asarray(rgb, float), np.asarray(a) > 128


def quantize(arr, pal_lab):
    g = arr.shape[0]
    lab = srgb_to_lab(arr.reshape(-1, 3))
    d = ((lab[:, None, :] - pal_lab[None, :, :]) ** 2).sum(-1)
    return d.argmin(1).reshape(g, g)


def limit_colors(idx, mask, pal_lab, n):
    if n <= 0:
        return idx
    vals = idx[mask]
    uniq = np.unique(vals)
    if len(uniq) <= n:
        return idx
    keep = [k for k, _ in Counter(vals.tolist()).most_common(n)]
    kl = pal_lab[keep]
    out = idx.copy()
    for k in uniq:
        if k not in keep:
            out[idx == k] = keep[int(((pal_lab[k] - kl) ** 2).sum(-1).argmin())]
    return out


def declutter(idx, mask, rounds=1):
    out = idx.copy()
    for _ in range(rounds):
        cur = out.copy()
        same = np.zeros_like(cur)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                if dy or dx:
                    same += (np.roll(np.roll(cur, dy, 0), dx, 1) == cur).astype(int)
        mode = ndimage.generic_filter(
            cur, lambda v: Counter(v.astype(int)).most_common(1)[0][0],
            size=3, mode="nearest").astype(int)
        out = np.where((same <= 1) & mask, mode, cur)
    return out


def clean_mask(mask, min_px=6):
    """去掉抠图残留碎块并填洞，但保护单格腿、尾巴和连接桥。"""
    lab, n = ndimage.label(mask)
    if n:
        sizes = ndimage.sum(mask, lab, range(1, n + 1))
        keep = np.isin(lab, np.argsort(sizes)[::-1][:1] + 1)
        mask = keep
    mask = ndimage.binary_fill_holes(mask)
    # 不做整体腐蚀：在 32–48 格图里腐蚀一格会切断细腿、尾巴和挂点。
    return mask


# ---------- 渲染单片拼豆（带 alpha） ----------

def render_piece(idx, mask, colors, cell=30, ss=4, light=(-0.6, -0.8), seed=7):
    """输出 RGBA。只画 mask 为真的格子，所以轮廓是不规则的。"""
    g = idx.shape[0]
    W = g * cell * ss
    im = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    rad = cell * 0.26 * ss
    lx, ly = light
    rng = np.random.default_rng(seed)
    SEAM = np.array([58.0, 54.0, 50.0])   # 缝里看到的是板子和阴影，不随豆色变

    for y in range(g):
        for x in range(g):
            if not mask[y, x]:
                continue
            c = np.array(hx(colors[idx[y, x]]["hex"]), float)
            x0, y0 = x * cell * ss, y * cell * ss
            x1, y1 = x0 + cell * ss, y0 + cell * ss
            s = cell * ss

            # 缝底：统一的中性暗色。真实照片里缝隙看到的是拼豆板和阴影，
            # 不是"本色的暗版"——按本色变暗会让整片像印刷网点。
            seam = SEAM * 0.45 + c * 0.55
            d.rectangle([x0, y0, x1, y1], fill=tuple(seam.astype(int)) + (255,))

            # 每颗豆的熨化程度不一样：大小、孔径、明暗都抖一点，
            # 否则整片规整得像工业印刷，一眼假。
            j = rng.normal(0, 1, 4)
            c = np.clip(c * (1 + j[3] * 0.035), 0, 255)
            inset = s * (0.012 + abs(j[0]) * 0.012)
            d.ellipse([x0 + inset, y0 + inset, x1 - inset, y1 - inset],
                      fill=tuple(c.astype(int)) + (255,))

            # 背光侧的暗边，给出厚度
            d.arc([x0 + inset, y0 + inset, x1 - inset, y1 - inset],
                  int(np.degrees(np.arctan2(-ly, -lx))) - 100,
                  int(np.degrees(np.arctan2(-ly, -lx))) + 100,
                  fill=tuple(np.clip(c * 0.80, 0, 255).astype(int)) + (255,),
                  width=max(1, int(s * 0.055)))

            # 中心孔：孔壁背光侧暗、受光侧亮
            r = s * (0.19 + j[1] * 0.030)
            if rng.random() < 0.10:      # 偶尔有熨过头、孔糊住的
                r *= 0.45
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            d.ellipse([cx - r, cy - r, cx + r, cy + r],
                      fill=tuple(np.clip(c * 0.62, 0, 255).astype(int)) + (255,))
            d.arc([cx - r, cy - r, cx + r, cy + r],
                  int(np.degrees(np.arctan2(ly, lx))) - 90,
                  int(np.degrees(np.arctan2(ly, lx))) + 90,
                  fill=tuple(np.clip(c * 1.30 + 18, 0, 255).astype(int)) + (255,),
                  width=max(1, int(s * 0.06)))

            # 塑料高光：位置跟随全局光向，整片方向一致
            hr = s * 0.15
            hxp, hyp = cx + lx * s * 0.24, cy + ly * s * 0.24
            d.ellipse([hxp - hr, hyp - hr * 0.68, hxp + hr, hyp + hr * 0.68],
                      fill=tuple(np.clip(c * 1.34 + 40, 0, 255).astype(int)) + (225,))

    im = im.resize((g * cell, g * cell), Image.LANCZOS)

    # 侧壁：把整片压暗后沿背光方向偏移垫在底下，边缘就露出 5mm 的厚度
    depth = max(2, int(cell * 0.30))
    side = Image.fromarray(
        np.concatenate([np.clip(np.asarray(im, float)[..., :3] * 0.58, 0, 255),
                        np.asarray(im, float)[..., 3:]], -1).astype(np.uint8), "RGBA")
    base = Image.new("RGBA", (im.width + depth, im.height + depth), (0, 0, 0, 0))
    for k in range(depth, 0, -1):
        base.alpha_composite(side, (int(-lx * k), int(-ly * k)))
    base.alpha_composite(im, (0, 0))
    im = base

    # 全局光照渐变：单一光源，靠近光的一侧整体偏亮
    gy, gx = np.mgrid[0:im.height, 0:im.width]
    ramp = 1.0 - (lx * (gx / im.width - .5) + ly * (gy / im.height - .5)) * 0.30
    ramp = np.clip(ramp, 0.82, 1.16)[..., None]
    arr = np.asarray(im, float)
    arr[..., :3] = np.clip(arr[..., :3] * ramp, 0, 255)
    return Image.fromarray(arr.astype(np.uint8), "RGBA")


# ---------- 背景 ----------

LIGHT = (-0.6, -0.8)


def backdrop(kind, size, rng):
    W, H = size
    n = rng.normal(0, 1, (H // 4, W // 4))

    if kind == "felt":       # 烫拼豆的纹理布
        base, amp, blur = (206, 198, 186), 11, 1.1
    elif kind == "wall":     # 干净的素墙
        base, amp, blur = (218, 214, 208), 5, 3.0
    elif kind == "wood":     # 木桌
        base, amp, blur = (139, 112, 92), 12, 1.2
    elif kind == "paper":    # 米色卡纸
        base, amp, blur = (238, 231, 216), 7, 2.0
    elif kind == "fridge":   # 冰箱门：拉丝不锈钢，竖直面
        base, amp, blur = (205, 208, 210), 4, 0.6
    else:                    # linen 亚麻
        base, amp, blur = (222, 216, 204), 10, 1.4

    # 多尺度：大块的明暗不均 + 中频肌理 + 细颗粒。
    # 单一频率的高斯噪声太均匀，一看就是程序生成的。
    blob = ndimage.gaussian_filter(rng.normal(0, 1, (H // 16, W // 16)), 1.5)
    blob = np.asarray(Image.fromarray(blob.astype(np.float32)).resize((W, H), Image.BICUBIC))
    tex = Image.fromarray(np.clip(128 + n * amp, 0, 255).astype(np.uint8)).resize((W, H), Image.BICUBIC)
    tex = tex.filter(ImageFilter.GaussianBlur(blur))
    t = np.asarray(tex, float)[..., None] / 128.0
    arr = np.clip(np.array(base, float) * t * (1 + blob[..., None] * 0.06), 0, 255)

    if kind == "fridge":     # 拉丝：极细的竖向纹理
        br = rng.normal(0, 1, (H, W))
        br = ndimage.gaussian_filter(br, (0.4, 6.0))
        arr = np.clip(arr + br[..., None] * 14, 0, 255)
        arr = np.clip(arr * (1 + 0.10 * np.cos(np.mgrid[0:H, 0:W][1] / W * np.pi))[..., None], 0, 255)
    if kind == "felt":       # 毛毡：细密短纤维，各向同性但高频
        fib = rng.normal(0, 1, (H, W))
        fib = ndimage.gaussian_filter(fib, (0.6, 1.8)) + ndimage.gaussian_filter(fib, (1.8, 0.6))
        arr = np.clip(arr + fib[..., None] * 9, 0, 255)
    if kind == "wood":       # 木纹：横向拉长的条纹
        streak = rng.normal(0, 1, (H, 1))
        streak = ndimage.gaussian_filter1d(streak[:, 0], 3)[:, None, None]
        arr = np.clip(arr * (1 + streak * 0.06), 0, 255)
    if kind == "linen":      # 织物：双向细网
        yy, xx = np.mgrid[0:H, 0:W]
        weave = (np.sin(xx * 1.6) + np.sin(yy * 1.6)) * 1.6
        arr = np.clip(arr + weave[..., None], 0, 255)

    # 光照渐变 + 色温：靠近光源一侧亮而偏暖，远端暗而偏冷
    yy, xx = np.mgrid[0:H, 0:W]
    ramp = 1.0 - (LIGHT[0] * (xx / W - .5) + LIGHT[1] * (yy / H - .5)) * 0.34
    warm = np.stack([ramp * 1.020, ramp * 1.0, ramp * 0.972], -1)
    arr = np.clip(arr * warm, 0, 255)
    return Image.fromarray(arr.astype(np.uint8), "RGB")



def environment(base_kind, size, rng, layout="corner_br", second="wall"):
    """让画面边角露出另一个平面——垫子的边、桌沿、后面的墙。

    参考真实的随手拍：最像"顺手拍的"那几张，靠的不是背景材质多逼真，
    而是构图里露出了环境。满幅单一材质反而假，因为现实中很难拍到。
    """
    bg = backdrop(base_kind, size, rng).convert("RGB")
    if layout == "none":
        return bg
    W, H = size
    other = backdrop(second, size, rng).convert("RGB")

    mask = Image.new("L", size, 0)
    d = ImageDraw.Draw(mask)
    t = rng.uniform(-0.03, 0.03)          # 边界不会绝对水平/垂直
    if layout == "corner_br":             # 右下角露出下一层
        cut = rng.uniform(0.80, 0.88)
        d.polygon([(W * cut, H), (W, H), (W, H * (cut - 0.06))], fill=255)
    elif layout == "edge_right":
        x = W * rng.uniform(0.82, 0.90)
        d.polygon([(x, 0), (W, 0), (W, H), (x + W * t, H)], fill=255)
    elif layout == "edge_bottom":
        y = H * rng.uniform(0.84, 0.91)
        d.polygon([(0, y), (W, y + H * t), (W, H), (0, H)], fill=255)
    else:                                 # diagonal
        d.polygon([(W * 0.62, 0), (W, 0), (W, H), (W * 0.88, H)], fill=255)

    soft = mask.filter(ImageFilter.GaussianBlur(1.4))
    bg = Image.composite(other, bg, soft)

    # 交界不是一条均匀黑线。上层平面有厚度：受光一侧的切边发亮，
    # 背光一侧在下层平面上投出一条渐隐的影。做成不对称才像材质交界。
    m = np.asarray(soft, float) / 255.0
    grow = np.asarray(soft.filter(ImageFilter.GaussianBlur(size[0] * 0.010)), float) / 255.0
    band_low = np.clip(grow - m, 0, 1)      # 落在下层平面上的影
    band_up = np.clip(m - grow, 0, 1)       # 上层平面被切开的亮边
    a = np.asarray(bg, float)
    a *= (1 - band_low[..., None] * 0.42)
    a = np.clip(a + band_up[..., None] * 26, 0, 255)
    return Image.fromarray(a.astype(np.uint8), "RGB")


def depth_blur(im, center, rng, near=0.6, far=4.5):
    """浅景深：离主体越远越糊，而不是整张背景均匀模糊。"""
    W, H = im.size
    a = im.filter(ImageFilter.GaussianBlur(near))
    b = im.filter(ImageFilter.GaussianBlur(far))
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.sqrt(((xx - center[0]) / W) ** 2 + ((yy - center[1]) / H) ** 2)
    w = np.clip((r - 0.18) / 0.45, 0, 1)[..., None]
    return Image.fromarray((np.asarray(a, float) * (1 - w) +
                            np.asarray(b, float) * w).astype(np.uint8), "RGB")



# ---------- 透视 ----------

def _coeffs(src, dst):
    A = []
    for (x, y), (u, v) in zip(dst, src):
        A.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        A.append([0, 0, 0, x, y, 1, -v * x, -v * y])
    A = np.array(A, float)
    B = np.array(src, float).reshape(8)
    return np.linalg.solve(A, B)


def perspective(im, amount=0.26, squash=0.80, near="bottom"):
    """45 度俯拍：上窄下宽 + 纵向压缩。

    斜角比垂直俯拍更像随手拍——垂直俯拍反而需要刻意把手机端平。
    """
    W, H = im.size
    nW, nH = W, int(H * squash)
    src = [(0, 0), (W, 0), (W, H), (0, H)]
    if near == "bottom":      # 平躺面：远端（上）窄、近端（下）宽
        dst = [(0, 0), (W, 0), (W - W * amount / 2, nH), (W * amount / 2, nH)]
    else:
        dst = [(W * amount / 2, 0), (W - W * amount / 2, 0), (W, nH), (0, nH)]
    return im.transform((nW, nH), Image.PERSPECTIVE, _coeffs(src, dst),
                        Image.BICUBIC, fillcolor=(0, 0, 0, 0))


# ---------- 拼豆板 ----------

def pegboard(cells, cell, rng, tone=(236, 236, 233)):
    """半透明白色拼豆板：钉柱阵列 + 每 10 格一道虚线。

    板子是规则网格，程序画得出来，而且"刚从板上取下来"这个场景
    本身就非常合理，是几个预设里最能讲故事的一个。
    """
    W = cells * cell
    im = Image.new("RGBA", (W, W), tuple(tone) + (255,))
    d = ImageDraw.Draw(im)
    r = cell * 0.30
    for y in range(cells):
        for x in range(cells):
            cx, cy = (x + .5) * cell, (y + .5) * cell
            d.ellipse([cx - r, cy - r, cx + r, cy + r],
                      fill=(233, 233, 230, 255))
            d.arc([cx - r, cy - r, cx + r, cy + r], 190, 350,
                  fill=(252, 252, 250, 255), width=max(1, int(cell * 0.07)))
    for i in range(0, cells + 1, 10):     # 每 10 格的定位虚线
        for t in range(0, W, int(cell * 1.6)):
            d.line([i * cell, t, i * cell, t + cell], fill=(176, 176, 172, 255), width=2)
            d.line([t, i * cell, t + cell, i * cell], fill=(176, 176, 172, 255), width=2)
    n = rng.normal(0, 3, (W // 8, W // 8))
    n = np.asarray(Image.fromarray(n.astype(np.float32)).resize((W, W), Image.BICUBIC))
    a = np.asarray(im, float)
    a[..., :3] = np.clip(a[..., :3] + n[..., None], 0, 255)
    return Image.fromarray(a.astype(np.uint8), "RGBA")



def flat_chart(idx, mask, colors, px=6):
    """平面像素图：iPad 屏幕上显示的那张图纸。"""
    g = idx.shape[0]
    im = Image.new("RGB", (g * px, g * px), (255, 255, 255))
    d = ImageDraw.Draw(im)
    for y in range(g):
        for x in range(g):
            if mask[y, x]:
                d.rectangle([x * px, y * px, (x + 1) * px, (y + 1) * px],
                            fill=hx(colors[idx[y, x]]["hex"]))
    for i in range(0, g + 1, 5):
        c = (150, 150, 150) if i % 10 == 0 else (222, 222, 222)
        d.line([i * px, 0, i * px, g * px], fill=c)
        d.line([0, i * px, g * px, i * px], fill=c)
    return im


def tablet(screen, width, rng, home="right"):
    """把图纸装进一块横放的平板。

    要让人认出这是平板而不是白板或纸，靠几个标志物：
    屏幕四周背光压暗、深色屏幕边、底下露出支架，
    以及——摄像头和 Home 键在**短边**上。
    平板竖持时它们在上下，那么横放时就在左右两侧，宽边框也跟着转到左右。
    早期版本把竖屏布局硬套在横屏上（摄像头在顶、Home 在底），一眼是假的。
    """
    endb = int(width * 0.075)          # 短边（横放后在左右）的宽边框
    sideb = int(width * 0.032)         # 长边（横放后在上下）的窄边框
    sw = width - endb * 2
    sh = int(sw * 0.74)
    H = sh + sideb * 2
    im = Image.new("RGBA", (width, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, width, H], radius=int(width * 0.042),
                        fill=(243, 241, 237, 255), outline=(206, 202, 196, 255), width=2)

    sc = screen.resize((sw, sh), Image.LANCZOS).convert("RGB")
    a = np.asarray(sc, float)
    yy, xx = np.mgrid[0:sh, 0:sw]      # 背光：屏幕四周略暗，中间亮
    r = np.maximum(np.abs(xx / sw - .5), np.abs(yy / sh - .5)) * 2
    a *= np.clip(1.02 - np.clip(r - 0.72, 0, 1) * 0.35, 0, 1.05)[..., None]
    sc = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB").convert("RGBA")

    d.rectangle([endb - 2, sideb - 2, endb + sw + 2, sideb + sh + 2], fill=(24, 24, 26, 255))
    im.paste(sc, (endb, sideb), sc)

    gl = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    ImageDraw.Draw(gl).polygon([(0, sh * 0.62), (sw * 0.42, 0), (sw * 0.70, 0), (0, sh)],
                               fill=(255, 255, 255, 30))
    gl = gl.filter(ImageFilter.GaussianBlur(sw * 0.045))
    im.paste(Image.alpha_composite(im.crop((endb, sideb, endb + sw, sideb + sh)), gl),
             (endb, sideb))

    cy = H // 2
    hx_ = width - endb // 2 if home == "right" else endb // 2      # Home 键在一侧短边
    cx_ = endb // 2 if home == "right" else width - endb // 2      # 摄像头在对侧
    hr = int(width * 0.024)
    d.ellipse([hx_ - hr, cy - hr, hx_ + hr, cy + hr],
              outline=(204, 200, 194, 255), width=max(2, int(width * 0.0035)))
    cr = max(2, int(width * 0.0055))
    d.ellipse([cx_ - cr, cy - cr, cx_ + cr, cy + cr], fill=(58, 58, 62, 255))

    out = Image.new("RGBA", (width, H + int(width * 0.05)), (0, 0, 0, 0))
    sd = ImageDraw.Draw(out)           # 底部支架，说明它是立着的
    sw2 = int(width * 0.30)
    cxm = width // 2
    sd.rounded_rectangle([cxm - sw2 // 2, H - int(width * 0.01),
                          cxm + sw2 // 2, H + int(width * 0.042)],
                         radius=int(width * 0.012), fill=(214, 210, 204, 255))
    out.alpha_composite(im, (0, 0))
    return out


def glitter(piece, amount=0.16, seed=7):
    """闪粉豆：亮点密度跟明度走，深色豆上的闪粉更显眼。"""
    rng = np.random.default_rng(seed)
    a = np.asarray(piece).copy()
    h, w = a.shape[:2]
    alpha = a[..., 3] > 200
    lum = a[..., :3].mean(-1)
    n = int(h * w * amount * 0.006)
    ys = rng.integers(0, h, n)
    xs = rng.integers(0, w, n)
    ok = alpha[ys, xs]
    ys, xs = ys[ok], xs[ok]
    for y, x in zip(ys, xs):
        b = 235 + rng.integers(0, 20)
        r = 1 if rng.random() < 0.75 else 2
        y0, y1 = max(0, y - r), min(h, y + r + 1)
        x0, x1 = max(0, x - r), min(w, x + r + 1)
        blend = 0.45 if lum[y, x] > 150 else 0.70
        a[y0:y1, x0:x1, :3] = np.clip(
            a[y0:y1, x0:x1, :3] * (1 - blend) + b * blend, 0, 255).astype(np.uint8)
    return Image.fromarray(a, "RGBA")


def companion_magnets(size, colors, rng, cell=9):
    """冰箱上另外几块拼豆磁贴。

    让人认出"这是拼豆冰箱贴"的不是能效标签，是旁边那一堆别的拼豆作品。
    这些陪衬用同一个珠体渲染器画，质感天然和主体一致——
    比另画一个假的贴纸稳得多。
    """
    shapes = {
        "heart": ["..XX..XX..", ".XXXXXXXX.", "XXXXXXXXXX", "XXXXXXXXXX",
                  ".XXXXXXXX.", "..XXXXXX..", "...XXXX...", "....XX...."],
        "star":  ["....XX....", "....XX....", "XXXXXXXXXX", ".XXXXXXXX.",
                  "..XXXXXX..", ".XXX..XXX.", "XX......XX"],
        "cloud": ["...XXXX...", ".XXXXXXXX.", "XXXXXXXXXX", "XXXXXXXXXX", ".XXXXXXXX."],
    }
    out = []
    for name, rows in shapes.items():
        h, w = len(rows), len(rows[0])
        mask = np.array([[c == "X" for c in r] for r in rows])
        k = int(rng.integers(0, len(colors)))
        idx = np.full((h, w), k, dtype=int)
        # 随机挑两三个相近色做点变化，别整块死板
        for _ in range(int(mask.sum() * 0.25)):
            y, x = int(rng.integers(0, h)), int(rng.integers(0, w))
            idx[y, x] = max(0, min(len(colors) - 1, k + int(rng.integers(-3, 4))))
        g = max(h, w)
        sq = np.zeros((g, g), dtype=int)
        sm = np.zeros((g, g), dtype=bool)
        sq[:h, :w] = idx
        sm[:h, :w] = mask
        out.append(render_piece(sq, sm, colors, cell=cell, seed=int(rng.integers(0, 999))))
    return out


def fridge_door(size, rng):
    """冰箱门：深灰磨砂面板 + 门缝。

    早期版本靠画一张能效标签来说明"这是冰箱"，但那个尺寸下
    真实标签只是一片带细字的白蓝色块，我画成五根粗色条，反而更假。
    改成靠门缝 + 旁边的其他拼豆磁贴来交代场景。
    """
    W, H = size
    n = ndimage.gaussian_filter(rng.normal(0, 1, (H, W)), 1.2)
    arr = np.clip(np.array([86, 86, 88], float) * (1 + n[..., None] * 0.06), 0, 255)
    im = Image.fromarray(arr.astype(np.uint8), "RGB")
    d = ImageDraw.Draw(im)
    gx = int(W * rng.uniform(0.05, 0.09))
    d.rectangle([gx - int(W * 0.012), 0, gx, H], fill=(26, 26, 28))
    d.line([gx + 2, 0, gx + 2, H], fill=(126, 126, 128), width=2)
    return im


# ---------- 按配色选场景 ----------

def piece_stats(idx, mask, colors):
    """主体的平均明度与主色相，用来决定背景。"""
    ids = idx[mask]
    cnt = Counter(ids.tolist())
    rgb = np.array([hx(colors[k]["hex"]) for k in cnt], float)
    w = np.array([cnt[k] for k in cnt], float)
    w /= w.sum()
    lab = srgb_to_lab(rgb)
    mean = (lab * w[:, None]).sum(0)
    L, a, b = mean
    return {"L": L, "C": float(np.hypot(a, b)),
            "hue": float(np.degrees(np.arctan2(b, a)) % 360)}


def auto_scene(stats, scenes):
    """明度要拉开但别过头，色相要避开主体，并微微偏补色。

    主体和背景明度太近会糊成一片，差太多又刺眼；
    色相撞车时主体会陷进背景，所以同色系直接扣分。
    """
    best, bs = None, 1e9
    for name, sc in scenes.items():
        lab = srgb_to_lab(np.array([sc["tone"]], float))[0]
        dL = abs(stats["L"] - lab[0])
        hue = np.degrees(np.arctan2(lab[2], lab[1])) % 360
        dh = min(abs(stats["hue"] - hue), 360 - abs(stats["hue"] - hue))
        chroma = float(np.hypot(lab[1], lab[2]))
        score = abs(dL - 34) * 1.0                     # 明度差落在 34 附近最好
        if dh < 40 and chroma > 12:
            score += (40 - dh) * 0.8                   # 同色系且背景有彩度 -> 主体会陷进去
        score += max(0, chroma - 26) * 0.6             # 背景太艳会抢主体
        if score < bs:
            best, bs = name, score
    return best


# ---------- 相机 ----------

def vignette(im, strength=0.16):
    W, H = im.size
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
    v = np.clip(1 - strength * np.clip(r - 0.45, 0, None) ** 1.6 * 2.2, 0, 1)[..., None]
    return Image.fromarray((np.asarray(im, float) * v).astype(np.uint8), im.mode)


def grain(im, amount=3.2, rng=None):
    rng = rng or np.random.default_rng()
    a = np.asarray(im, float)
    a[..., :3] = np.clip(a[..., :3] + rng.normal(0, amount, a.shape[:2])[..., None], 0, 255)
    return Image.fromarray(a.astype(np.uint8), im.mode)


def compose(piece, bg_kind, out, scale=0.62, angle=-4.0, light=(-0.6, -0.8),
            seed=7, size=1400, layout="corner_br", second="wall",
            board=None, persp=0.0, pad=None):
    rng = np.random.default_rng(seed)
    if bg_kind == "fridge":
        bg = fridge_door((size, size), rng)
    else:
        bg = environment(bg_kind, (size, size), rng, layout, second)
    bg = depth_blur(bg, (size * 0.5, size * 0.52), rng)
    bg = vignette(bg)

    # 拼豆板场景：先把作品贴在板上，再整体做透视——
    # 板和作品共享同一个透视，才会像"放在板上拍的"，而不是两张图叠着。
    if board is not None:
        plate = board.copy()
        bx = (plate.width - piece.width) // 2
        by = (plate.height - piece.height) // 2
        psh = Image.new("RGBA", plate.size, (0, 0, 0, 0))
        sm = Image.new("RGBA", piece.size, (30, 28, 24, 120))
        sm.putalpha(ImageChops.multiply(piece.split()[-1], Image.new("L", piece.size, 120)))
        psh.paste(sm, (bx + 4, by + 6), sm)
        plate = Image.alpha_composite(plate, psh.filter(ImageFilter.GaussianBlur(5)))
        plate.paste(piece, (bx, by), piece)
        piece = plate

    if persp > 0:
        piece = perspective(piece, persp)

    # 轻微旋转——没人能把东西摆得绝对水平
    p = piece.rotate(angle, resample=Image.BICUBIC, expand=True)

    px = (size - p.width) // 2
    py = (size - p.height) // 2 + int(size * 0.01)
    if pad is not None:            # 板子下移，把画面上部让给平板，避免互相遮挡
        py += int(size * 0.13)
        px -= int(size * 0.05)

    # 落影：alpha 模糊后按光向偏移
    alpha = p.split()[-1]
    sh = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    shadow = Image.new("RGBA", p.size, (28, 24, 20, 150))
    shadow.putalpha(ImageChops.multiply(alpha, Image.new("L", p.size, 150)))
    ox, oy = int(-light[0] * size * 0.016), int(-light[1] * size * 0.016)
    sh.paste(shadow, (px + ox, py + oy), shadow)
    sh = sh.filter(ImageFilter.GaussianBlur(size * 0.011))
    bg = Image.alpha_composite(bg.convert("RGBA"), sh)

    if pad is not None:                      # 后方立着显示图纸的平板
        tw = int(size * 0.34)
        tb = tablet(pad, tw, rng)
        tb = tb.rotate(rng.uniform(-2, 2), resample=Image.BICUBIC, expand=True)
        tx, ty = int(size * 0.60), int(size * 0.05)
        tsh = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        tsh.paste(tb, (tx + 6, ty + 10), tb)
        bg = Image.alpha_composite(bg.convert("RGBA"),
                                   tsh.filter(ImageFilter.GaussianBlur(size * 0.008)))
        bg.paste(tb, (tx, ty), tb)

    bg.paste(p, (px, py), p)
    im = bg.convert("RGB")
    im = ImageEnhance.Color(im).enhance(1.12)
    im = ImageEnhance.Contrast(im).enhance(1.05)
    im = grain(im, 2.2, rng)
    im.save(out, quality=94)
    return out



# 主体类别 -> 优先场景。判断主体是什么需要看图，确定性代码做不到，
# 所以由调用方（能看见原图的 Claude）通过 --subject 传进来。
SUBJECT_PREF = {
    "food":      ["held_front", "fridge"],      # 食物类捧着拍最贴题，其次贴冰箱
    "character": ["held_front", "felt_flat"],
    "animal":    ["held_front", "felt_flat"],
    "keychain":  ["bag_charm", "desk_wood"],
    "object":    ["held_front", "desk_wood"],
    "any":       ["held_front", "felt_flat"],  # 默认正面平拍：画面里没有任何有"标准长相"的物件
}

SCENES = {
    "felt_flat":   {"surface": "felt",   "second": "wall",  "layout": "edge_bottom",
                    "angle": -3.5, "scale": 0.60, "tone": (206, 198, 186), "persp": 0.0},
    "held_front":  {"surface": "wall",   "second": "paper", "layout": "none",
                    "angle": -2.0, "scale": 0.62, "tone": (214, 206, 196), "persp": 0.0},
    "bag_charm":   {"surface": "wall",   "second": "paper", "layout": "none",
                    "angle": -4.0, "scale": 0.40, "tone": (182, 162, 128), "persp": 0.0},
    "fridge":      {"surface": "fridge", "second": "wall",  "layout": "none",
                    "angle": -2.0, "scale": 0.44, "tone": (86, 86, 88), "persp": 0.0},
    "wall_hang":   {"surface": "wall",   "second": "paper", "layout": "corner_br",
                    "angle": -1.5, "scale": 0.52, "tone": (218, 214, 208), "persp": 0.0},
    "desk_wood":   {"surface": "wood",   "second": "paper", "layout": "edge_bottom",
                    "angle": -4.0, "scale": 0.58, "tone": (139, 112, 92),  "persp": 0.0},
}



def desk_scene(piece, board, pad, out, size, rng, angle=-2.0):
    """桌面场景：iPad 竖立在后，拼豆板平躺在前。

    参考真实拍摄：相机低角度横看桌面。
    iPad 是竖直平面且正对镜头，所以几乎不变形、而且很大，占上半部；
    拼豆板是水平面，强烈近大远小、纵向压缩，占下半部；
    两者上下相接、共享同一条中心线。
    早期版本把 iPad 做成小块浮在角落且不带透视，等于两个物体各在一个空间里。
    """
    # 桌面：越往上越远，压暗并加大模糊，制造纵深
    bg = backdrop("wood", (size, size), rng).convert("RGB")
    yy = np.mgrid[0:size, 0:size][0] / size
    a = np.asarray(bg, float) * (0.62 + 0.38 * yy)[..., None]
    bg = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8), "RGB")
    far = bg.filter(ImageFilter.GaussianBlur(size * 0.010))
    near = bg.filter(ImageFilter.GaussianBlur(size * 0.002))
    w = np.clip(1.6 - yy * 2.0, 0, 1)[..., None]
    bg = Image.fromarray((np.asarray(far, float) * w +
                          np.asarray(near, float) * (1 - w)).astype(np.uint8), "RGB").convert("RGBA")

    # --- iPad：竖直面，只给极轻微的透视 ---
    tw = int(size * 0.56)
    tb = tablet(pad, tw, rng)
    tb = perspective(tb, 0.035, 0.99)
    tb = tb.rotate(rng.uniform(-1.2, 1.2), resample=Image.BICUBIC, expand=True)
    tx = (size - tb.width) // 2 + int(size * 0.02)
    ty = int(size * 0.04)
    sh = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    sh.paste(tb, (tx + 4, ty + 12), tb)
    bg = Image.alpha_composite(bg, sh.filter(ImageFilter.GaussianBlur(size * 0.012)))
    bg.alpha_composite(tb, (tx, ty))

    # --- 拼豆板：水平面，强透视 + 纵向压缩，顶边紧贴 iPad 底部 ---
    plate = board.copy()
    bx = (plate.width - piece.width) // 2
    by = (plate.height - piece.height) // 2
    psh = Image.new("RGBA", plate.size, (0, 0, 0, 0))
    sm = Image.new("RGBA", piece.size, (0, 0, 0, 0))
    sm.putalpha(ImageChops.multiply(piece.split()[-1], Image.new("L", piece.size, 120)))
    psh.paste(sm, (bx + 5, by + 8), sm)
    plate = Image.alpha_composite(plate, psh.filter(ImageFilter.GaussianBlur(6)))
    plate.paste(piece, (bx, by), piece)

    # 平躺面要压得够扁。透视梯形只提供"远端窄"，真正让人读成水平面的是
    # 纵向压缩——纵深被压掉一半以上，才不会被看成立起来的板。
    plate = perspective(plate, 0.24, 0.46)

    # 近端的侧面厚度：平躺的板子看得见前沿那一条，立着的看不见。
    th = max(3, int(plate.width * 0.016))
    slab = Image.new("RGBA", (plate.width, plate.height + th), (0, 0, 0, 0))
    edge = Image.fromarray(
        np.concatenate([np.clip(np.asarray(plate, float)[..., :3] * 0.72, 0, 255),
                        np.asarray(plate, float)[..., 3:]], -1).astype(np.uint8), "RGBA")
    for k in range(th, 0, -1):
        slab.alpha_composite(edge, (0, k))
    slab.alpha_composite(plate, (0, 0))
    plate = slab

    pw = int(size * 0.80)
    plate = plate.resize((pw, int(pw * plate.height / plate.width)), Image.LANCZOS)
    plate = plate.rotate(angle, resample=Image.BICUBIC, expand=True)
    ppx = (size - plate.width) // 2
    # 下缘必须留出桌面。板子一路顶到画面底边，看起来就是一堵墙。
    ppy = size - plate.height - int(size * 0.07)

    # 接触影：平躺物体的影子紧贴自身，不是大幅偏移的投影
    bsh = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    bs = Image.new("RGBA", plate.size, (0, 0, 0, 0))
    bs.putalpha(ImageChops.multiply(plate.split()[-1], Image.new("L", plate.size, 130)))
    bsh.paste(bs, (ppx + 3, ppy + 6), bs)
    bg = Image.alpha_composite(bg, bsh.filter(ImageFilter.GaussianBlur(size * 0.006)))
    bg.alpha_composite(plate, (ppx, ppy))

    im = vignette(bg.convert("RGB"))
    im = ImageEnhance.Color(im).enhance(1.10)
    im = grain(im, 2.4, rng)
    im.save(out, quality=94)
    return out



def room_bg(size, rng):
    """室内背景：墙 + 一侧的窗光。举拍时人离墙有距离，所以虚化很重。"""
    W = H = size
    n = ndimage.gaussian_filter(rng.normal(0, 1, (H // 6, W // 6)), 1.2)
    n = np.asarray(Image.fromarray(n.astype(np.float32)).resize((W, H), Image.BICUBIC))
    yy, xx = np.mgrid[0:H, 0:W]
    glow = np.clip(1.22 - np.hypot(xx / W - 0.22, yy / H - 0.30) * 1.1, 0.55, 1.25)
    base = np.array([214, 206, 196], float)
    arr = np.clip(base * glow[..., None] * (1 + n[..., None] * 0.05), 0, 255)
    im = Image.fromarray(arr.astype(np.uint8), "RGB")
    return im.filter(ImageFilter.GaussianBlur(size * 0.022))


def held_scene(piece, out, size, rng, angle=-2.0, scale=0.62, surface="wall", extras=None):
    """正面平拍：作品正对镜头、贴近、背景是虚化的室内。

    刻意不含任何成角度的平面——作品与镜头平行，不需要透视，几何上最稳。

    这里刻意不画手。试过三次：独立手掌是个米色的蛋，
    下缘伸入的等长手指像栅栏，加了长短角度变化后变成压在作品上的雪糕棍。
    用几何图元手搓解剖结构必然进恐怖谷。
    "被举起来"这件事靠构图交代——贴得近、正对镜头、背景虚化、
    轻微倾斜——观众自己会补全，不需要真的画出手。
    """
    if surface == "fridge":
        # 冰箱贴走和正面平拍完全相同的处理：贴近、正对、虚化、暗角。
        # 之前它是"小磁贴 + 大门板"，和别的场景不是一套语言。
        # 标签和磁贴贴在同一个门板上，属于同一景深平面，
        # 所以门板几乎不能虚化——虚化背景是把它当远景处理，物理上是错的。
        bg = fridge_door((size, size), rng).filter(
            ImageFilter.GaussianBlur(size * 0.0012)).convert("RGBA")
    else:
        bg = room_bg(size, rng).convert("RGBA")

    p = piece.rotate(angle, resample=Image.BICUBIC, expand=True)
    tw = int(size * scale)
    p = p.resize((tw, int(tw * p.height / p.width)), Image.LANCZOS)
    px = (size - p.width) // 2
    py = (size - p.height) // 2 - int(size * (0.02 if surface == "fridge" else 0.06))
    if surface == "fridge":       # 让开左上角的能效标签，别压在一起
        px += int(size * 0.12)
        py += int(size * 0.06)

    sh = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    sm = Image.new("RGBA", p.size, (0, 0, 0, 0))
    sm.putalpha(ImageChops.multiply(p.split()[-1], Image.new("L", p.size, 120)))
    sh.paste(sm, (px + 5, py + 12), sm)
    bg = Image.alpha_composite(bg, sh.filter(ImageFilter.GaussianBlur(size * 0.010)))
    bg.alpha_composite(p, (px, py))

    if surface == "fridge" and extras:
        # 陪衬磁贴散在主体周围，位置避开中心
        spots = [(0.13, 0.16), (0.16, 0.72), (0.78, 0.20)]
        for m, (fx, fy) in zip(extras, spots):
            mw = int(size * rng.uniform(0.11, 0.15))
            m = m.resize((mw, int(mw * m.height / m.width)), Image.LANCZOS)
            m = m.rotate(rng.uniform(-8, 8), resample=Image.BICUBIC, expand=True)
            mx, my = int(size * fx), int(size * fy)
            msh = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            mm = Image.new("RGBA", m.size, (0, 0, 0, 0))
            mm.putalpha(ImageChops.multiply(m.split()[-1], Image.new("L", m.size, 110)))
            msh.paste(mm, (mx + 3, my + 6), mm)
            bg = Image.alpha_composite(bg, msh.filter(ImageFilter.GaussianBlur(size * 0.006)))
            bg.alpha_composite(m, (mx, my))

    im = vignette(bg.convert("RGB"), 0.13)
    im = ImageEnhance.Color(im).enhance(1.08)
    im = grain(im, 2.4, rng)
    im.save(out, quality=94)
    return out



def bag_scene(piece, out, size, rng, angle=-4.0, scale=0.40):
    """挂在包上：包身撑满画面，只见布料质感、一道拉链和垂下的挂件。

    不画包的外形。试过画完整的包轮廓，结果是一块带缺口的平垫子——
    和画手一样，一旦要画有明确预期的整体形状就容易翻车。
    近距离取景让包充满画面，观众看到的是质感和局部（拉链、缝线），
    这些都是规则的、画得准的东西，包的存在由它们交代。
    """
    W = H = size
    canvas_tone = np.array([182, 162, 128], float) if rng.random() < 0.75 else np.array([62, 58, 60], float)

    # 织物：双向细纹 + 大尺度明暗
    fine = rng.normal(0, 1, (H, W))
    weave = (ndimage.gaussian_filter(fine, (0.5, 2.4)) +
             ndimage.gaussian_filter(fine, (2.4, 0.5)))
    blob = ndimage.gaussian_filter(rng.normal(0, 1, (H // 12, W // 12)), 1.4)
    blob = np.asarray(Image.fromarray(blob.astype(np.float32)).resize((W, H), Image.BICUBIC))
    yy, xx = np.mgrid[0:H, 0:W]
    light = np.clip(1.24 - np.hypot(xx / W - 0.28, yy / H - 0.10) * 0.85, 0.52, 1.22)
    arr = np.clip(canvas_tone * light[..., None] * (1 + blob[..., None] * 0.10)
                  + weave[..., None] * 9, 0, 255)
    bg = Image.fromarray(arr.astype(np.uint8), "RGB").filter(
        ImageFilter.GaussianBlur(size * 0.0035)).convert("RGBA")
    d = ImageDraw.Draw(bg)

    # 拉链：一条略斜的带子 + 齿 + 拉链头
    zy = int(H * rng.uniform(0.11, 0.16))
    tilt = int(H * rng.uniform(0.05, 0.09))   # 拉链要斜，横贯画面的水平直线一看就是画的
    band = tuple(np.clip(canvas_tone * 1.12 + 16, 0, 255).astype(int))
    d.polygon([(0, zy), (W, zy + tilt), (W, zy + tilt + int(H * 0.055)),
               (0, zy + int(H * 0.042))], fill=band + (255,))
    for x in range(0, W, int(W * 0.011)):     # 齿
        t = x / W
        yy0 = zy + int(tilt * t) + int(H * 0.012)
        d.rounded_rectangle([x, yy0, x + int(W * 0.006), yy0 + int(H * 0.016)],
                            radius=2, fill=(178, 172, 166, 255))
    d.line([0, zy + int(H * 0.021), W, zy + tilt + int(H * 0.021)],
           fill=(150, 144, 140, 255), width=max(2, int(H * 0.004)))

    px_c = int(W * rng.uniform(0.40, 0.52))
    ay = zy + int(tilt * (px_c / W)) + int(H * 0.024)
    cr = W * 0.016
    d.rounded_rectangle([px_c - cr, ay - cr * 1.5, px_c + cr, ay + cr * 1.9],
                        radius=int(cr * 0.7), fill=(196, 190, 196, 255))
    d.rounded_rectangle([px_c - cr * .4, ay + cr * 1.4, px_c + cr * .4, ay + cr * 3.4],
                        radius=int(cr * 0.3), fill=(206, 200, 206, 255))

    p = piece.rotate(angle, resample=Image.BICUBIC, expand=True)
    tw = int(size * scale)
    p = p.resize((tw, int(tw * p.height / p.width)), Image.LANCZOS)
    px = px_c - p.width // 2
    ring_r = int(W * 0.028)
    py = int(ay + cr * 4.6 + ring_r * 2.4)

    for i in range(9):                        # 珠链
        t = (i + 1) / 10
        cy = ay + cr * 3.4 + (py - ring_r * 1.2 - (ay + cr * 3.4)) * t
        r = W * 0.0072
        d.ellipse([px_c - r, cy - r, px_c + r, cy + r], fill=(208, 202, 210, 255))
        d.ellipse([px_c - r * .6, cy - r * .8, px_c + r * .1, cy - r * .1],
                  fill=(240, 236, 242, 255))
    d.ellipse([px_c - ring_r, py - ring_r * 2.1, px_c + ring_r, py - ring_r * 0.1],
              outline=(200, 194, 202, 255), width=max(3, int(W * 0.0065)))

    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sm = Image.new("RGBA", p.size, (0, 0, 0, 0))
    sm.putalpha(ImageChops.multiply(p.split()[-1], Image.new("L", p.size, 125)))
    sh.paste(sm, (px + 7, py + 12), sm)
    bg = Image.alpha_composite(bg, sh.filter(ImageFilter.GaussianBlur(size * 0.010)))
    bg.alpha_composite(p, (px, py))

    im = vignette(bg.convert("RGB"), 0.17)
    im = ImageEnhance.Color(im).enhance(1.06)
    im = grain(im, 2.6, rng)
    im.save(out, quality=94)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="带 alpha 的 PNG（先用 prep.py --cutout 抠好）")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("-g", "--grid", type=int, default=48)
    ap.add_argument("-p", "--palette", default=os.path.join(REF, "mard-289.json"))
    ap.add_argument("--max-colors", type=int, default=18)
    ap.add_argument("--scene", default="auto", choices=["auto"] + list(SCENES))
    ap.add_argument("--subject", default="any", choices=list(SUBJECT_PREF),
                    help="主体类别。看图判断后传入，影响场景选择")
    ap.add_argument("--glitter", type=float, default=0.0,
                    help="闪粉豆强度 0-1，0 为普通豆")
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()

    colors = load_palette(a.palette)
    pal_lab = srgb_to_lab(np.array([hx(c["hex"]) for c in colors], float))

    rgba = Image.open(a.image).convert("RGBA")
    arr, mask = to_grid(rgba, a.grid)
    mask = clean_mask(mask)
    idx = limit_colors(quantize(arr, pal_lab), mask, pal_lab, a.max_colors)
    idx = declutter(idx, mask)

    st = piece_stats(idx, mask, colors)
    if a.scene != "auto":
        scene = a.scene
    else:
        pref = SUBJECT_PREF[a.subject]
        # 主体类别优先，同类里再按配色挑；没有类别信息就纯看配色
        pool = {k: SCENES[k] for k in pref} if pref else SCENES
        scene = auto_scene(st, pool)
    sc = SCENES[scene]

    ys, xs = np.where(mask)
    span = max(ys.max() - ys.min(), xs.max() - xs.min()) + 1
    cell = max(18, int(1400 * sc["scale"] / span))   # 保底分辨率，避免小尺寸场景糊掉
    piece = render_piece(idx, mask, colors, cell=cell, seed=a.seed)
    if a.glitter > 0:
        piece = glitter(piece, a.glitter, a.seed)

    board = pad = None

    if scene == "bag_charm":
        bag_scene(piece, a.out, 1400, np.random.default_rng(a.seed),
                  sc["angle"], sc["scale"])
    elif scene in ("held_front", "fridge"):
        rg = np.random.default_rng(a.seed)
        extras = companion_magnets(1400, colors, rg) if scene == "fridge" else None
        held_scene(piece, a.out, 1400, rg, sc["angle"], sc["scale"], sc["surface"], extras)
    else:
        compose(piece, sc["surface"], a.out, sc["scale"], sc["angle"], seed=a.seed,
                layout=sc["layout"], second=sc["second"], board=board,
                persp=sc["persp"], pad=pad)
    print(f"{int(mask.sum())} 颗 / {len(np.unique(idx[mask]))} 色 | "
          f"L={st['L']:.0f} 色相={st['hue']:.0f}° | 主体={a.subject} -> {scene}")


if __name__ == "__main__":
    main()
