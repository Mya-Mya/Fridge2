from dataclasses import dataclass, field
from typing import Literal

from media import MediaInfo, MediaKind


@dataclass(frozen=True)
class Plan:
    action: Literal["copy", "encode", "skip"]
    codec: Literal["avif", "h265", "av1"] | None = None
    params: dict = field(default_factory=dict)


COPY = Plan("copy")
SKIP = Plan("skip")

IMAGE_RULES: list[tuple[str, Plan]] = [
    ("OPPO Reno11 A", Plan("encode", "avif", {"quality": 70, "max_width": -1})),
    ("Canon EOS Kiss X7", COPY),
    ("OPPO A73", Plan("encode", "avif", {"quality": 70, "max_width": 3840})),
]
IMAGE_DEFAULT = Plan("encode", "avif", {"quality": 75, "max_width": -1})

COMPRESSED_IMAGE_SUFFIXES = {".avif", ".heic"}
COMPRESSED_VIDEO_CODECS = {"hevc", "av1"}


def decide(info: MediaInfo) -> Plan:
    if info.kind == MediaKind.IMAGE:
        if info.path.suffix.lower() in COMPRESSED_IMAGE_SUFFIXES:
            return COPY
        model = info.camera_model or ""
        for prefix, plan in IMAGE_RULES:
            if model.startswith(prefix):
                return plan
        return IMAGE_DEFAULT

    if info.kind == MediaKind.VIDEO:
        if info.video_codec in COMPRESSED_VIDEO_CODECS:
            return COPY
        suffix = info.path.suffix.lower()
        if suffix == ".mov":
            return Plan("encode", "av1", {"preset": 4, "crf": 30})
        return Plan("encode", "h265", {"crf": 28})

    return SKIP
