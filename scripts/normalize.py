#!/usr/bin/env python3
"""把 HEIC、多帧照片或扩展名不可靠的图片统一转成已校正方向的 PNG。"""

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageOps


def _open_with_pillow(path):
    try:
        im = Image.open(path)
    except Exception as first_error:
        try:
            from pillow_heif import register_heif_opener
            register_heif_opener()
            im = Image.open(path)
        except Exception:
            raise first_error
    try:
        im.seek(0)
    except EOFError:
        pass
    im.load()
    return ImageOps.exif_transpose(im)


def _open_via_system(path):
    """Fallback for HEIC when Pillow has no HEIF decoder."""
    with tempfile.TemporaryDirectory(prefix="pindou-normalize-") as td:
        tmp = Path(td) / "converted.png"
        dependency_root = Path(sys.executable).resolve().parents[2]
        bundled_heif = dependency_root / "bin" / "override" / "heif-convert"
        heif = shutil.which("heif-convert")
        if not heif and bundled_heif.exists():
            heif = str(bundled_heif)
        candidates = []
        if heif:
            candidates.append([heif, str(path), str(tmp)])
        if shutil.which("magick"):
            candidates.append(["magick", f"{path}[0]", str(tmp)])
        if sys.platform == "darwin" and shutil.which("sips"):
            candidates.append(["sips", "-s", "format", "png", str(path), "--out", str(tmp)])
        if not candidates:
            raise RuntimeError(
                "无法解码 HEIC。请安装 pillow-heif、ImageMagick 或 libheif，"
                "macOS 可使用系统自带 sips。"
            )
        errors = []
        for cmd in candidates:
            try:
                subprocess.run(cmd, check=True, capture_output=True)
                break
            except subprocess.CalledProcessError as exc:
                errors.append(f"{cmd[0]}: {exc.returncode}")
        else:
            raise RuntimeError("HEIC 转换失败；" + "；".join(errors))
        im = Image.open(tmp)
        im.load()
        return ImageOps.exif_transpose(im)


def normalize(src, dst):
    try:
        im = _open_with_pillow(src)
    except Exception:
        im = _open_via_system(src)
    if "A" in im.getbands():
        im = im.convert("RGBA")
    else:
        im = im.convert("RGB")
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.save(dst, format="PNG")
    return im.size


def main():
    p = argparse.ArgumentParser(description="把输入图片统一规范化为 PNG")
    p.add_argument("images", nargs="+")
    p.add_argument("-o", "--outdir", default="normalized")
    args = p.parse_args()
    outdir = Path(args.outdir)
    for value in args.images:
        src = Path(value)
        dst = outdir / f"{src.stem}.png"
        size = normalize(src, dst)
        print(f"{src.name} -> {dst} {size[0]}x{size[1]}")


if __name__ == "__main__":
    main()
