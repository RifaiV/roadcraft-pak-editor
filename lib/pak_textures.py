"""
PCT texture replacement for RoadCraft PAK files.

Chain: .texture.asset → .pct.resource (header) → .pct_mip blobs in client PAKs
(default_pct_*, default_tpl_*, scenes, etc.).
``app.settings`` provides ``get_backup_dir()`` / ``ensure_backup_dir()``.
"""
from __future__ import annotations

import datetime
import re
import struct
import sys
import zipfile
from pathlib import Path
from typing import Callable, Optional



def _backup_dir(create: bool = False) -> Path:
    """Backup folder from the app's settings (created when ``create`` is True)."""
    from app.settings import ensure_backup_dir, get_backup_dir

    return ensure_backup_dir() if create else get_backup_dir()


def _cached_zip(path):
    from lib.texture_loader import get_cached_zip

    return get_cached_zip(path)

# format → (label, bytes per 4×4 block)
_FORMAT_INFO = {
    0:  ("RGBA8 (raw BGRA)", 4),
    3:  ("R8 terrain data", 1),
    10: ("RG8 terrain atlas", 2),
    17: ("R8 alpha/font", 1),
    38: ("RGBA16 3D volume", 8),
    40: ("RGBA16 data (pivots)", 8),
    46: ("R8 game material", 1),
    49: ("BC1 (DXT1)", 8),
    50: ("BC3 (DXT5)", 16),
    51: ("BC7", 16),
    52: ("BC7", 16),
    55: ("RG8 height map", 2),
    12: ("BC1 (DXT1)", 8),
    13: ("BC1 (DXT1)", 8),
}

_BC1_FORMATS = frozenset((12, 13, 49))
_BC7_FORMATS = frozenset((51, 52))

# Formats encode_mip can write (RGBA8, BC1, BC3, BC7). Everything else is rejected
# before any PAK is touched.
_ENCODABLE_FORMATS = frozenset((0, 12, 13, 49, 50, 51, 52))

# Mip byte sizes for every format lib.texture_loader can decode (mirrors its
# _RGBA8/_RGBA16/_R8/_RG8/_BC1/_BC4 sets and FORMATS table).
_BYTES_PER_PIXEL = {
    0: 4, 22: 4, 54: 4,   # RGBA8
    38: 8, 40: 8,         # RGBA16
    3: 1, 17: 1, 46: 1,   # R8
    10: 2, 55: 2,         # RG8
}
_BYTES_PER_BLOCK = {
    12: 8, 13: 8, 49: 8,  # BC1
    37: 8,                # BC4
    50: 16,               # BC3
    36: 16,               # BC5
    51: 16, 52: 16,       # BC7
}


def _format_label(fmt: int) -> str:
    return _FORMAT_INFO.get(fmt, (f"unknown({fmt})", 16))[0]


def _unsupported_format_message(fmt: int) -> str:
    return (
        f"Texture format {fmt} ({_format_label(fmt)}) is not supported for replacement.\n"
        "Supported: RGBA8 (0), BC1 (12/13/49), BC3 (50), BC7 (51/52).\n"
        "No files were written."
    )


def _mip_byte_size(w: int, h: int, fmt: int) -> int | None:
    """Byte size of one 2D mip level, or None for formats with unknown layout."""
    bpp = _BYTES_PER_PIXEL.get(fmt)
    if bpp is not None:
        return w * h * bpp
    bpt = _BYTES_PER_BLOCK.get(fmt)
    if bpt is None:
        return None
    bw, bh = (w + 3) // 4, (h + 3) // 4
    return bw * bh * bpt


def _rgba_padded_array(img):
    """RGBA uint8 array padded (edge pixels repeated) to multiples of 4 for ISPC."""
    import numpy as np

    arr = np.asarray(img.convert("RGBA"), dtype=np.uint8)
    h, w = arr.shape[0], arr.shape[1]
    pw, ph = (w + 3) & ~3, (h + 3) & ~3
    if pw != w or ph != h:
        arr = np.pad(arr, ((0, ph - h), (0, pw - w), (0, 0)), mode="edge")
    return np.ascontiguousarray(arr), pw, ph


def _open_replacement_image(image_path: str):
    """Open the user's image, apply EXIF orientation, normalise to RGB/RGBA."""
    from PIL import Image, ImageOps

    img = Image.open(image_path)
    img = ImageOps.exif_transpose(img)
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA")
    return img


def encode_rgba8(image, target_w: int, target_h: int) -> bytes:
    from PIL import Image as _PIL

    img = image.resize((target_w, target_h), _PIL.LANCZOS)
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    return img.tobytes("raw", "BGRA")


def _rgb565(r: int, g: int, b: int) -> int:
    return ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)


def _lerp(c0: int, c1: int, t: float) -> int:
    return int(c0 + (c1 - c0) * t)


