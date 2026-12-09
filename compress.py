import argparse
import gc
import shutil
import sys
from collections.abc import Generator
from pathlib import Path

from click import style
from tqdm.auto import tqdm

from compression_artifacts import find_existing, get_output_path
from compression_policy import (
    COMPRESSED_IMAGE_SUFFIXES,
    COMPRESSED_VIDEO_CODECS,
    decide,
)
from encoders import execute
from media import MediaKind, probe

TARGET_KINDS = {MediaKind.IMAGE, MediaKind.VIDEO}


class MediaBatchManager:
    def __init__(self, target_dir: Path):
        self.src_dir = target_dir.resolve()
        self.dst_dir = self.src_dir.parent / f"{self.src_dir.name}.Compressed"

    def scan(self) -> Generator:
        print("Scanning", self.src_dir)
        for fp in tqdm(list(self.src_dir.rglob("*"))):
            if not fp.is_file() or probe(fp, "light").kind not in TARGET_KINDS:
                continue
            done = find_existing(fp, self.src_dir, self.dst_dir) is not None
            yield (fp, done)

    def _rel(self, fp: Path) -> Path:
        return fp.relative_to(self.src_dir)

    def list_todo(self):
        count = 0
        for fp, done in self.scan():
            if not done:
                print(self._rel(fp))
                count += 1
        print()
        print("Count:", count)

    def list_done(self):
        count = 0
        for fp, done in self.scan():
            if done:
                print(self._rel(fp))
                count += 1
        print()
        print("Count:", count)

    def status(self):
        count = 0
        for fp, done in self.scan():
            mark = "DONE" if done else "TODO"
            print(style(f"  [{mark}] {self._rel(fp)}", fg="green" if done else "red"))
            count += 1
        print("All:", count)

    def clean(self, auto_yes: bool = False):
        print("Clean targets:")
        to_delete = []
        for fp, done in self.scan():
            if done:
                to_delete.append(fp)
                print(self._rel(fp))
        if not to_delete:
            print("No clean targets.")
            return
        print()
        print("Count:", len(to_delete))
        if not auto_yes:
            print()
            answer = input("Delete? (y/other): ")
            if answer.strip().lower() != "y":
                print("Aborted.")
                return
        for fp in to_delete:
            fp.unlink(missing_ok=True)
        dirs = sorted(
            {d for d in self.src_dir.rglob("*") if d.is_dir()},
            key=lambda d: len(d.parts),
            reverse=True,
        )
        for d in dirs:
            try:
                d.rmdir()
            except OSError:
                pass
        print("Done.")

    @staticmethod
    def _is_already_compressed(info) -> bool:
        if info.kind == MediaKind.IMAGE:
            return info.path.suffix.lower() in COMPRESSED_IMAGE_SUFFIXES
        if info.kind == MediaKind.VIDEO:
            return info.video_codec in COMPRESSED_VIDEO_CODECS
        return False

    def move_compressed(self, auto_yes: bool = False):
        targets = []
        for fp in tqdm(list(self.src_dir.rglob("*"))):
            if not fp.is_file():
                continue
            info = probe(fp)
            if info.kind in TARGET_KINDS and self._is_already_compressed(info):
                targets.append(fp)

        print("Compressed files:")
        for fp in targets:
            print(self._rel(fp))
        if not targets:
            print("No compressed files.")
            return
        print()
        print("Count:", len(targets))
        print("Destination:", self.dst_dir)
        if not auto_yes:
            print()
            answer = input("Move? (y/other): ")
            if answer.strip().lower() != "y":
                print("Aborted.")
                return

        moved = skipped = 0
        for fp in tqdm(targets, desc="Move"):
            dst = self.dst_dir / self._rel(fp)
            if dst.exists():
                tqdm.write(
                    style(f"Skipped (same file on the destination): {dst}", fg="yellow")
                )
                skipped += 1
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(fp), str(dst))
            moved += 1
        self._remove_empty_dirs()
        print("Done. Count:", moved, ", Skipped:", skipped)

    def _remove_empty_dirs(self):
        dirs = sorted(
            {d for d in self.src_dir.rglob("*") if d.is_dir()},
            key=lambda d: len(d.parts),
            reverse=True,
        )
        for d in dirs:
            try:
                d.rmdir()
            except OSError:
                pass

    def run(self, skip_confirm: bool = False):
        todo = [fp for fp, done in self.scan() if not done]
        if not todo:
            print("No todo targets.")
            return
        if not skip_confirm:
            print()
            print("Destination:", self.dst_dir)
            print()
            if input("Start? (y/other) ").strip().lower() != "y":
                print("Aborted.")
                return

        for i, fp in enumerate(tqdm(todo, desc="Compress")):
            try:
                info = probe(fp)
                plan = decide(info)
                if plan.action == "skip":
                    continue
                dst = get_output_path(fp, plan, self.src_dir, self.dst_dir)
                execute(fp, dst, plan)
            except Exception as e:
                tqdm.write(style(f"{fp}: {e}", fg="red"))
            if i % 10 == 0:
                gc.collect()
        print()
        print("Done. Count:", len(todo))


def parse_args():
    parser = argparse.ArgumentParser(
        prog="Compress", description="Compress media files."
    )
    parser.add_argument("target_dir", type=str, help="Target directory path")
    parser.add_argument(
        "--mode",
        "-m",
        choices=["list-todo", "list-done", "status", "run", "clean", "move-compressed"],
        default="list-todo",
    )
    parser.add_argument("--skip-confirm", "-y", action="store_true")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    target_dir = Path(args.target_dir)
    if not target_dir.is_dir():
        print(f"Error: {target_dir} does not exist.", file=sys.stderr)
        sys.exit(1)

    manager = MediaBatchManager(target_dir)
    if args.mode == "list-todo":
        manager.list_todo()
    elif args.mode == "list-done":
        manager.list_done()
    elif args.mode == "status":
        manager.status()
    elif args.mode == "run":
        manager.run(skip_confirm=args.skip_confirm)
    elif args.mode == "clean":
        manager.clean(auto_yes=args.skip_confirm)
    elif args.mode == "move-compressed":
        manager.move_compressed(auto_yes=args.skip_confirm)
