#!/usr/bin/env python3
"""Fetch a few RadarScenes sequences without downloading the whole 11 GB zip.

The RadarScenes data set (CC BY-NC-SA 4.0, https://zenodo.org/record/4559821) is a
single 11 GB zip file.  Zenodo serves it with HTTP range requests, so this script
opens the zip remotely (only the central directory and the requested members are
transferred) and extracts data/sequences.json plus the chosen sequences.

Usage: fetch_sequences.py <out_dir> [sequence_name ...]   (default: sequence_1)
       fetch_sequences.py --list
"""
import argparse
import http.client
import io
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

DEFAULT_URL = "https://zenodo.org/records/4559821/files/RadarScenes.zip?download=1"


class HttpRangeFile(io.RawIOBase):
    """Seekable read-only file object backed by HTTP range requests."""

    def __init__(self, url):
        super().__init__()
        self.url = url
        self.pos = 0
        req = urllib.request.Request(url, headers={"Range": "bytes=0-0"})
        with urllib.request.urlopen(req, timeout=120) as resp:  # nosec B310 (fixed https URL)
            content_range = resp.headers["Content-Range"]
        if not content_range:
            raise RuntimeError("server does not support HTTP range requests")
        self.size = int(content_range.split("/")[-1])

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=io.SEEK_SET):
        if whence == io.SEEK_SET:
            self.pos = offset
        elif whence == io.SEEK_CUR:
            self.pos += offset
        else:
            self.pos = self.size + offset
        return self.pos

    def read(self, size=-1):
        if size is None or size < 0:
            size = self.size - self.pos
        size = min(size, self.size - self.pos)
        if size <= 0:
            return b""
        end = self.pos + size - 1
        for attempt in range(5):
            try:
                req = urllib.request.Request(self.url, headers={"Range": f"bytes={self.pos}-{end}"})
                with urllib.request.urlopen(req, timeout=300) as resp:  # nosec B310 (fixed https URL)
                    data = resp.read()
                break
            except (OSError, http.client.HTTPException) as err:
                print(f"[fetch] retry {attempt + 1} after {err}", file=sys.stderr)
        else:
            raise RuntimeError("download failed repeatedly")
        self.pos += len(data)
        return data

    def readinto(self, buffer):
        data = self.read(len(buffer))
        buffer[:len(data)] = data
        return len(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out_dir", nargs="?", type=Path)
    parser.add_argument("sequences", nargs="*")
    parser.add_argument("--list", action="store_true", help="list the sequences in the remote zip and exit")
    parser.add_argument("--url", default=DEFAULT_URL)
    args = parser.parse_args()

    remote = HttpRangeFile(args.url)
    with zipfile.ZipFile(remote) as archive:
        infos = archive.infolist()
        if args.list:
            sizes = {}
            for info in infos:
                parts = info.filename.split("/")
                if len(parts) >= 3 and parts[-3] == "data" or (len(parts) >= 2 and parts[-2].startswith("sequence_")):
                    key = parts[-2]
                    sizes[key] = sizes.get(key, 0) + info.file_size
            for info in infos[:20]:
                print(info.filename, info.file_size)
            for key, size in sorted(sizes.items()):
                print(f"{key}\t{size / 1e6:.1f} MB")
            return
        if args.out_dir is None:
            parser.error("out_dir is required")
        wanted = args.sequences or ["sequence_1"]
        selected = []
        for info in infos:
            parts = info.filename.rstrip("/").split("/")
            if info.is_dir():
                continue
            if parts[-1] == "sequences.json" and parts[-2] == "data":
                selected.append(info)
            elif len(parts) >= 2 and parts[-2] in wanted:
                selected.append(info)
        found = {Path(i.filename).parent.name for i in selected}
        missing = [s for s in wanted if s not in found]
        if missing:
            sys.exit(f"[fetch] sequences not found in archive: {missing}")
        for info in selected:
            parts = info.filename.split("/")
            rel = Path(*parts[parts.index("data"):])
            target = args.out_dir / rel
            if target.exists() and target.stat().st_size == info.file_size:
                print(f"[fetch] {rel} already present", flush=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            print(f"[fetch] {rel} ({info.file_size / 1e6:.1f} MB)", flush=True)
            with archive.open(info) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst, 8 * 1024 * 1024)


if __name__ == "__main__":
    main()
