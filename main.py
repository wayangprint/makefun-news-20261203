#!/usr/bin/env python3
"""Copy the bundled newspaper image to the make.fun output directory.

Entry point for the news-image-20261203 competition ("Sum up 3 December's
world news in one image"). The program ships one image, ``source.jpg``,
next to this script and copies it byte-for-byte to ``entry.png`` in the
output directory. Pure standard library, no network, no randomness,
no clock: two runs always produce identical bytes.

Usage:
    python3 main.py [--out DIR] [--verify]

Output directory precedence:
    1. $MAKEFUN_OUTPUT_DIR (when set and non-empty)
    2. --out DIR
    3. ./out/
"""

import argparse
import hashlib
import os
import shutil
import sys

EXPECTED_WIDTH = 1024
EXPECTED_HEIGHT = 1024
MAX_BYTES = 1048576  # 1 MiB
EXPECTED_DIGEST = (
    "5e48d46dbfa7e52cf4d39d7230dbc5ae50eca27ba560943ebdde6d0ed3b378ff"
)


class SourceError(Exception):
    """Raised when source.jpg fails any gate check."""


def here():
    """Directory holding this script (and source.jpg)."""
    return os.path.dirname(os.path.abspath(__file__))


def source_path():
    return os.path.join(here(), "source.jpg")


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def jpeg_dimensions(data):
    """Return (width, height) of a baseline JPEG, or None if unparseable.

    Walks the JPEG marker segments until a Start Of Frame marker
    (0xC0-0xCF except 0xC4, 0xC8, 0xCC) yields the dimensions.
    """
    if len(data) < 4 or data[0] != 0xFF or data[1] != 0xD8:
        return None
    pos = 2
    while pos + 1 < len(data):
        if data[pos] != 0xFF:
            return None
        marker = data[pos + 1]
        if marker == 0xD8 or marker == 0x01:
            pos += 2
            continue
        if marker == 0xD9:  # End Of Image
            return None
        if pos + 4 > len(data):
            return None
        length = (data[pos + 2] << 8) | data[pos + 3]
        if length < 2 or pos + 2 + length > len(data):
            return None
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            if length < 7:
                return None
            height = (data[pos + 5] << 8) | data[pos + 6]
            width = (data[pos + 7] << 8) | data[pos + 8]
            return (width, height)
        pos += 2 + length
    return None


def check_source():
    """Validate source.jpg against every gate rule.

    Returns a dict describing the file. Raises SourceError on failure.
    """
    path = source_path()
    if not os.path.isfile(path):
        raise SourceError("source.jpg not found next to main.py: %s" % path)
    with open(path, "rb") as handle:
        data = handle.read()
    size = len(data)
    if size > MAX_BYTES:
        raise SourceError(
            "source.jpg is %d bytes, over the 1 MiB limit" % size
        )
    if not data.startswith(b"\xff\xd8\xff"):
        raise SourceError("source.jpg is not a JPEG (bad SOI marker)")
    if not data.rstrip(b"\x00").endswith(b"\xff\xd9") and b"\xff\xd9" not in data[-2:]:
        raise SourceError("source.jpg has no JPEG end marker (EOI)")
    dims = jpeg_dimensions(data)
    if dims is None:
        raise SourceError("source.jpg dimensions could not be read")
    if dims != (EXPECTED_WIDTH, EXPECTED_HEIGHT):
        raise SourceError(
            "source.jpg is %dx%d, expected %dx%d"
            % (dims[0], dims[1], EXPECTED_WIDTH, EXPECTED_HEIGHT)
        )
    digest = hashlib.sha256(data).hexdigest()
    if digest != EXPECTED_DIGEST:
        raise SourceError(
            "source.jpg sha256 mismatch: got %s, expected %s"
            % (digest, EXPECTED_DIGEST)
        )
    return {
        "path": path,
        "size": size,
        "width": dims[0],
        "height": dims[1],
        "sha256": digest,
    }


def pick_output_dir(cli_out):
    """Resolve the output directory per the documented precedence."""
    env_out = os.environ.get("MAKEFUN_OUTPUT_DIR", "").strip()
    if env_out:
        return env_out
    if cli_out:
        return cli_out
    return os.path.join(here(), "out")


def build(cli_out):
    """Validate the source and copy it byte-for-byte to entry.png."""
    info = check_source()
    outdir = pick_output_dir(cli_out)
    os.makedirs(outdir, exist_ok=True)
    target = os.path.join(outdir, "entry.png")
    shutil.copyfile(info["path"], target)
    return target, info


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description="Copy source.jpg to entry.png in the output directory."
    )
    parser.add_argument(
        "--out",
        default=None,
        help="output directory (overridden by $MAKEFUN_OUTPUT_DIR)",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="check source.jpg only; write nothing and exit 0 on OK",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    try:
        if args.verify:
            info = check_source()
            print(
                "OK: source.jpg %dx%d JPEG, %d bytes, sha256 %s"
                % (info["width"], info["height"], info["size"], info["sha256"])
            )
            return 0
        target, info = build(args.out)
        print("wrote %s (%d bytes, sha256 %s)" % (target, info["size"], info["sha256"]))
        return 0
    except SourceError as exc:
        print("FAIL: %s" % exc, file=sys.stderr)
        return 1
    except OSError as exc:
        print("FAIL: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
