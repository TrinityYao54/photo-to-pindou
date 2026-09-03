#!/usr/bin/env python3
"""拼豆前置处理：校正方向 -> 去截图黑边 -> 可选方形裁剪/去背景。

预处理决定成败。原图直接丢进 convert.py 常见三种翻车：
截图黑边被当成画面、主体被强制切成方形、背景占掉一半格子。
"""

import argparse, os
import numpy as np
from PIL import Image, ImageFilter, ImageOps


def strip_letterbox(im, thresh=14, cover=0.55):
    """去掉手机截图的上下黑边。

    只保留"超过 cover 比例的宽度都非黑"的行，这样顶部的 UI 文字
    （白色小字、返回箭头）会因为非黑像素太少而被排除，不会误判成画面。
    """
    a = np.array(im.convert("RGB"))
    nb = a.max(axis=2) > thresh
    rows = np.where(nb.mean(axis=1) > cover)[0]
    if len(rows) == 0:
        return im
    cols = np.where(nb[rows].mean(axis=0) > cover)[0]
    if len(cols) == 0:
        return im
    return im.crop((cols[0], rows[0], cols[-1] + 1, rows[-1] + 1))


def patch_corner(im, side="br", h_frac=0.125, w_frac=0.50):
    """用上方一行像素向下拉伸，盖掉自己拥有或获授权的角标。

    比裁剪好：裁剪会破坏构图（主体常常是居中特写，一裁就切到脸）。
    """
    a = np.array(im.convert("RGB"))
    h, w, _ = a.shape
    y0 = int(h * (1 - h_frac))
    x0 = int(w * (1 - w_frac)) if side.endswith("r") else 0
    x1 = w if side.endswith("r") else int(w * w_frac)
    ref = a[y0 - 3:y0, x0:x1].mean(axis=0).astype(np.uint8)
    a[y0:h, x0:x1] = np.tile(ref, (h - y0, 1, 1))
    out = Image.fromarray(a)
    band = out.crop((x0, y0 - 6, x1, min(h, y0 + 10))).filter(ImageFilter.GaussianBlur(4))
    out.paste(band, (x0, y0 - 6))
    return out


def square(im, anchor="center"):
    im = ImageOps.exif_transpose(im)
    s = min(im.size)
    l = (im.width - s) // 2
    t = {"center": (im.height - s) // 2,
         "top": max(0, int((im.height - s) * 0.2)),
         "bottom": im.height - s}[anchor]
    return im.crop((l, t, l + s, t + s))


def cutout(im):
    """去背景并保留真实 alpha。需要 rembg + onnxruntime。"""
    from rembg import remove, new_session
    return remove(im, session=new_session("u2net")).convert("RGBA")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("images", nargs="+")
    p.add_argument("-o", "--outdir", default="prepped")
    p.add_argument("--letterbox", action="store_true", help="去手机截图黑边")
    p.add_argument(
        "--authorized-overlay", choices=["br", "bl"],
        help="盖掉右下/左下角自有或已获授权的角标；不得用于第三方水印",
    )
    p.add_argument("--square", action="store_true", help="明确需要时才裁成方形")
    p.add_argument("--anchor", default="center", choices=["center", "top", "bottom"])
    p.add_argument("--cutout", action="store_true", help="去背景并保留透明 alpha")
    a = p.parse_args()

    os.makedirs(a.outdir, exist_ok=True)
    for f in a.images:
        im = ImageOps.exif_transpose(Image.open(f)).convert("RGB")
        before = im.size
        if a.letterbox:
            im = strip_letterbox(im)
        if a.authorized_overlay:
            im = patch_corner(im, a.authorized_overlay)
        if a.square:
            im = square(im, a.anchor)
        if a.cutout:
            im = cutout(im)
        out = os.path.join(a.outdir, os.path.splitext(os.path.basename(f))[0] + ".png")
        im.save(out)
        print(f"{os.path.basename(f)} {before} -> {im.size}  {out}")


if __name__ == "__main__":
    main()
