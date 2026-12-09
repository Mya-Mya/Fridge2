import argparse
import shutil
import sys
from datetime import datetime
from pathlib import Path

from tqdm.auto import tqdm

from media import MediaKind, probe

ORGANIZE_KINDS = {MediaKind.IMAGE, MediaKind.VIDEO, MediaKind.AUDIO}


def target_dir_structure(dt: datetime) -> Path:
    y, m, d = dt.strftime("%y"), dt.strftime("%m"), dt.strftime("%d")
    return Path(y) / f"{y}.{m}" / f"{y}.{m}.{d}"


def generate_unique_path(dst: Path, src: Path) -> Path | None:
    if not dst.exists():
        return dst
    if src.stat().st_size == dst.stat().st_size:
        return None
    n = 1
    while (p := dst.with_name(f"{dst.stem}_{n}{dst.suffix}")).exists():
        n += 1
    return p


def organize_directory(src_dir: Path, dst_dir: Path, mode: str = "copy"):
    src_dir, dst_dir = src_dir.resolve(), dst_dir.resolve()
    files = [f for f in src_dir.rglob("*") if f.is_file()]

    for fp in tqdm(files, desc=f"Processing ({mode})"):
        info = probe(fp)
        if info.kind not in ORGANIZE_KINDS:
            continue
        dt = info.captured_at

        if mode == "check":
            label = dt.strftime("%Y/%m/%d") if dt else "   ???    "
            tqdm.write(f"[{label}] {fp}")
            continue
        if dt is None or dst_dir in fp.parents:
            continue

        target_dir = dst_dir / target_dir_structure(dt)
        target_dir.mkdir(parents=True, exist_ok=True)
        target = generate_unique_path(target_dir / fp.name, fp)
        if target is None:
            if mode == "move":
                fp.unlink()
            continue
        if mode == "copy":
            shutil.copy2(fp, target)
        elif mode == "move":
            shutil.move(fp, target)


def main():
    parser = argparse.ArgumentParser(
        description="Organizes media files based on the date."
    )
    parser.add_argument("-s", "--src", required=True)
    parser.add_argument("-o", "--out", help="Default: [src].Organized")
    parser.add_argument(
        "-m", "--mode", choices=["copy", "move", "check"], default="check"
    )
    args = parser.parse_args()

    src = Path(args.src)
    if not src.is_dir():
        print("The source must be directory.", file=sys.stderr)
        sys.exit(1)
    if args.out:
        dst = Path(args.out).expanduser()
    else:
        dst = src.parent / f"{src.name}.Organized"

    organize_directory(src, dst, args.mode)


if __name__ == "__main__":
    main()
