import os
import shutil
from pathlib import Path
from subprocess import DEVNULL, run

from PIL import Image

from compression_policy import Plan

N_THREADS = os.cpu_count() or 4

_VIDEO_ENCODERS = {"h265": "libx265", "av1": "libsvtav1"}


def _temp_of(dst: Path) -> Path:
    return dst.with_name(f"{dst.stem}.converting{dst.suffix}")


def _encode_image(src: Path, tmp: Path, params: dict):
    with Image.open(src) as img:
        exif = img.info.get("exif")
        max_width = params.get("max_width", -1)
        if max_width > 0 and img.width > max_width:
            ratio = max_width / img.width
            img = img.resize(
                (max_width, int(img.height * ratio)), Image.Resampling.LANCZOS
            )
        img.save(tmp, format="AVIF", quality=params.get("quality", 75), exif=exif)


def _encode_video(src: Path, tmp: Path, codec: str, params: dict):
    cmd = ["ffmpeg", "-y", "-i", str(src.absolute()), "-c:v", _VIDEO_ENCODERS[codec]]
    if "crf" in params:
        cmd += ["-crf", str(params["crf"])]
    if "preset" in params:
        cmd += ["-preset", str(params["preset"])]
    cmd += ["-c:a", "copy", "-c:s", "copy", "-map_metadata", "0"]
    cmd += ["-threads", str(N_THREADS), str(tmp.absolute())]
    if run(cmd, stdout=DEVNULL, stderr=DEVNULL, check=False).returncode != 0:
        raise RuntimeError("ffmpeg return code is not 0")


def execute(src: Path, dst: Path, plan: Plan):
    dst.parent.mkdir(parents=True, exist_ok=True)
    if plan.action == "copy":
        shutil.copy2(src, dst)
        return
    tmp = _temp_of(dst)
    try:
        if plan.codec == "avif":
            _encode_image(src, tmp, plan.params)
        else:
            assert plan.codec, "Specify the codec."
            _encode_video(src, tmp, plan.codec, plan.params)
        tmp.rename(dst)
    finally:
        tmp.unlink(missing_ok=True)
