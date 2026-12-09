"""Knowledge of media files"""
import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from subprocess import run
from typing import Literal

from PIL import Image
from PIL.ExifTags import TAGS


class MediaKind(Enum):
    IMAGE = "image"
    VIDEO = "video"
    AUDIO = "audio"
    OTHER = "other"


_EXTENSIONS = {
    MediaKind.IMAGE: {".jpg", ".jpeg", ".png", ".heic", ".avif"},
    MediaKind.VIDEO: {".mp4", ".mov", ".mkv", ".avi"},
    MediaKind.AUDIO: {".m4a"},
}


def kind_of(fp: Path) -> MediaKind:
    suffix = fp.suffix.lower()
    for kind, exts in _EXTENSIONS.items():
        if suffix in exts:
            return kind
    return MediaKind.OTHER


_FILENAME_PATTERNS: list[tuple[MediaKind, re.Pattern]] = [
    (MediaKind.IMAGE, re.compile(r"^(?:IMG|Image)_?(\d{4})(\d{2})(\d{2})")),
    (MediaKind.IMAGE, re.compile(r"^Screenshot_(\d{4})-(\d{2})-(\d{2})")),
    (MediaKind.VIDEO, re.compile(r"^(?:VID|Record)_?(\d{4})-?(\d{2})-?(\d{2})")),
    (MediaKind.AUDIO, re.compile(r"^URecorder_(\d{4})(\d{2})(\d{2})")),
]


def filename_date(fp: Path, kind: MediaKind) -> datetime|None:
    for k, pattern in _FILENAME_PATTERNS:
        if k != kind:
            continue
        match = pattern.match(fp.name)
        if match:
            try:
                return datetime(*map(int, match.groups()))
            except ValueError:
                return None
    return None


@dataclass
class _Metadata:
    camera_model: str|None = None
    captured_at: datetime|None = None
    video_codec: str|None = None


def _read_image_metadata(fp: Path) -> _Metadata:
    meta = _Metadata()
    try:
        with Image.open(fp) as img:
            raw = img.getexif()
            exif = {TAGS.get(k, k): v for k, v in raw.items()}
            exif.update({TAGS.get(k, k): v for k, v in raw.get_ifd(0x8769).items()})
    except Exception:
        return meta
    model = exif.get("Model")
    meta.camera_model = str(model).strip("\x00 ") if model else None
    value = (
        exif.get("DateTimeOriginal")
        or exif.get("DateTimeDigitized")
        or exif.get("DateTime")
    )
    if value:
        try:
            meta.captured_at = datetime.strptime(str(value), "%Y:%m:%d %H:%M:%S")
        except ValueError:
            pass
    return meta


_VIDEO_STREAM_RE = re.compile(r"Stream #\d+:\d+.*?: Video: (\w+)")
_CREATION_TIME_RE = re.compile(r"creation_time\s*:\s*(\S+)")


def _read_video_metadata(fp: Path) -> _Metadata:
    meta = _Metadata()
    try:
        text = run(
            ["ffmpeg", "-hide_banner", "-i", str(fp.absolute())],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
            check=False
        ).stderr
    except Exception:
        return meta
    m = _VIDEO_STREAM_RE.search(text)
    if m:
        meta.video_codec = m.group(1)
    m = _CREATION_TIME_RE.search(text)
    if m:
        try:
            dt = datetime.fromisoformat(m.group(1).replace("Z", "+00:00"))
            meta.captured_at = dt.replace(tzinfo=None)
        except ValueError:
            pass
    return meta


def _read_metadata(fp: Path, kind: MediaKind) -> _Metadata:
    if kind == MediaKind.IMAGE:
        return _read_image_metadata(fp)
    if kind == MediaKind.VIDEO:
        return _read_video_metadata(fp)
    return _Metadata()


@dataclass
class MediaInfo:
    path: Path
    kind: MediaKind
    metadata_enabled: bool = True
    _meta: _Metadata|None = field(default=None, repr=False)

    @property
    def meta(self) -> _Metadata:
        if not self.metadata_enabled:
            return _Metadata()
        if self._meta is None:
            self._meta = _read_metadata(self.path, self.kind)
        return self._meta

    @property
    def captured_at(self) -> datetime|None:
        return filename_date(self.path, self.kind) or self.meta.captured_at # Priority: file name -> metadata

    @property
    def camera_model(self) -> str|None:
        return self.meta.camera_model

    @property
    def video_codec(self) -> str|None:
        return self.meta.video_codec


def probe(fp: Path, mode: Literal["lazy", "light", "full"] = "lazy") -> MediaInfo:
    """
    mode
    * lazy: load metadata when the attribute is read.
    * light: parse using filenames only.
    * full: load all metadata.
    """
    if mode not in ("lazy", "light", "full"):
        raise ValueError(f"unknown probe mode: {mode}")
    info = MediaInfo(fp, kind_of(fp), metadata_enabled=(mode != "light"))
    if mode == "full":
        _ = info.meta
    return info