def _encode_bc1_block(pixels) -> bytes:
    rs = [p[0] for p in pixels]
    gs = [p[1] for p in pixels]
    bs = [p[2] for p in pixels]
    r0, r1 = min(rs), max(rs)
    g0, g1 = min(gs), max(gs)
    b0, b1 = min(bs), max(bs)
    if r0 == r1 and g0 == g1 and b0 == b1 and len(set(p[3] for p in pixels)) <= 1:
        c565 = _rgb565(r0, g0, b0)
        return struct.pack("<HH", c565, c565) + b"\x00\x00\x00\x00"
    c0, c1 = (r0, g0, b0), (r1, g1, b1)
    c0_565, c1_565 = _rgb565(*c0), _rgb565(*c1)
    if c0_565 < c1_565:
        c0, c1 = c1, c0
        c0_565, c1_565 = c1_565, c0_565
    pal = [c0, c1]
    if c0_565 > c1_565:
        pal.append(
            (
                _lerp(c0[0], c1[0], 1 / 3),
                _lerp(c0[1], c1[1], 1 / 3),
                _lerp(c0[2], c1[2], 1 / 3),
            )
        )
        pal.append(
            (
                _lerp(c0[0], c1[0], 2 / 3),
                _lerp(c0[1], c1[1], 2 / 3),
                _lerp(c0[2], c1[2], 2 / 3),
            )
        )
    else:
        pal.append(
            (
                _lerp(c0[0], c1[0], 1 / 2),
                _lerp(c0[1], c1[1], 1 / 2),
                _lerp(c0[2], c1[2], 1 / 2),
            )
        )
        pal.append((0, 0, 0))
    indices = 0
    for i in range(16):
        r, g, b = pixels[i][0], pixels[i][1], pixels[i][2]
        best_j, best_d = 0, 1e9
        for j in range(4):
            d = (r - pal[j][0]) ** 2 + (g - pal[j][1]) ** 2 + (b - pal[j][2]) ** 2
            if d < best_d:
                best_d, best_j = d, j
        indices |= best_j << (i * 2)
    return struct.pack("<HH", c0_565, c1_565) + struct.pack("<I", indices)


