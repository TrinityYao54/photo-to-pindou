#!/usr/bin/env python3
"""Remove a baked white/checkerboard background from a generated PNG.

This is a narrow fallback for image generators that draw a transparency grid
instead of returning an alpha channel. It removes only border-connected pixels
that match the detected light neutral background colors, protecting enclosed
white beads and highlights.
"""

import argparse
from collections import Counter, deque
from pathlib import Path

import numpy as np
from PIL import Image


def border_pixels(rgb, width=4):
    h, w, _ = rgb.shape
    n = max(1, min(width, h // 4, w // 4))
    return np.concatenate([
        rgb[:n].reshape(-1, 3),
        rgb[-n:].reshape(-1, 3),
        rgb[:, :n].reshape(-1, 3),
        rgb[:, -n:].reshape(-1, 3),
    ])


def detect_light_background(rgb, max_colors=4, bin_size=8):
    """Return dominant light-neutral RGB centers sampled from the border."""
    border = border_pixels(rgb)
    quantized = (border // bin_size) * bin_size + bin_size // 2
    counts = Counter(map(tuple, quantized.tolist()))
    centers = []
    for color, _ in counts.most_common(24):
        c = np.array(color, dtype=np.int16)
        if c.mean() >= 185 and int(c.max() - c.min()) <= 24:
            centers.append(c)
        if len(centers) >= max_colors:
            break
    if not centers:
        raise ValueError(
            "No dominant light-neutral border background found. "
            "This fallback is intended for white/checkerboard backgrounds."
        )
    return np.stack(centers)


def border_connected(candidate):
    """Find candidate pixels connected to any image border (4-connectivity)."""
    h, w = candidate.shape
    out = np.zeros((h, w), dtype=np.uint8)
    q = deque()

    def seed(y, x):
        if candidate[y, x] and not out[y, x]:
            out[y, x] = 1
            q.append((y, x))

    for x in range(w):
        seed(0, x)
        seed(h - 1, x)
    for y in range(h):
        seed(y, 0)
        seed(y, w - 1)

    while q:
        y, x = q.popleft()
        if y and candidate[y - 1, x] and not out[y - 1, x]:
            out[y - 1, x] = 1
            q.append((y - 1, x))
        if y + 1 < h and candidate[y + 1, x] and not out[y + 1, x]:
            out[y + 1, x] = 1
            q.append((y + 1, x))
        if x and candidate[y, x - 1] and not out[y, x - 1]:
            out[y, x - 1] = 1
            q.append((y, x - 1))
        if x + 1 < w and candidate[y, x + 1] and not out[y, x + 1]:
            out[y, x + 1] = 1
            q.append((y, x + 1))
    return out.astype(bool)


def extract(src, dst, tolerance=18, max_colors=4):
    im = Image.open(src).convert("RGBA")
    rgba = np.asarray(im).copy()
    rgb = rgba[..., :3].astype(np.int16)

    centers = detect_light_background(rgb.astype(np.uint8), max_colors=max_colors)
    d2 = ((rgb[..., None, :] - centers[None, None, :, :]) ** 2).sum(axis=-1)
    candidate = d2.min(axis=-1) <= tolerance ** 2
    background = border_connected(candidate)

    removed = int(background.sum())
    total = background.size
    if removed < total * 0.05:
        raise ValueError("Detected background is too small; refusing a likely bad cutout.")
    if removed > total * 0.98:
        raise ValueError("Detected background is too large; refusing to erase the subject.")

    rgba[..., 3] = np.where(background, 0, 255).astype(np.uint8)
    rgba[background, :3] = 0
    Image.fromarray(rgba, "RGBA").save(dst)
    return removed / total, centers.tolist()


def main():
    p = argparse.ArgumentParser(
        description="把生成图里画出来的白底/棋盘格转成真实透明 alpha"
    )
    p.add_argument("input", help="带白底或浅灰棋盘格的 PNG")
    p.add_argument("-o", "--output", required=True, help="输出透明 PNG")
    p.add_argument("--tolerance", type=int, default=18, help="背景色容差，默认 18")
    p.add_argument("--max-colors", type=int, default=4, help="最多识别几种背景色")
    args = p.parse_args()

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    ratio, centers = extract(args.input, out, args.tolerance, args.max_colors)
    print(f"saved: {out}")
    print(f"transparent: {ratio:.1%}; background colors: {centers}")


if __name__ == "__main__":
    main()
