#!/usr/bin/env python3
"""Convert a raw filesystem image (4K-aligned) to an Android sparse image (.simg).

Usage:
  raw2simg.py IN.img OUT.simg [--verify]

Zeros are emitted as CHUNK_TYPE_DONT_CARE (0xcac3) and non-zero runs as
CHUNK_TYPE_RAW (0xcac1, capped at 64 MiB per chunk for fastboot compatibility).
"""
import argparse
import hashlib
import os
import struct
import sys

SPARSE_HEADER_MAGIC = 0xED26FF3A
CHUNK_TYPE_RAW = 0xCAC1
CHUNK_TYPE_DONT_CARE = 0xCAC3
BLOCK_SIZE = 4096
MAX_RAW_BLOCKS = 16384  # 64 MiB per RAW chunk


def convert(in_path: str, out_path: str, verify: bool = False) -> None:
    """Convert raw image at in_path to Android sparse format at out_path."""
    total_bytes = os.path.getsize(in_path)
    if total_bytes == 0 or total_bytes % BLOCK_SIZE != 0:
        raise ValueError(f"Input size {total_bytes} must be a non-zero multiple of {BLOCK_SIZE}")
    total_blocks = total_bytes // BLOCK_SIZE

    zero_block = b"\x00" * BLOCK_SIZE
    chunks = []  # list of (chunk_type, block_count, start_block)

    src_hash = hashlib.sha256()
    with open(in_path, "rb") as fin:
        cur_type = None
        cur_start = 0
        cur_count = 0
        block_idx = 0
        # Read 4 MiB (1024 blocks) at a time for speed
        while True:
            buf = fin.read(1024 * BLOCK_SIZE)
            if not buf:
                break
            if verify:
                src_hash.update(buf)
            nblocks = len(buf) // BLOCK_SIZE
            mv = memoryview(buf)
            for i in range(nblocks):
                blk = mv[i * BLOCK_SIZE : (i + 1) * BLOCK_SIZE]
                btype = CHUNK_TYPE_DONT_CARE if blk == zero_block else CHUNK_TYPE_RAW
                if cur_type == btype and (btype != CHUNK_TYPE_RAW or cur_count < MAX_RAW_BLOCKS):
                    cur_count += 1
                else:
                    if cur_type is not None:
                        chunks.append((cur_type, cur_count, cur_start))
                    cur_type = btype
                    cur_start = block_idx
                    cur_count = 1
                block_idx += 1
        if cur_type is not None:
            chunks.append((cur_type, cur_count, cur_start))

    with open(in_path, "rb") as fin, open(out_path, "wb") as fout:
        fout.write(
            struct.pack(
                "<IHHHHIIII",
                SPARSE_HEADER_MAGIC,
                1,
                0,
                28,
                12,
                BLOCK_SIZE,
                total_blocks,
                len(chunks),
                0,
            )
        )
        for ctype, count, start_blk in chunks:
            byte_len = count * BLOCK_SIZE
            if ctype == CHUNK_TYPE_DONT_CARE:
                fout.write(struct.pack("<HHII", ctype, 0, count, 12))
            else:
                fout.write(struct.pack("<HHII", ctype, 0, count, 12 + byte_len))
                fin.seek(start_blk * BLOCK_SIZE)
                rem = byte_len
                while rem:
                    piece = fin.read(min(rem, 8 << 20))
                    if not piece:
                        raise EOFError("Unexpected EOF reading raw image")
                    fout.write(piece)
                    rem -= len(piece)

    out_bytes = os.path.getsize(out_path)
    print(f"wrote {out_path}: {out_bytes} bytes ({len(chunks)} chunks, {total_blocks} blocks)")

    if verify:
        verify_sparse(out_path, total_bytes, src_hash.hexdigest())


def verify_sparse(simg_path: str, expected_bytes: int, expected_sha256: str) -> None:
    """Decode Android sparse image and verify decoded length and SHA-256."""
    h = hashlib.sha256()
    decoded = 0
    with open(simg_path, "rb") as f:
        magic, major, minor, fh, ch, bs, total_blocks, total_chunks, _ = struct.unpack(
            "<IHHHHIIII", f.read(28)
        )
        assert magic == SPARSE_HEADER_MAGIC and major == 1 and minor == 0
        assert fh == 28 and ch == 12 and bs == BLOCK_SIZE
        assert total_blocks * bs == expected_bytes
        for _ in range(total_chunks):
            ctype, res, count, size = struct.unpack("<HHII", f.read(12))
            assert res == 0
            length = count * bs
            if ctype == CHUNK_TYPE_DONT_CARE:
                assert size == 12
                rem = length
                z = b"\x00" * min(8 << 20, rem)
                while rem:
                    n = min(rem, len(z))
                    h.update(z[:n])
                    rem -= n
            elif ctype == CHUNK_TYPE_RAW:
                assert size == 12 + length
                rem = length
                while rem:
                    data = f.read(min(rem, 8 << 20))
                    assert len(data) > 0
                    h.update(data)
                    rem -= len(data)
            else:
                raise ValueError(f"Unsupported chunk type {ctype:#x}")
            decoded += length
        assert decoded == expected_bytes
        assert f.read(1) == b""
    got = h.hexdigest()
    assert got == expected_sha256, f"SHA256 mismatch: {got} != {expected_sha256}"
    print(f"verified {simg_path}: {decoded} decoded bytes, sha256={got}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input_raw", help="Raw filesystem image (.img)")
    ap.add_argument("output_simg", help="Output Android sparse image (.simg)")
    ap.add_argument("--verify", action="store_true", help="Verify decoded SHA-256")
    args = ap.parse_args()
    convert(args.input_raw, args.output_simg, verify=args.verify)
    return 0


if __name__ == "__main__":
    sys.exit(main())
