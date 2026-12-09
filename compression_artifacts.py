from pathlib import Path

from media import MediaKind, kind_of
from compression_policy import Plan

_ENCODED_SUFFIX = {
    "avif": ".avif",
    "h265": ".H265.mp4",
    "av1": ".AV1.mp4",
}


def get_output_dir(src: Path, src_root: Path, dst_root: Path) -> Path:
    return dst_root / src.resolve().relative_to(src_root.resolve()).parent


def get_output_path(src: Path, plan: Plan, src_root: Path, dst_root: Path) -> Path:
    out_dir = get_output_dir(src, src_root, dst_root)
    if plan.action == "copy":
        return out_dir / src.name
    return out_dir / f"{src.stem}{_ENCODED_SUFFIX.get(plan.codec)}"


def get_candidate_names(src: Path) -> list[str]:
    names = [src.name]
    kind = kind_of(src)
    if kind == MediaKind.IMAGE:
        names.append(f"{src.stem}.avif")
    elif kind == MediaKind.VIDEO:
        names += [
            f"{src.stem}.H265.mp4",
            f"{src.stem}.AV1.mp4",
            f"{src.stem}.h265.mp4",
            f"{src.stem}.av1.mp4",
        ]
    return names


def find_existing(src: Path, src_root: Path, dst_root: Path) -> Path | None:
    out_dir = get_output_dir(src, src_root, dst_root)
    for name in get_candidate_names(src):
        p = out_dir / name
        if p.exists() and p.stat().st_size > 0:
            return p
    return None
