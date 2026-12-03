#!/usr/bin/env python3
"""Penyalin entry berita bergambar — news-image-20261203.

Skrip kecil ini mengambil gambar koran satu halaman (``source.jpg``) yang
sudah dibuat sebelumnya, memeriksa isinya dengan teliti, lalu menyalinnya
apa adanya menjadi ``entry.png`` di folder keluaran.

Tidak ada unduhan, tidak ada acak, tidak ada jam: keluaran hanya bergantung
pada isi ``source.jpg`` dan pilihan folder keluaran.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
from pathlib import Path

# Gambar yang diharapkan: bujur sangkar 1024 piksel, di bawah satu mebibyte.
SIDE = 1024
LIMIT = 1_048_576
TARGET_HASH = "5e48d46dbfa7e52cf4d39d7230dbc5ae50eca27ba560943ebdde6d0ed3b378ff"
JPEG_OPEN = b"\xff\xd8\xff"
JPEG_CLOSE = b"\xff\xd9"


class GateFailure(Exception):
    """Dilempar saat gambar sumber tidak lolos salah satu pemeriksaan."""


def script_folder() -> Path:
    """Folder tempat berkas skrip ini tinggal."""
    return Path(__file__).resolve().parent


def digest_bytes(blob: bytes) -> str:
    """Sidik SHA-256 dari sekumpulan byte."""
    return hashlib.sha256(blob).hexdigest()


def read_jpeg_size(blob: bytes) -> tuple[int, int]:
    """Ambil lebar dan tinggi dari aliran JPEG dengan memindai markernya.

    Penanda dua byte diawali 0xFF; segmen yang membawa panjang dilewati,
    sampai ketemu Start Of Frame (0xC0..0xCF, kecuali 0xC4, 0xC8, 0xCC)
    yang menyimpan tinggi lalu lebar sebagai bilangan 16-bit.
    """
    if len(blob) < 4 or blob[:3] != JPEG_OPEN:
        raise GateFailure("bukan berkas JPEG (awalan SOI tidak ditemukan)")
    pos = 2
    while pos + 1 < len(blob):
        if blob[pos] != 0xFF:
            pos += 1
            continue
        marker = blob[pos + 1]
        if marker == 0xFF:
            # Byte isian 0xFF boleh muncul berulang sebelum marker asli;
            # geser satu posisi dan baca lagi, jangan tafsirkan sebagai segmen.
            pos += 1
            continue
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            pos += 2
            continue
        if marker == 0xD9:
            break
        if pos + 4 > len(blob):
            break
        span = (blob[pos + 2] << 8) | blob[pos + 3]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            if pos + 9 > len(blob):
                break
            tall = (blob[pos + 5] << 8) | blob[pos + 6]
            wide = (blob[pos + 7] << 8) | blob[pos + 8]
            return wide, tall
        pos += 2 + span
    raise GateFailure("bingkai SOF JPEG tidak ditemukan")


class ImageGate:
    """Pemeriksa gambar sumber sebelum disalin ke folder keluaran."""

    def __init__(self, origin: Path) -> None:
        self.origin = origin
        self.blob: bytes | None = None

    def load(self) -> bytes:
        """Baca seluruh isi gambar sumber ke memori."""
        if not self.origin.is_file():
            raise GateFailure(f"berkas sumber tidak ada: {self.origin}")
        data = self.origin.read_bytes()
        if len(data) > LIMIT:
            raise GateFailure(
                f"ukuran {len(data)} byte melebihi batas {LIMIT} byte"
            )
        self.blob = data
        return data

    def inspect(self) -> bytes:
        """Jalankan semua pemeriksaan; kembalikan isi bila semuanya lolos."""
        data = self.load()
        if not data.startswith(JPEG_OPEN):
            raise GateFailure("bukan berkas JPEG (awalan SOI tidak ditemukan)")
        if not data.endswith(JPEG_CLOSE):
            raise GateFailure("berkas JPEG terpotong (akhiran EOI tidak ditemukan)")
        wide, tall = read_jpeg_size(data)
        if (wide, tall) != (SIDE, SIDE):
            raise GateFailure(
                f"dimensi {wide}x{tall}, diharapkan {SIDE}x{SIDE}"
            )
        if digest_bytes(data) != TARGET_HASH:
            raise GateFailure("sha256 tidak cocok dengan yang diharapkan")
        return data


def resolve_target_folder(cli_dir: str | None) -> Path:
    """Tentukan folder keluaran: env, lalu argumen --out, lalu ./out/."""
    from_env = os.environ.get("MAKEFUN_OUTPUT_DIR", "")
    if from_env.strip():
        return Path(from_env)
    if cli_dir:
        return Path(cli_dir)
    return Path("out")


def copy_entry(data: bytes, folder: Path) -> Path:
    """Tulis salinan byte-per-byte sebagai entry.png di folder tujuan."""
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "entry.png"
    target.write_bytes(data)
    return target


def run_cli(argv: list[str] | None = None) -> int:
    """Titik masuk baris perintah; kembalikan kode keluar proses."""
    parser = argparse.ArgumentParser(
        description="Verifikasi source.jpg lalu salin sebagai entry.png."
    )
    parser.add_argument(
        "--out",
        default=None,
        help="folder keluaran (kalah dari $MAKEFUN_OUTPUT_DIR)",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="hanya periksa source.jpg, tanpa menulis apa pun",
    )
    opts = parser.parse_known_args(argv)[0]

    gate = ImageGate(script_folder() / "source.jpg")
    try:
        data = gate.inspect()
    except GateFailure as problem:
        print(f"FAIL: {problem}", file=sys.stderr)
        return 1

    if opts.verify:
        print(
            f"OK: source.jpg {SIDE}x{SIDE} JPEG, "
            f"{len(data)} bytes, sha256 {digest_bytes(data)}"
        )
        return 0

    target = copy_entry(data, resolve_target_folder(opts.out))
    print(f"wrote {target} ({len(data)} bytes, sha256 {digest_bytes(data)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(run_cli())
