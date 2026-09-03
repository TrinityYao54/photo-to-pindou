#!/usr/bin/env python3
"""把原图和拼豆图无缝拼接；默认不加白边、不加间隙、不拉伸图片。"""

import argparse
from pathlib import Path

from PIL import Image, ImageChops, ImageOps


def _load(path):
    return ImageOps.exif_transpose(Image.open(path)).convert("RGB")


def _trim_uniform_border(im, tolerance=12, max_fraction=0.12):
    """去掉结果图自身很窄的纯色边框，不裁真实构图留白。"""
    bg = Image.new("RGB", im.size, im.getpixel((0, 0)))
    diff = ImageChops.difference(im, bg).convert("L")
    mask = diff.point(lambda value: 255 if value > tolerance else 0)
    box = mask.getbbox()
    if not box:
        return im
    left, top, right, bottom = box
    trims = (left, top, im.width - right, im.height - bottom)
    if all(value <= max(im.width, im.height) * max_fraction for value in trims):
        return im.crop(box)
    return im


def _resize_height(im, height):
    width = max(1, round(im.width * height / im.height))
    return im.resize((width, height), Image.Resampling.LANCZOS)


def _resize_width(im, width):
    height = max(1, round(im.height * width / im.width))
    return im.resize((width, height), Image.Resampling.LANCZOS)


def build(src, bead, out, layout="auto", max_cross=1800, trim=True):
    original = _load(src)
    result = _load(bead)
    if trim:
        original = _trim_uniform_border(original)
        result = _trim_uniform_border(result)

    if layout == "auto":
        # 竖图左右拼，横图上下拼，尽量保留适合手机查看的比例。
        layout = "horizontal" if original.height > original.width else "vertical"

    if layout == "horizontal":
        height = min(original.height, result.height, max_cross)
        original = _resize_height(original, height)
        result = _resize_height(result, height)
        canvas = Image.new("RGB", (original.width + result.width, height))
        canvas.paste(original, (0, 0))
        canvas.paste(result, (original.width, 0))
    else:
        width = min(original.width, result.width, max_cross)
        original = _resize_width(original, width)
        result = _resize_width(result, width)
        canvas = Image.new("RGB", (width, original.height + result.height))
        canvas.paste(original, (0, 0))
        canvas.paste(result, (0, original.height))

    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.suffix.lower() in {".jpg", ".jpeg"}:
        canvas.save(out, quality=95, subsampling=0)
    else:
        canvas.save(out)
    return out, canvas.size, layout


def main():
    p = argparse.ArgumentParser(description="原图与拼豆图无白边对比拼接")
    p.add_argument("src")
    p.add_argument("bead")
    p.add_argument("-o", "--out", required=True)
    p.add_argument(
        "--layout", default="auto",
        choices=["auto", "vertical", "horizontal"],
        help="auto: 竖图左右拼、横图上下拼",
    )
    p.add_argument("--max-cross", type=int, default=1800, help="共同边最大像素")
    p.add_argument("--no-trim", action="store_true", help="保留输入图自身已有的纯色细边")
    args = p.parse_args()
    out, size, layout = build(
        args.src, args.bead, args.out, args.layout, args.max_cross, not args.no_trim
    )
    print(f"{out} {size[0]}x{size[1]} layout={layout} border=0 gap=0")


if __name__ == "__main__":
    main()