def encode_bc1(image, target_w: int, target_h: int) -> bytes:
    from PIL import Image as _PIL

    img = image.resize((target_w, target_h), _PIL.LANCZOS)
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    try:
        import ispc_texcomp as itc
        import numpy  # noqa: F401  (needed by _rgba_padded_array)
    except ImportError:
        itc = None  # pure-Python fallback below
    if itc is not None:
        try:
            arr, pw, ph = _rgba_padded_array(img)
            surf = itc.RGBASurface(arr, pw, ph)
            out = bytes(itc.compress_blocks_bc1(surf))
            need = (pw // 4) * (ph // 4) * 8
            if len(out) < need:
                raise ValueError(f"output too small: {len(out):,} bytes, need {need:,}")
        except Exception as e:
            raise RuntimeError(f"BC1 encoder (ispc-texcomp) failed: {e}") from e
        # ispc-texcomp 1.0.x returns a BC3-sized buffer (16 B/block) for BC1; only the
        # first 8 B/block are written, the rest is uninitialised memory.
        return out[:need]
    w, h = img.size
    pw, ph = (w + 3) & ~3, (h + 3) & ~3
    if pw != w or ph != h:
        pad = _PIL.new("RGBA", (pw, ph), (0, 0, 0, 0))
        pad.paste(img, (0, 0))
        img = pad
    rgba = img.convert("RGBA").load()
    out = bytearray()
    for by in range(0, ph, 4):
        for bx in range(0, pw, 4):
            px = []
            for py in range(4):
                for px_x in range(4):
                    ix, iy = bx + px_x, by + py
                    px.append(rgba[ix, iy] if ix < w and iy < h else (0, 0, 0, 0))
            out.extend(_encode_bc1_block(px))
    return bytes(out)


def _image_uses_alpha(img) -> bool:
    """True when the image has any non-opaque alpha (needs alpha BC7 modes)."""
    from PIL import Image as _PIL

    rgba = img.convert("RGBA")
    extrema = rgba.getchannel("A").getextrema()
    return extrema[0] < 255


def _verify_bc7_gpu_bytes(data: bytes, w: int, h: int) -> None:
    """Software-decode check — catches empty/truncated BC7 before writing to PAK."""
    import texture2ddecoder

    bw, bh = (w + 3) // 4, (h + 3) // 4
    need = bw * bh * 16
    if len(data) < need:
        raise RuntimeError(f"BC7 output too small: {len(data):,} bytes, need {need:,}")
    try:
        texture2ddecoder.decode_bc7(data[:need], w, h)
    except Exception as e:
        raise RuntimeError(f"BC7 blocks failed decode validation: {e}") from e


def encode_bc7(image, target_w: int, target_h: int) -> bytes:
    from PIL import Image as _PIL

    img = image.resize((target_w, target_h), _PIL.LANCZOS)
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    try:
        import ispc_texcomp as itc
        import numpy  # noqa: F401  (needed by _rgba_padded_array)
    except ImportError as e:
        raise RuntimeError(
            "ispc-texcomp is required for BC7 textures.\n"
            "Install:  pip install ispc-texcomp numpy"
        ) from e
    profile = "alpha_slow" if _image_uses_alpha(img) else "slow"
    try:
        arr, pw, ph = _rgba_padded_array(img)
        surf = itc.RGBASurface(arr, pw, ph)
        prof = itc.BC7EncSettings.from_profile(profile)
        out = bytes(itc.compress_blocks_bc7(surf, prof))
    except Exception as e:
        raise RuntimeError(f"BC7 encoder (ispc-texcomp) failed: {e}") from e
    _verify_bc7_gpu_bytes(out, target_w, target_h)
    return out


def encode_bc3(image, target_w: int, target_h: int) -> bytes:
    from PIL import Image as _PIL

    img = image.resize((target_w, target_h), _PIL.LANCZOS)
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    try:
        import ispc_texcomp as itc
        import numpy  # noqa: F401  (needed by _rgba_padded_array)
    except ImportError:
        return _encode_bc3_python(img, target_w, target_h)
    try:
        arr, pw, ph = _rgba_padded_array(img)
        surf = itc.RGBASurface(arr, pw, ph)
        return bytes(itc.compress_blocks_bc3(surf))
    except Exception as e:
        raise RuntimeError(f"BC3 encoder (ispc-texcomp) failed: {e}") from e


def _encode_bc3_python(img, w: int, h: int) -> bytes:
    pw, ph = (w + 3) & ~3, (h + 3) & ~3
    if pw != w or ph != h:
        from PIL import Image as _PIL

        pad = _PIL.new("RGBA", (pw, ph), (0, 0, 0, 0))
        pad.paste(img, (0, 0))
        img = pad
    pixels = list(img.getdata())
    out = bytearray()

    def _pack565(r, g, b):
        return ((r >> 3) << 11) | ((g >> 2) << 5) | (b >> 3)

    def _unpack565(c):
        return ((c >> 11) << 3), (((c >> 5) & 0x3F) << 2), ((c & 0x1F) << 3)

    for by in range(0, ph, 4):
        for bx in range(0, pw, 4):
            blk = [pixels[(by + y) * pw + (bx + x)] for y in range(4) for x in range(4)]
            alphas = [p[3] for p in blk]
            a0, a1 = max(alphas), min(alphas)
            if a0 == a1:
                ref_a = [a0] * 8
            else:
                ref_a = [
                    a0,
                    a1,
                    (6 * a0 + a1 + 3) // 7,
                    (5 * a0 + 2 * a1 + 3) // 7,
                    (4 * a0 + 3 * a1 + 3) // 7,
                    (3 * a0 + 4 * a1 + 3) // 7,
                    (2 * a0 + 5 * a1 + 3) // 7,
                    (a0 + 6 * a1 + 3) // 7,
                ]
            idx = 0
            for i, a in enumerate(alphas):
                idx |= min(range(8), key=lambda k, a=a: abs(ref_a[k] - a)) << (i * 3)
            alpha_b = bytes((idx >> (8 * i)) & 0xFF for i in range(6))
            rs, gs, bs = [p[0] for p in blk], [p[1] for p in blk], [p[2] for p in blk]
            c0 = _pack565(max(rs), max(gs), max(bs))
            c1 = _pack565(min(rs), min(gs), min(bs))
            if c0 <= c1:
                c0, c1 = max(c0, c1), min(c0, c1)
            if c0 == c1:
                c0 = min(c0 + 1, 0xFFFF)
            r0, g0, b0 = _unpack565(c0)
            r1, g1, b1 = _unpack565(c1)
            cols = [
                (r0, g0, b0),
                (r1, g1, b1),
                ((2 * r0 + r1) // 3, (2 * g0 + g1) // 3, (2 * b0 + b1) // 3),
                ((r0 + 2 * r1) // 3, (g0 + 2 * g1) // 3, (b0 + 2 * b1) // 3),
            ]
            ci = 0
            for i, (r, g, b) in enumerate((p[0], p[1], p[2]) for p in blk):
                ci |= min(
                    range(4),
                    key=lambda k, r=r, g=g, b=b: (r - cols[k][0]) ** 2
                    + (g - cols[k][1]) ** 2
                    + (b - cols[k][2]) ** 2,
                ) << (i * 2)
            out += bytes([a0, a1]) + alpha_b + struct.pack("<HHI", c0, c1, ci)
    return bytes(out)


def encode_mip(image, mip_w: int, mip_h: int, fmt: int) -> bytes:
    if fmt not in _ENCODABLE_FORMATS:
        raise RuntimeError(_unsupported_format_message(fmt))
    if fmt == 0:
        return encode_rgba8(image, mip_w, mip_h)
    if fmt in _BC7_FORMATS:
        return encode_bc7(image, mip_w, mip_h)
    if fmt in _BC1_FORMATS:
        return encode_bc1(image, mip_w, mip_h)
    return encode_bc3(image, mip_w, mip_h)  # fmt 50


# ---------------------------------------------------------------------------
# Descriptor helpers
# ---------------------------------------------------------------------------


def _parse_pct_resource(text: str, vfs_path: str) -> dict:
    from lib.texture_loader import parse_meta

    hdr, mips = parse_meta(text)
    # Prefer header: block (engine stores sx/sy/format there)
    in_header = False
    for line in text.splitlines():
        s = line.strip()
        if s == "header:":
            in_header = True
            continue
        if in_header:
            if s and not line.startswith(" ") and not line.startswith("\t"):
                in_header = False
                continue
            m = re.match(r"(?:\s*)(\w+):\s*(\d+)", line)
            if m and m.group(1) in ("sx", "sy", "sz", "format", "nMipMap", "faceSize", "size"):
                hdr[m.group(1)] = int(m.group(2))
    if not mips:
        n = max(1, int(hdr.get("nMipMap", 1) or 1))
        base = vfs_path.split("/")[-1].replace(".pct.resource", "")
        mips = [f"{base}_{i}.pct_mip" for i in range(n)]
    return {
        "sx": hdr.get("sx"),
        "sy": hdr.get("sy"),
        "sz": hdr.get("sz", 1),
        "format": hdr.get("format", 50),
        "nMipMap": hdr.get("nMipMap"),
        "mipMaps": mips,
        "_vfs_path": vfs_path,
        "_raw_text": text,
    }


_mip_index_cache: dict[str, dict[str, Path]] = {}
_pct_resource_cache: dict[str, dict] = {}


def clear_pak_texture_caches() -> None:
    """Drop cached mip index and .pct.resource parses (call when game dir changes)."""
    _mip_index_cache.clear()
    _pct_resource_cache.clear()


def build_mip_index(game_root: Path) -> dict[str, Path]:
    """Map VFS .pct_mip path → on-disk PAK (all client default*/scenes archives)."""
    key = str(Path(game_root).resolve())
    cached = _mip_index_cache.get(key)
    if cached is not None:
        return cached
    index: dict[str, Path] = {}
    client = game_root / "paks" / "client"
    if not client.exists():
        _mip_index_cache[key] = index
        return index
    pak_paths: list[Path] = []
    default_dir = client / "default"
    if default_dir.is_dir():
        pak_paths.extend(sorted(default_dir.glob("default*.pak")))
        scenes = default_dir / "scenes"
        if scenes.is_dir():
            pak_paths.extend(sorted(scenes.glob("*.pak")))
    for pak_path in pak_paths:
        if ".cache" in pak_path.name.lower():
            continue
        try:
            with zipfile.ZipFile(pak_path) as z:
                for name in z.namelist():
                    if name.endswith(".pct_mip"):
                        index.setdefault(name, pak_path)
        except (OSError, zipfile.BadZipFile) as e:
            # Its mips will be reported missing; say why instead of failing silently.
            print(f"[pak_textures] cannot index {pak_path.name}: {e}", file=sys.stderr)
            continue
    _mip_index_cache[key] = index
    return index


def mip_entry_candidates(pct_vfs: str, mip_name: str) -> list[str]:
    """Possible ZIP entry paths for a mip (layout varies by package type)."""
    base = "/".join(pct_vfs.split("/")[:-1])
    out = [f"{base}/{mip_name}" if base else mip_name]
    if not pct_vfs.endswith(".pct.resource"):
        return out
    stem = pct_vfs.split("/")[-1].replace(".pct.resource", "")
    parent = "/".join(pct_vfs.split("/")[:-1])
    if parent.endswith(".asset"):
        pass
    else:
        out.append(f"{parent}.asset/{mip_name}")
        out.append(f"{parent}/{stem}.asset/{mip_name}")
    seen: set[str] = set()
    unique: list[str] = []
    for p in out:
        if p not in seen:
            seen.add(p)
            unique.append(p)
    return unique


def find_mip_in_paks(
    mip_name: str,
    pct_vfs: str,
    game_root: Path,
    mip_index: dict[str, Path],
) -> tuple[Optional[Path], Optional[str]]:
    for entry in mip_entry_candidates(pct_vfs, mip_name):
        pak = mip_index.get(entry)
        if pak is not None:
            return pak, entry
    return None, None


_MISSING = object()  # negative-cache marker for descriptors that do not exist


def load_pct_resource(pct_resource_vfs_path: str, game_root: Path) -> Optional[dict]:
    key = f"{Path(game_root).resolve()}::{pct_resource_vfs_path}"
    cached = _pct_resource_cache.get(key)
    if cached is _MISSING:
        return None
    if cached is not None:
        return cached
    res_pak = game_root / "paks" / "client" / "resources.pak"
    if not res_pak.exists():
        return None
    try:
        z = _cached_zip(res_pak)
        try:
            raw = z.read(pct_resource_vfs_path)  # dict lookup, not a namelist() scan
        except KeyError:
            _pct_resource_cache[key] = _MISSING
            return None
        text = raw.decode("utf-8", errors="replace")
        info = _parse_pct_resource(text, pct_resource_vfs_path)
        if info is not None:
            _pct_resource_cache[key] = info
        return info
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        print(f"[pak_textures] load_pct_resource({pct_resource_vfs_path}): {e}", file=sys.stderr)
        return None


def linkpct_from_package_path(package_path: str, game_root: Path) -> Optional[str]:
    """Resolve linkPct VFS path from a texture package path (build_index key)."""
    res_pak = game_root / "paks" / "client" / "resources.pak"
    if not res_pak.exists():
        return None
    name = package_path.rstrip("/").split("/")[-1]
    asset_dir = f"{package_path}.asset"
    tex_asset = f"{asset_dir}/{name}.texture.asset"
    try:
        try:
            raw = _cached_zip(res_pak).read(tex_asset)
        except KeyError:
            return None
        text = raw.decode("utf-8", errors="replace")
        m = re.search(r"linkPct:\s*res://(\S+)", text)
        return m.group(1) if m else None
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        print(f"[pak_textures] linkpct_from_package_path({package_path}): {e}", file=sys.stderr)
        return None


def resolve_mip_pak_entries(pct_info: dict) -> list[tuple[str, str]]:
    vfs = pct_info.get("_vfs_path", "")
    return [(vfs, m) for m in pct_info.get("mipMaps", [])]


def find_mip_in_pct_paks(full_entry_path: str, game_root: Path) -> Optional[Path]:
    """Backward-compatible lookup (used by main.py dialogs)."""
    idx = build_mip_index(game_root)
    return idx.get(full_entry_path)


def _mip_rgba_sizes(sx: int, sy: int, mip_count: int) -> list[int]:
    return [max(1, sx >> i) * max(1, sy >> i) * 4 for i in range(mip_count)]


def verify_texture_consistency(linkpct_vfs: str, game_root: Path) -> tuple[bool, str]:
    """Ensure .pct.resource format/sizes match actual .pct_mip bytes in PAKs."""
    info = load_pct_resource(linkpct_vfs, game_root)
    if not info:
        return False, "Cannot read .pct.resource"
    sx, sy = info.get("sx"), info.get("sy")
    fmt = int(info.get("format", 50))
    if not sx or not sy:
        return False, "Missing sx/sy in descriptor"
    # Unknown formats and volume textures have no known per-mip size: report that
    # instead of a false "broken PAK" alarm. Callers reject unsupported formats.
    if _mip_byte_size(1, 1, fmt) is None or int(info.get("sz") or 1) > 1:
        return True, (
            f"Unsupported format {fmt} ({_format_label(fmt)}): mip size check skipped"
        )
    idx = build_mip_index(game_root)
    pct_vfs = info.get("_vfs_path", linkpct_vfs)
    for i, mip_name in enumerate(info.get("mipMaps", [])):
        mw, mh = max(1, sx >> i), max(1, sy >> i)
        pak, entry = find_mip_in_paks(mip_name, pct_vfs, game_root, idx)
        if not pak or not entry:
            return False, f"Mip missing in PAK: {mip_name}"
        actual = _cached_zip(pak).getinfo(entry).file_size
        expected = _mip_byte_size(mw, mh, fmt)
        if actual != expected:
            return False, (
                f"Descriptor/format mismatch on {mip_name}:\n"
                f"  descriptor format {fmt} expects {expected:,} bytes\n"
                f"  PAK mip file has {actual:,} bytes\n"
                "This mismatch crashes the game — run Replace Texture again or restore backups."
            )
    return True, "OK"


def repair_descriptor_for_current_mips(linkpct_vfs: str, game_root: Path) -> tuple[bool, str]:
    """Fix .pct.resource when mips were written as RGBA but header still says BC7."""
    info = load_pct_resource(linkpct_vfs, game_root)
    if not info:
        return False, "Cannot read .pct.resource"
    sx, sy = info.get("sx"), info.get("sy")
    fmt = int(info.get("format", 50))
    if fmt not in _BC7_FORMATS:
        return False, "Descriptor is not BC7 — no repair needed"
    idx = build_mip_index(game_root)
    pct_vfs = info.get("_vfs_path", linkpct_vfs)
    mip_maps = info.get("mipMaps", [])
    if not mip_maps:
        return False, "No mipMaps in descriptor"
    rgba_expected = _mip_rgba_sizes(sx, sy, len(mip_maps))[0]
    pak, entry = find_mip_in_paks(mip_maps[0], pct_vfs, game_root, idx)
    if not pak or not entry:
        return False, "Cannot find mip in PAK"
    actual = _cached_zip(pak).getinfo(entry).file_size
    if actual != rgba_expected:
        return False, (
            f"Mip size {actual:,} does not match RGBA expectation {rgba_expected:,} — "
            "restore from pak_backups/ instead."
        )
    raw = info.get("_raw_text", "")
    new_pct = patch_pct_resource_for_rgba(raw, sx, sy, len(mip_maps))
    res_pak = game_root / "paks" / "client" / "resources.pak"
    from lib.texture_loader import rebuild_pak, remove_pak_sidecar_cache

    rebuild_pak(res_pak, {pct_vfs: new_pct.encode("utf-8")}, validate_sizes=False)
    remove_pak_sidecar_cache(res_pak)
    ok, msg = verify_texture_consistency(linkpct_vfs, game_root)
    return (ok, "Descriptor repaired (BC7→RGBA)." if ok else msg)


def patch_pct_resource_for_rgba(text: str, sx: int, sy: int, mip_count: int) -> str:
    """Rewrite .pct.resource header for uncompressed BGRA (format 0).

    The viewer can decode ISPC BC7, but RoadCraft's GPU path often crashes on
    runtime-recompressed BC7. Format 0 matches other in-game RGBA textures.
    """
    had_crlf = "\r\n" in text
    norm = text.replace("\r\n", "\n")

    sizes = _mip_rgba_sizes(sx, sy, mip_count)
    face_size = sum(sizes) if mip_count > 1 else sizes[0]

    norm = re.sub(r"(\n  format:)\s*\d+", r"\g<1> 0", norm, count=1)
    norm = re.sub(r"(\n  faceSize:)\s*\d+", rf"\g<1> {face_size}", norm, count=1)
    norm = re.sub(r"(\n  size:)\s*\d+", rf"\g<1> {face_size}", norm, count=1)

    offset = 0
    mip_lines: list[str] = []
    for sz in sizes:
        mip_lines.append(f"  - offset: {offset}")
        mip_lines.append(f"    size: {sz}")
        offset += sz
    mip_block = "  mipLevel:\n" + "\n".join(mip_lines) + "\n"
    norm, n = re.subn(
        r"  mipLevel:\n(?:  - offset: \d+\n    size: \d+\n)+",
        mip_block,
        norm,
        count=1,
    )
    if n == 0:
        norm = re.sub(r"(\n  mipLevel:\s*\n)", mip_block, norm, count=1)

    return norm.replace("\n", "\r\n") if had_crlf else norm


def _is_minimap_texture(pct_vfs: str) -> bool:
    return "/minimaps/" in pct_vfs.replace("\\", "/").lower()


def _rollback_written(written: list[tuple[Path, Path]]) -> str:
    """Restore every rewritten PAK from its backup (newest first). Returns a note for the user.

    Uses temp file + os.replace, never an in-place copy over the PAK.
    """
    if not written:
        return "No PAK was modified."
    from lib.texture_loader import (
        close_all_pak_handles,
        remove_pak_sidecar_cache,
        restore_pak_from_backup,
    )

    close_all_pak_handles()
    failed: list[str] = []
    for pak_path, bak in reversed(written):
        try:
            restore_pak_from_backup(bak, pak_path, validate=False)
            remove_pak_sidecar_cache(pak_path)
        except Exception as e:
            failed.append(f"  {pak_path.name}: {e}\n    backup: {bak}")
    if failed:
        return (
            "Rollback FAILED for:\n" + "\n".join(failed)
            + "\nRestore these PAKs from the backups above before launching the game."
        )
    return "Changes were rolled back."


# ---------------------------------------------------------------------------
# Replacement pipeline
# ---------------------------------------------------------------------------


def replace_texture(
    linkpct_vfs: str,
    image_path: str,
    game_root: Path,
    *,
    progress_cb: Optional[Callable[[str], None]] = None,
) -> tuple[bool, str]:
    def _log(msg: str) -> None:
        if not progress_cb:
            return
        safe = (
            msg.replace("\u2192", "->")
            .replace("\u00d7", "x")
            .replace("\u2026", "...")
        )
        try:
            progress_cb(safe)
        except UnicodeEncodeError:
            progress_cb(safe.encode("ascii", "replace").decode("ascii"))

    from lib.texture_loader import set_game_dir

    set_game_dir(game_root)

    try:
        from PIL import Image  # noqa: F401
    except ImportError:
        return False, "Pillow is not installed.\nRun: pip install Pillow"

    try:
        img = _open_replacement_image(image_path)
    except Exception as e:
        return False, f"Cannot open image: {e}"

    _log("Reading texture descriptor...")
    pct_info = load_pct_resource(linkpct_vfs, game_root)
    if not pct_info:
        return False, (
            f"Cannot find .pct.resource at '{linkpct_vfs}' in resources.pak.\n"
            "Set the correct game folder in the viewer."
        )

    sx, sy = pct_info.get("sx"), pct_info.get("sy")
    fmt = int(pct_info.get("format", 50))
    if fmt not in _ENCODABLE_FORMATS:
        return False, _unsupported_format_message(fmt)

    ok, vmsg = verify_texture_consistency(linkpct_vfs, game_root)
    if not ok:
        backup_dir = _backup_dir()
        return False, (
            f"PAK files are in a broken state (game will crash on launch):\n\n{vmsg}\n\n"
            "To repair: restore the matching backup (Backups / Restore in the editor), or use Steam:\n"
            "RoadCraft > Properties > Installed Files > \"Verify integrity of game files\".\n"
            "Then close RoadCraft and retry.\n\n"
            f"Backups folder:\n  {backup_dir}"
        )

    if not sx or not sy:
        return False, "Cannot read texture dimensions from .pct.resource."

    fmt_label = _FORMAT_INFO.get(fmt, (f"unknown({fmt})", 16))[0]
    pct_vfs = pct_info.get("_vfs_path", linkpct_vfs)
    raw_pct_text = pct_info.get("_raw_text", "")

    # BC7 minimaps must keep format 52 in resources.pak — switching to RGBA (format 0)
    # crashes the game on startup. ISPC BC7 may still crash when opening the map screen.
    is_minimap = _is_minimap_texture(pct_vfs)
    use_rgba = False
    encode_fmt = fmt
    if is_minimap and fmt in _BC7_FORMATS:
        _log(
            f"Texture: {sx}x{sy}  minimap BC7 (format {fmt}) — "
            "descriptor left unchanged; close RoadCraft first"
        )
    else:
        _log(f"Texture: {sx}x{sy}  format: {fmt_label} (native GPU blocks)")

    mip_entries = resolve_mip_pak_entries(pct_info)
    if not mip_entries:
        return False, "No mipMaps listed in .pct.resource."

    _log("Indexing mip archives...")
    mip_index = build_mip_index(game_root)

    _log(f"Encoding {len(mip_entries)} mip level(s)...")
    replacements: dict[tuple[Path, str], bytes] = {}
    missing: list[str] = []

    for level_idx, (_, mip_name) in enumerate(mip_entries):
        mip_w = max(1, sx >> level_idx)
        mip_h = max(1, sy >> level_idx)

        _log(f"  Mip {level_idx}: {mip_name}  ({mip_w}x{mip_h})")

        try:
            encoded = encode_mip(img, mip_w, mip_h, encode_fmt)
        except RuntimeError as e:
            return False, str(e)

        pak_path, full_entry = find_mip_in_paks(
            mip_name, pct_vfs, game_root, mip_index,
        )
        if pak_path is None or full_entry is None:
            missing.append(mip_name)
            _log("    not found in any client PAK")
            continue

        expected = _mip_byte_size(mip_w, mip_h, encode_fmt)
        if not use_rgba:
            orig_size = _cached_zip(pak_path).getinfo(full_entry).file_size
            if len(encoded) != orig_size:
                return False, (
                    f"Encoded mip size mismatch for {mip_name}:\n"
                    f"  encoded {len(encoded):,} bytes, PAK has {orig_size:,}\n"
                    f"  expected {expected:,} for {mip_w}x{mip_h} {fmt_label}\n\n"
                    "No files were written. Restore from pak_backups/ if the game already crashes."
                )
        if len(encoded) != expected:
            return False, (
                f"Internal size error for {mip_name}: got {len(encoded):,}, "
                f"expected {expected:,} for {encode_fmt}."
            )

        replacements[(pak_path, full_entry)] = encoded

    if missing or len(replacements) != len(mip_entries):
        return False, (
            "Cannot replace texture safely — not all mip files were found.\n"
            f"  Found: {len(replacements)} / {len(mip_entries)}\n"
            + ("\n  Missing:\n" + "\n".join(f"    • {m}" for m in missing[:12]) if missing else "")
            + "\n\nUse Replace Texture on the .texture.asset entry, not .pct.resource.\n"
            "Do not use Replace File with a PNG on descriptor files."
        )

    from lib.texture_loader import (
        clear_game_pak_caches,
        close_all_pak_handles,
        copy_pak_backup,
        logical_pak_name_from_path,
        pak_name_to_backup_tag,
        rebuild_pak,
        remove_pak_sidecar_cache,
    )

    close_all_pak_handles()

    backup_dir = _backup_dir(create=True)

    by_pak: dict[Path, dict[str, bytes]] = {}
    for (pak_path, entry), data in replacements.items():
        by_pak.setdefault(pak_path, {})[entry] = data

    # One timestamp per operation so the backup manager can group related backups.
    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    res_pak = game_root / "paks" / "client" / "resources.pak"
    descriptor_note = ""
    validate_mip_sizes = not use_rgba

    patched = []
    written: list[tuple[Path, Path]] = []
    try:
        if use_rgba and raw_pct_text and res_pak.exists():
            _log("Updating .pct.resource descriptor (BC7 -> RGBA)...")
            new_pct = patch_pct_resource_for_rgba(
                raw_pct_text, sx, sy, len(mip_entries),
            )
            res_tag = pak_name_to_backup_tag("resources.pak")
            res_bak_path = backup_dir / f"{res_tag}@{ts}.bak"
            copy_pak_backup(res_pak, res_bak_path)
            rebuild_pak(
                res_pak,
                {pct_vfs: new_pct.encode("utf-8")},
                validate_sizes=False,
            )
            written.append((res_pak, res_bak_path))
            remove_pak_sidecar_cache(res_pak)
            descriptor_note = "\nDescriptor: format 0 (RGBA) in resources.pak"

        for pak_path, entry_map in by_pak.items():
            _log(f"Patching {pak_path.name}...")
            tag = pak_name_to_backup_tag(logical_pak_name_from_path(pak_path))
            bak = backup_dir / f"{tag}@{ts}.bak"
            copy_pak_backup(pak_path, bak)
            rebuild_pak(pak_path, entry_map, validate_sizes=validate_mip_sizes)
            written.append((pak_path, bak))
            remove_pak_sidecar_cache(pak_path)
            patched.append(pak_path.name)
    except Exception as e:
        return False, (
            f"Failed to patch PAK: {e}\n"
            "Close RoadCraft before replacing.\n"
            + _rollback_written(written)
        )

    ok, vmsg = verify_texture_consistency(linkpct_vfs, game_root)
    if not ok:
        return False, (
            f"Post-replace verification failed:\n{vmsg}\n" + _rollback_written(written)
        )

    n_cache = clear_game_pak_caches(game_root)
    out_fmt = "RGBA8" if use_rgba else fmt_label

    return True, (
        f"Texture replaced: {sx}x{sy}  {out_fmt}\n"
        f"Mips updated: {len(replacements)} / {len(mip_entries)}\n"
        f"PAKs: {', '.join(patched)}{descriptor_note}\n"
        f"Cleared {n_cache} .pak.cache file(s)\n"
        f"Backups: {backup_dir}"
    )


def replace_textures_batch(
    linkpct_vfs_list: list[str],
    image_path: str,
    game_root: Path,
    *,
    progress_cb: Optional[Callable[[str, int, int], None]] = None,
    cancel_cb: Optional[Callable[[], bool]] = None,
) -> tuple[int, int, list[tuple[str, str]], str]:
    """Apply one image to many textures: encode mips once per size/format, patch each PAK once."""

    def _log(msg: str, cur: int = 0, total: int = 0) -> None:
        if progress_cb:
            progress_cb(msg, cur, total)

    def _canceled() -> bool:
        return bool(cancel_cb and cancel_cb())

    from lib.texture_loader import (
        clear_game_pak_caches,
        close_all_pak_handles,
        copy_pak_backup,
        logical_pak_name_from_path,
        pak_name_to_backup_tag,
        rebuild_pak,
        remove_pak_sidecar_cache,
        set_game_dir,
    )

    set_game_dir(game_root)

    try:
        from PIL import Image  # noqa: F401
    except ImportError:
        return 0, len(linkpct_vfs_list), [], "Pillow is not installed.\nRun: pip install Pillow"

    try:
        img = _open_replacement_image(image_path)
    except Exception as e:
        return 0, len(linkpct_vfs_list), [], f"Cannot open image: {e}"

    total = len(linkpct_vfs_list)
    if total == 0:
        return 0, 0, [], "No textures to replace."

    _log("Indexing mip archives (once)...", 0, total)
    mip_index = build_mip_index(game_root)

    if linkpct_vfs_list:
        ok, vmsg = verify_texture_consistency(linkpct_vfs_list[0], game_root)
        if not ok:
            backup_dir = _backup_dir()
            return (
                0,
                total,
                [],
                f"PAK files are in a broken state (game will crash on launch):\n\n{vmsg}\n\n"
                f"Restore from pak_backups/ then close RoadCraft and retry.\n\nBackups:\n  {backup_dir}",
            )

    # Load descriptors; group by (sx, sy, format, mip_count) for shared encoding.
    tex_infos: list[tuple[str, dict]] = []
    failures: list[tuple[str, str]] = []
    for i, vfs in enumerate(linkpct_vfs_list):
        if _canceled():
            return 0, total, failures, "Canceled before encoding."
        name = vfs.split("/")[-1]
        _log(f"Reading descriptors {i + 1}/{total} — {name}", i, total)
        info = load_pct_resource(vfs, game_root)
        if not info:
            failures.append((name, "Cannot read .pct.resource"))
            continue
        sx, sy = info.get("sx"), info.get("sy")
        fmt = int(info.get("format", 50))
        if not sx or not sy:
            failures.append((name, "Missing sx/sy in descriptor"))
            continue
        if fmt not in _ENCODABLE_FORMATS:
            failures.append((name, f"Format {fmt} ({_format_label(fmt)}) not supported"))
            continue
        if _is_minimap_texture(info.get("_vfs_path", vfs)):
            failures.append((name, "Minimap textures cannot be batch-replaced"))
            continue
        mip_entries = resolve_mip_pak_entries(info)
        if not mip_entries:
            failures.append((name, "No mipMaps in descriptor"))
            continue
        tex_infos.append((vfs, info))

    if not tex_infos:
        return 0, total, failures, "No valid textures to replace."

    encode_groups: dict[tuple[int, int, int, int], list[bytes]] = {}
    group_keys: dict[str, tuple[int, int, int, int]] = {}

    for vfs, info in tex_infos:
        sx, sy = info["sx"], info["sy"]
        fmt = int(info.get("format", 50))
        n_mips = len(info.get("mipMaps", []))
        key = (sx, sy, fmt, n_mips)
        group_keys[vfs] = key

    unique_groups = list(dict.fromkeys(group_keys.values()))
    for gi, key in enumerate(unique_groups):
        if _canceled():
            return 0, total, failures, "Canceled during encoding."
        sx, sy, fmt, n_mips = key
        fmt_label = _FORMAT_INFO.get(fmt, (f"unknown({fmt})", 16))[0]
        _log(
            f"Encoding mips {gi + 1}/{len(unique_groups)} — {sx}x{sy} {fmt_label}",
            gi,
            len(unique_groups),
        )
        encoded_mips: list[bytes] = []
        for level_idx in range(n_mips):
            mip_w = max(1, sx >> level_idx)
            mip_h = max(1, sy >> level_idx)
            try:
                encoded_mips.append(encode_mip(img, mip_w, mip_h, fmt))
            except RuntimeError as e:
                return 0, total, failures, str(e)
        encode_groups[key] = encoded_mips

    by_pak: dict[Path, dict[str, bytes]] = {}
    ok_paths: list[str] = []

    for i, (vfs, info) in enumerate(tex_infos):
        if _canceled():
            return 0, total, failures, "Canceled before patching."
        name = vfs.split("/")[-1]
        _log(f"Mapping {i + 1}/{len(tex_infos)} — {name}", i, len(tex_infos))
        sx, sy = info["sx"], info["sy"]
        fmt = int(info.get("format", 50))
        pct_vfs = info.get("_vfs_path", vfs)
        encoded_mips = encode_groups[group_keys[vfs]]
        mip_names = info.get("mipMaps", [])
        missing: list[str] = []
        local_repl: dict[tuple[Path, str], bytes] = {}

        for level_idx, mip_name in enumerate(mip_names):
            mip_w = max(1, sx >> level_idx)
            mip_h = max(1, sy >> level_idx)
            encoded = encoded_mips[level_idx]
            pak_path, full_entry = find_mip_in_paks(
                mip_name, pct_vfs, game_root, mip_index,
            )
            if pak_path is None or full_entry is None:
                missing.append(mip_name)
                continue
            expected = _mip_byte_size(mip_w, mip_h, fmt)
            if len(encoded) != expected:
                failures.append((name, f"Encoded size mismatch for {mip_name}"))
                missing.append(mip_name)
                continue
            orig_size = _cached_zip(pak_path).getinfo(full_entry).file_size
            if len(encoded) != orig_size:
                failures.append(
                    (
                        name,
                        f"PAK size mismatch for {mip_name}: "
                        f"encoded {len(encoded):,}, PAK has {orig_size:,}",
                    )
                )
                missing.append(mip_name)
                continue
            local_repl[(pak_path, full_entry)] = encoded

        if missing or len(local_repl) != len(mip_names):
            if not any(f[0] == name for f in failures):
                failures.append(
                    (
                        name,
                        f"Mips missing or invalid ({len(local_repl)}/{len(mip_names)})",
                    )
                )
            continue

        for pk_ent, data in local_repl.items():
            by_pak.setdefault(pk_ent[0], {})[pk_ent[1]] = data
        ok_paths.append(vfs)

    if not by_pak:
        return 0, total, failures, "No mip data to write — all textures failed mapping."

    close_all_pak_handles()
    backup_dir = _backup_dir(create=True)
    # One timestamp per operation so the backup manager can group related backups.
    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    written: list[tuple[Path, Path]] = []
    patched: list[str] = []

    pak_list = list(by_pak.keys())
    try:
        for pi, pak_path in enumerate(pak_list):
            if _canceled():
                note = _rollback_written(written)
                return 0, total, failures, f"Canceled during PAK patch.\n{note}"
            _log(
                f"Patching {pak_path.name} ({pi + 1}/{len(pak_list)})...",
                pi,
                len(pak_list),
            )
            tag = pak_name_to_backup_tag(logical_pak_name_from_path(pak_path))
            bak = backup_dir / f"{tag}@{ts}.bak"
            copy_pak_backup(pak_path, bak)
            rebuild_pak(pak_path, by_pak[pak_path], validate_sizes=True)
            written.append((pak_path, bak))
            remove_pak_sidecar_cache(pak_path)
            patched.append(pak_path.name)
    except Exception as e:
        note = _rollback_written(written)
        return (
            0,
            total,
            failures,
            f"Failed to patch PAK: {e}\nClose RoadCraft before replacing.\n{note}",
        )

    n_cache = clear_game_pak_caches(game_root)
    ok_count = len(ok_paths)
    summary = (
        f"Batch replace: {ok_count}/{total} texture(s)\n"
        f"Encode groups: {len(unique_groups)}\n"
        f"PAKs patched once each: {', '.join(patched)}\n"
        f"Cleared {n_cache} .pak.cache file(s)\n"
        f"Backups: {backup_dir}"
    )
    if failures:
        summary += f"\n\nSkipped/failed: {len(failures)}"
    return ok_count, total, failures, summary


def replace_texture_by_package_path(
    package_path: str,
    image_path: str,
    game_root: Path,
    *,
    progress_cb: Optional[Callable[[str], None]] = None,
) -> tuple[bool, str]:
    link = linkpct_from_package_path(package_path, game_root)
    if not link:
        return False, (
            f"Cannot resolve texture descriptor for:\n{package_path}\n\n"
            "Expected …/name.asset/name.texture.asset with linkPct in resources.pak."
        )
    return replace_texture(link, image_path, game_root, progress_cb=progress_cb)
