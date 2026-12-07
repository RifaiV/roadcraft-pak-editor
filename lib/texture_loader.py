"""Load and decode all PAK file types.

Thread safety: PAK handles are opened lazily and cached in module globals. Every
open/close of a cached handle goes through ``_LOCK`` so background thumbnail
threads and the UI thread never create duplicate handles (duplicates were never
closed and kept PAKs locked on Windows). Reads from one ``zipfile.ZipFile`` are
already serialised by zipfile itself.
"""
from __future__ import annotations

import codecs, gc, os, re, shutil, struct, sys, threading, time, zlib, zipfile
from collections import OrderedDict
from pathlib import Path
from PIL import Image
import texture2ddecoder
from PyQt6.QtGui import QImage, QPixmap

from lib.pct_categories import pct_image_category as _pct_image_category

RESOURCES = None
PAKS_DIR = None

# Guards every lazily opened, cached ZipFile handle (see module docstring).
_LOCK = threading.RLock()
# Cached handles keyed by resolved path, for code that opens arbitrary PAK files.
_zip_by_path: dict[str, zipfile.ZipFile] = {}


def get_cached_zip(path) -> zipfile.ZipFile:
    """Shared read-only ZipFile for ``path`` (opened once, closed by close_all_pak_handles)."""
    p = Path(path)
    if RESOURCES is not None:
        try:
            if p.resolve() == Path(RESOURCES).resolve():
                return _get_resources()
        except OSError:
            pass
    key = str(p.resolve())
    with _LOCK:
        zf = _zip_by_path.get(key)
        if zf is None:
            zf = zipfile.ZipFile(p)
            _zip_by_path[key] = zf
        return zf


def set_game_dir(path):
    global RESOURCES, PAKS_DIR, _resources_zip, _open_pct, _meta_cache, _DEFAULT_PAK, _OTHER_PAK
    with _LOCK:
        # Close (not just forget) cached ZipFile handles so the old PAKs are released.
        close_all_pak_handles()
        p = Path(path)
        RESOURCES = p / "paks" / "client" / "resources.pak"
        PAKS_DIR = p / "paks" / "client" / "default"
        _resources_zip = None
        _bad_pct.clear()
        _open_pct.clear()
        _meta_cache.clear()
        _cache.clear()
        _thumb_cache.clear()
        _DEFAULT_PAK = None
        _OTHER_PAK = None
        _pak_archives.clear()
        from lib.pak_textures import clear_pak_texture_caches
        clear_pak_texture_caches()

def get_game_root() -> "Path | None":
    """Return the game root directory (set via set_game_dir), or None."""
    if PAKS_DIR is not None and PAKS_DIR.exists():
        return PAKS_DIR.parent.parent.parent  # default/ → client/ → paks/ → root
    return None


def logical_pak_name_from_path(pak_path: Path) -> str:
    """Map an on-disk PAK file to the app's logical pak name."""
    p = Path(pak_path).resolve()
    if RESOURCES and p == Path(RESOURCES).resolve():
        return "resources.pak"
    if PAKS_DIR and PAKS_DIR.exists():
        try:
            rel = p.relative_to(PAKS_DIR.resolve())
            if rel.parts and rel.parts[0] == "scenes":
                return f"default/scenes/{rel.name}"
            return f"default/{rel.as_posix()}"
        except ValueError:
            pass
    return p.name


def pak_name_to_backup_tag(pak_name: str) -> str:
    """Encode a logical pak name for use in backup filenames."""
    return pak_name.replace("/", "--")


def backup_tag_to_pak_candidates(tag: str) -> list[str]:
    """Decode backup filename prefix into possible logical pak names."""
    candidates = []
    if "--" in tag:
        candidates.append(tag.replace("--", "/"))
    candidates.append(tag)
    if tag.startswith("default_scenes_") and tag.endswith(".pak"):
        candidates.append("default/scenes/" + tag[len("default_scenes_"):])
    if "_" in tag:
        candidates.append(tag.replace("_", "/", 1))
    seen = set()
    out = []
    for c in candidates:
        if c not in seen:
            seen.add(c)
            out.append(c)
    return out


def resolve_pak_path(pak_name: str) -> Path | None:
    """Resolve a logical pak name to its on-disk path."""
    if pak_name == "resources.pak":
        return RESOURCES if RESOURCES and RESOURCES.exists() else None
    if not PAKS_DIR or not PAKS_DIR.exists():
        return None
    rel = pak_name[8:] if pak_name.startswith("default/") else pak_name
    path = PAKS_DIR / rel
    return path if path.exists() else None


def resolve_backup_file(backup_path: Path) -> tuple[str, Path] | None:
    """Find the original PAK path for a backup file. Returns (logical_name, path)."""
    tag = Path(backup_path).stem.split("@")[0]
    for pak_name in backup_tag_to_pak_candidates(tag):
        path = resolve_pak_path(pak_name)
        if path:
            return pak_name, path
    fname = tag.rsplit("--", 1)[-1]
    if not fname.endswith(".pak"):
        return None
    if RESOURCES and RESOURCES.name == fname and RESOURCES.exists():
        return "resources.pak", RESOURCES
    if PAKS_DIR and PAKS_DIR.exists():
        hits = sorted(PAKS_DIR.rglob(fname))
        if hits:
            return logical_pak_name_from_path(hits[0]), hits[0]
    return None


def remove_pak_sidecar_cache(pak_path: Path) -> None:
    """Delete the game's ``<name>.pak.cache`` file after modifying a PAK."""
    p = Path(pak_path)
    cache = Path(f"{p}.cache")
    if cache.is_file():
        try:
            cache.unlink()
        except OSError:
            pass


def clear_game_pak_caches(game_root: Path) -> int:
    """Remove all ``*.pak.cache`` sidecars under paks/client (game rebuilds these on launch)."""
    client = Path(game_root) / "paks" / "client"
    if not client.is_dir():
        return 0
    removed = 0
    for cache in client.rglob("*.pak.cache"):
        try:
            cache.unlink()
            removed += 1
        except OSError:
            pass
    close_all_pak_handles()
    return removed


class PakRebuildError(ValueError):
    """PAK rebuild failed (size mismatch, corrupt zip, etc.)."""


def close_all_pak_handles() -> None:
    """Close every cached ZipFile so game/viewer PAKs can be rewritten on Windows."""
    with _LOCK:
        _close_all_pak_handles_locked()


def _close_all_pak_handles_locked() -> None:
    global _resources_zip, _DEFAULT_PAK, _OTHER_PAK
    for zf in list(_zip_by_path.values()):
        try:
            zf.close()
        except OSError:
            pass
    _zip_by_path.clear()
    if _resources_zip is not None:
        try:
            _resources_zip.close()
        except OSError:
            pass
        _resources_zip = None
    for zf in list(_open_pct.values()):
        try:
            zf.close()
        except OSError:
            pass
    _open_pct.clear()
    for name, zf in list(_pak_archives.items()):
        try:
            zf.close()
        except OSError:
            pass
        del _pak_archives[name]
    if _DEFAULT_PAK is not None:
        try:
            _DEFAULT_PAK.close()
        except OSError:
            pass
        _DEFAULT_PAK = None
    if _OTHER_PAK is not None:
        try:
            _OTHER_PAK.close()
        except OSError:
            pass
        _OTHER_PAK = None
    _cache.clear()
    _meta_cache.clear()
    gc.collect()


def _rebuild_tmp_path(pak_path: Path) -> Path:
    """Build temp path on the same drive as the PAK (os.replace cannot cross drives on Windows)."""
    return pak_path.parent / f".{pak_path.name}.rebuild.{os.getpid()}.tmp"


def _atomic_replace(src: Path, dst: Path) -> None:
    """Swap ``src`` over ``dst`` with os.replace only.

    Never copies over the live PAK (a failed copy would leave it half-written).
    On final failure ``dst`` is untouched and PakRebuildError is raised; the
    caller removes ``src``.
    """
    last_err: OSError | None = None
    for delay in (0, 0.2, 0.5, 1.0, 2.0, 3.5, 5.0):
        if delay:
            time.sleep(delay)
        try:
            os.replace(src, dst)
            return
        except OSError as e:
            last_err = e
            # Drop stray ZipFile objects that may still hold the PAK open.
            gc.collect()
    raise PakRebuildError(
        f"Cannot write {dst.name}: {last_err}\n"
        "The original file was left unchanged.\n"
        "Close RoadCraft completely, close the viewer, then retry."
    )


def copy_pak_backup(src: Path, bak: Path) -> None:
    """Back up ``src`` to ``bak`` via ``<bak>.tmp`` + size check + os.replace.

    A partially written backup never appears under the final ``.bak`` name.
    """
    src, bak = Path(src), Path(bak)
    bak.parent.mkdir(parents=True, exist_ok=True)
    tmp = bak.with_name(bak.name + ".tmp")
    try:
        shutil.copy2(src, tmp)
        src_size, tmp_size = src.stat().st_size, tmp.stat().st_size
        if src_size != tmp_size:
            raise OSError(
                f"Backup of {src.name} is incomplete ({tmp_size:,} of {src_size:,} bytes)"
            )
        os.replace(tmp, bak)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def restore_pak_from_backup(bak: Path, dst: Path, *, validate: bool = True) -> None:
    """Restore ``dst`` from ``bak`` without ever writing into the live PAK in place.

    The backup is copied to a temp file next to ``dst`` (same drive), size-checked
    and swapped in with os.replace. With ``validate`` the backup is first checked
    with ``zipfile.testzip`` (reads every entry; slow for multi-GB PAKs).
    """
    bak, dst = Path(bak), Path(dst)
    if validate:
        try:
            with zipfile.ZipFile(bak) as z:
                bad = z.testzip()
        except (zipfile.BadZipFile, OSError) as e:
            raise PakRebuildError(f"Backup {bak.name} is not a valid PAK: {e}") from e
        if bad:
            raise PakRebuildError(f"Backup {bak.name} is corrupt (bad entry: {bad})")
    close_all_pak_handles()
    tmp = dst.parent / f".{dst.name}.restore.{os.getpid()}.tmp"
    try:
        shutil.copy2(bak, tmp)
        bak_size, tmp_size = bak.stat().st_size, tmp.stat().st_size
        if bak_size != tmp_size:
            raise PakRebuildError(
                f"Copy of {bak.name} is incomplete ({tmp_size:,} of {bak_size:,} bytes)"
            )
        _atomic_replace(tmp, dst)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def _clone_zip_info(entry: zipfile.ZipInfo) -> zipfile.ZipInfo:
    """Copy ZipInfo metadata so rebuilt entries match the original archive."""
    new = zipfile.ZipInfo(entry.filename)
    new.compress_type = entry.compress_type
    new.date_time = entry.date_time
    new.flag_bits = entry.flag_bits
    new.create_system = entry.create_system
    new.create_version = entry.create_version
    new.extract_version = entry.extract_version
    new.external_attr = entry.external_attr
    new.extra = entry.extra
    new.internal_attr = entry.internal_attr
    new.CRC = entry.CRC
    new.file_size = entry.file_size
    new.compress_size = entry.compress_size
    new.comment = entry.comment
    new.reserved = entry.reserved
    return new


_EOCD_SIG = b"PK\x05\x06"
_EOCD_STRUCT = struct.Struct("<4s4H2LH")  # 22 bytes
_ZIP64_LOC_SIG = b"PK\x06\x07"
_ZIP64_LOC_STRUCT = struct.Struct("<4sLQL")  # 20 bytes
_ZIP64_EOCD_SIG = b"PK\x06\x06"
_ZIP64_EOCD_STRUCT = struct.Struct("<4sQ2H2L4Q")  # 56 bytes


def _find_eocd(tail: bytes) -> int:
    """Index of the End Of Central Directory record in ``tail`` (which ends at EOF).

    Scans backwards and only accepts a signature whose comment-length field matches
    the bytes after the record, so a ``PK\\x05\\x06`` inside the archive comment is
    not mistaken for the real record.
    """
    size = _EOCD_STRUCT.size
    last = len(tail) - size
    first = max(0, last - 0xFFFF)
    i = tail.rfind(_EOCD_SIG, first, len(tail))
    while i >= first:
        if i <= last:
            comment_len = struct.unpack_from("<H", tail, i + 20)[0]
            if comment_len == last - i:
                return i
        i = tail.rfind(_EOCD_SIG, first, i)
    raise PakRebuildError("Missing ZIP end-of-central-directory")


def _cd_offset_parse(tail: bytes, tail_start: int, read_at) -> int:
    """Central-directory offset from the archive tail.

    ``tail`` holds the last bytes of the archive and starts at absolute file offset
    ``tail_start``. ``read_at(offset, length)`` reads bytes at an absolute offset
    (used for the ZIP64 end record, which may lie before ``tail``).
    """
    eocd = _find_eocd(tail)
    (_sig, disk, cd_disk, n_disk, n_total, cd_size, cd_offset, _clen) = \
        _EOCD_STRUCT.unpack_from(tail, eocd)
    eocd_abs = tail_start + eocd
    needs_zip64 = (
        0xFFFF in (disk, cd_disk, n_disk, n_total)
        or 0xFFFFFFFF in (cd_size, cd_offset)
    )
    loc_size = _ZIP64_LOC_STRUCT.size
    loc = tail[eocd - loc_size : eocd] if eocd >= loc_size else b""
    has_locator = len(loc) == loc_size and loc[:4] == _ZIP64_LOC_SIG
    if not has_locator:
        if needs_zip64:
            raise PakRebuildError("ZIP64 end-of-central-directory locator is missing")
        if cd_offset + cd_size > eocd_abs:
            raise PakRebuildError("ZIP central directory runs past its end record")
        return cd_offset

    _lsig, _z64_disk, z64_offset, _ndisks = _ZIP64_LOC_STRUCT.unpack(loc)
    rec_size = _ZIP64_EOCD_STRUCT.size
    if z64_offset + rec_size > eocd_abs - loc_size:
        raise PakRebuildError("ZIP64 locator points past the end of the archive")
    rec = read_at(z64_offset, rec_size)
    if len(rec) != rec_size or rec[:4] != _ZIP64_EOCD_SIG:
        raise PakRebuildError("ZIP64 end-of-central-directory record is missing")
    fields = _ZIP64_EOCD_STRUCT.unpack(rec)
    z64_cd_size, z64_cd_offset = fields[8], fields[9]
    if z64_cd_offset + z64_cd_size > z64_offset:
        raise PakRebuildError("ZIP64 central directory runs past its end record")
    if cd_offset != 0xFFFFFFFF and cd_offset != z64_cd_offset:
        raise PakRebuildError("ZIP and ZIP64 end records disagree on the central directory")
    return z64_cd_offset


def _cd_offset_from_blob(data: bytes) -> int:
    """Central-directory offset of a whole ZIP archive held in memory."""
    return _cd_offset_parse(data, 0, lambda off, n: data[off : off + n])


# EOCD (22) + max comment (65535) + ZIP64 locator (20).
_ZIP_TAIL_MAX = 22 + 0xFFFF + 20


def _cd_offset_from_file(f, file_size: int) -> int:
    """Central-directory offset read from the archive tail (no full-file read)."""
    tail_len = min(file_size, _ZIP_TAIL_MAX)
    tail_start = file_size - tail_len
    f.seek(tail_start)
    tail = f.read(tail_len)
    if len(tail) != tail_len:
        raise PakRebuildError("Unexpected end of file while reading the ZIP tail")

    def read_at(offset: int, length: int) -> bytes:
        f.seek(offset)
        return f.read(length)

    return _cd_offset_parse(tail, tail_start, read_at)


_COPY_CHUNK = 8 * 1024 * 1024


def _copy_range(src, dst, start: int, length: int) -> None:
    """Copy ``length`` bytes from ``src`` at ``start`` to the current position of ``dst``."""
    src.seek(start)
    remaining = length
    while remaining > 0:
        chunk = src.read(min(_COPY_CHUNK, remaining))
        if not chunk:
            raise PakRebuildError(
                f"Unexpected end of file while copying {length:,} bytes at offset {start:,}"
            )
        dst.write(chunk)
        remaining -= len(chunk)


def _deflate_bytes(data: bytes) -> bytes:
    co = zlib.compressobj(zlib.Z_DEFAULT_COMPRESSION, zlib.DEFLATED, -15)
    return co.compress(data) + co.flush()


def _dos_datetime(dt: tuple[int, int, int, int, int, int]) -> tuple[int, int]:
    dostime = dt[3] << 11 | dt[4] << 5 | (dt[5] // 2)
    dosdate = (dt[0] - 1980) << 9 | dt[1] << 5 | dt[2]
    return dostime, dosdate


def _strip_zip64_extra(extra: bytes) -> bytes:
    """Remove ZIP64 extended info (id=0x0001) from an extra-data block.

    The central-directory extra may carry a ZIP64 header-offset field that is
    meaningless (and misleading) in a local file header.  The original game PAKs
    have empty local-header extras, so we match that.
    """
    out = bytearray()
    i = 0
    while i + 3 < len(extra):
        eid, esz = struct.unpack("<HH", extra[i : i + 4])
        if eid != 1:  # keep every non-ZIP64 field
            out.extend(extra[i : i + 4 + esz])
        i += 4 + esz
    return bytes(out)


def _update_zip64_extra_offset(
    extra: bytes,
    new_offset: int,
    file_size: int = 0,
    compress_size: int = 0,
) -> bytes:
    """Update (or add) the ZIP64 fields in a central-directory extra block."""
    need_usz = file_size >= 0xFFFFFFFF
    need_csz = compress_size >= 0xFFFFFFFF
    need_off = new_offset >= 0xFFFFFFFF
    result = bytearray()
    found = False
    i = 0
    while i + 3 < len(extra):
        eid, esz = struct.unpack("<HH", extra[i : i + 4])
        if eid == 1:
            found = True
            # Rebuild according to PKWARE APPNOTE order: [usz?] [csz?] [off?]
            # Preserve existing payload layout when sizes are < 4 GiB, otherwise
            # emit exact required 64-bit fields.
            payload = bytearray(extra[i + 4 : i + 4 + esz])
            if need_usz or need_csz:
                new_payload = bytearray()
                if need_usz:
                    new_payload.extend(struct.pack("<Q", file_size))
                if need_csz:
                    new_payload.extend(struct.pack("<Q", compress_size))
                if need_off:
                    new_payload.extend(struct.pack("<Q", new_offset))
                payload = new_payload
            elif len(payload) == 8:
                struct.pack_into("<Q", payload, 0, new_offset)
            elif len(payload) >= 24:
                struct.pack_into("<Q", payload, 16, new_offset)
            elif len(payload) == 16 and need_off:
                payload.extend(struct.pack("<Q", new_offset))
            if payload:
                result.extend(struct.pack("<HH", 1, len(payload)))
                result.extend(payload)
        else:
            result.extend(extra[i : i + 4 + esz])
        i += 4 + esz
    if not found and (need_usz or need_csz or need_off):
        new_payload = bytearray()
        if need_usz:
            new_payload.extend(struct.pack("<Q", file_size))
        if need_csz:
            new_payload.extend(struct.pack("<Q", compress_size))
        if need_off:
            new_payload.extend(struct.pack("<Q", new_offset))
        result.extend(struct.pack("<HH", 1, len(new_payload)))
        result.extend(new_payload)
    return bytes(result)


def _write_local_entry(out: bytearray, info: zipfile.ZipInfo, data: bytes) -> None:
    info.header_offset = len(out)
    info.CRC = zlib.crc32(data) & 0xFFFFFFFF
    # No data descriptor is written after the data, so the local header must carry the real
    # CRC and sizes. With bit 3 set, ZipInfo.FileHeader() would write zeros instead.
    info.flag_bits &= ~0x08
    # The local file header must NOT carry the central-directory ZIP64 extra (which
    # stores the old header_offset).  Original game PAKs have empty local extras.
    saved_extra = info.extra
    info.extra = _strip_zip64_extra(info.extra)
    if info.compress_type == zipfile.ZIP_STORED:
        info.file_size = len(data)
        info.compress_size = len(data)
        out.extend(info.FileHeader(zip64=False))
        out.extend(data)
    elif info.compress_type == zipfile.ZIP_DEFLATED:
        info.file_size = len(data)
        compressed = _deflate_bytes(data)
        info.compress_size = len(compressed)
        out.extend(info.FileHeader(zip64=False))
        out.extend(compressed)
    else:
        info.extra = saved_extra
        raise PakRebuildError(
            f"Unsupported ZIP compression type {info.compress_type} for {info.filename}"
        )
    info.extra = saved_extra  # restore so CD gets the original extra


def _append_central_directory_and_tail(
    out: bytearray, infos: list[zipfile.ZipInfo], base: int = 0
) -> None:
    """Write CD + RoadCraft-style ZIP64 EOCD (always present in game PAKs).

    ``base`` is the absolute file offset at which ``out`` will be written.
    """
    struct_central_dir = "<4s4B4HL2L5H2L"
    start_dir = base + len(out)
    for zinfo in infos:
        dostime, dosdate = _dos_datetime(zinfo.date_time)
        filename, flag_bits = zinfo._encodeFilenameFlags()
        # Update any ZIP64 header-offset field in the CD extra to reflect the
        # new position of the local file entry after rebuild.
        extra_data = _update_zip64_extra_offset(
            zinfo.extra,
            zinfo.header_offset,
            file_size=zinfo.file_size,
            compress_size=zinfo.compress_size,
        )
        cd_comp_size = min(zinfo.compress_size, 0xFFFFFFFF)
        cd_file_size = min(zinfo.file_size, 0xFFFFFFFF)
        cd_offset = min(zinfo.header_offset, 0xFFFFFFFF)
        centdir = struct.pack(
            struct_central_dir,
            b"PK\x01\x02",
            zinfo.create_version,
            zinfo.create_system,
            zinfo.extract_version,
            zinfo.reserved,
            flag_bits,
            zinfo.compress_type,
            dostime,
            dosdate,
            zinfo.CRC,
            cd_comp_size,
            cd_file_size,
            len(filename),
            len(extra_data),
            len(zinfo.comment),
            0,
            zinfo.internal_attr,
            zinfo.external_attr,
            cd_offset,
        )
        out.extend(centdir)
        out.extend(filename)
        out.extend(extra_data)
        out.extend(zinfo.comment)

    cent_dir_count = len(infos)
    cent_dir_size = base + len(out) - start_dir
    cent_dir_offset = start_dir
    zip64_start = base + len(out)
    out.extend(
        struct.pack(
            "<4sQ2H2L4Q",
            b"PK\x06\x06",
            44,
            45,
            45,
            0,
            0,
            cent_dir_count,
            cent_dir_count,
            cent_dir_size,
            cent_dir_offset,
        )
    )
    out.extend(struct.pack("<4sLQL", b"PK\x06\x07", 0, zip64_start, 1))
    out.extend(
        struct.pack(
            "<IHHHHIIH",
            0x06054B50,
            0,
            0,
            0xFFFF,
            0xFFFF,
            cent_dir_size,
            0xFFFFFFFF,
            0,
        )
    )


def rebuild_pak(
    pak_path: Path,
    replacements: dict[str, bytes],
    *,
    validate_sizes: bool = True,
) -> None:
    """Patch entries in a RoadCraft PAK without recompressing the whole archive.

    Full ZIP rebuilds shift every entry offset and re-deflate all files; the game
    loader then fails with a black screen. Unchanged local records are copied as raw
    bytes; only replaced entries and the central directory are rewritten.
    """
    if not replacements:
        return
    pak_path = Path(pak_path)
    close_all_pak_handles()
    orig_size = pak_path.stat().st_size
    tmp = _rebuild_tmp_path(pak_path)
    try:
        # Stream unchanged entries from disk instead of loading the whole PAK into
        # memory (default_pct_*.pak files are several GB).
        with zipfile.ZipFile(pak_path, "r") as zin, \
                open(pak_path, "rb") as src, open(tmp, "wb") as dst:
            cd_offset = _cd_offset_from_file(src, orig_size)
            orig_infos = sorted(zin.infolist(), key=lambda e: e.header_offset)
            infos = [_clone_zip_info(e) for e in orig_infos]
            names = {e.filename for e in infos}
            missing = set(replacements) - names
            if missing:
                raise PakRebuildError(
                    f"Entries not in {pak_path.name}: {sorted(missing)[0]}"
                )

            pos = 0
            for idx, info in enumerate(infos):
                start = orig_infos[idx].header_offset
                end = (
                    orig_infos[idx + 1].header_offset
                    if idx + 1 < len(orig_infos)
                    else cd_offset
                )
                if end < start:
                    raise PakRebuildError(
                        f"Corrupt entry layout in {pak_path.name} at {info.filename}"
                    )
                if info.filename in replacements:
                    new_data = replacements[info.filename]
                    if validate_sizes and len(new_data) != info.file_size:
                        raise PakRebuildError(
                            f"Size mismatch for {info.filename}: "
                            f"got {len(new_data):,} bytes, expected {info.file_size:,}. "
                            f"Wrong pixel format or dimensions will crash the game."
                        )
                    buf = bytearray()
                    _write_local_entry(buf, info, new_data)
                    info.header_offset = pos  # local headers carry no offset field
                    dst.write(buf)
                    pos += len(buf)
                else:
                    info.header_offset = pos
                    _copy_range(src, dst, start, end - start)
                    pos += end - start

            tail = bytearray()
            _append_central_directory_and_tail(tail, infos, base=pos)
            dst.write(tail)
            dst.flush()
            os.fsync(dst.fileno())

        with zipfile.ZipFile(tmp, "r") as chk:
            bad = chk.testzip()
            if bad:
                raise PakRebuildError(f"Rebuilt ZIP failed integrity check at {bad}")
            if len(chk.infolist()) != len(orig_infos):
                raise PakRebuildError(
                    f"Entry count changed in {pak_path.name}: "
                    f"{len(orig_infos)} -> {len(chk.infolist())}"
                )
        rebuilt_size = tmp.stat().st_size
        # Only reject if the file dropped by more than half — that means
        # raw-copy of unchanged entries was truncated, not just different compression.
        if rebuilt_size < orig_size // 2:
            raise PakRebuildError(
                f"Rebuilt {pak_path.name} shrank catastrophically "
                f"({rebuilt_size:,} vs {orig_size:,} bytes). "
                "Restore from pak_backups/ before launching the game."
            )
        _atomic_replace(tmp, pak_path)
    except Exception:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
        raise


FORMATS = {
    52: texture2ddecoder.decode_bc7, 51: texture2ddecoder.decode_bc7,
    50: texture2ddecoder.decode_bc3,
    49: texture2ddecoder.decode_bc1, 12: texture2ddecoder.decode_bc1,
    13: texture2ddecoder.decode_bc1,
    36: texture2ddecoder.decode_bc5,
    37: texture2ddecoder.decode_bc4,
}
_RGBA8_FORMATS = frozenset((0, 22, 54))
_RGBA16_FORMATS = frozenset((38, 40))
_R8_FORMATS = frozenset((3, 17, 46))
_RG8_FORMATS = frozenset((10, 55))
_BC1_FORMATS = frozenset((12, 13, 49))
_BC4_FORMATS = frozenset((37,))

_resources_zip = None
def _get_resources():
    global _resources_zip
    with _LOCK:
        if _resources_zip is None:
            if RESOURCES is None or not RESOURCES.exists():
                raise RuntimeError("Call set_game_dir() first.")
            _resources_zip = zipfile.ZipFile(RESOURCES)
        return _resources_zip

_open_pct = {}
_bad_pct = set()   # indices that failed to open (logged once)

def _get_pct(n):
    with _LOCK:
        if n in _bad_pct:
            return None
        if n not in _open_pct:
            if PAKS_DIR is None or not PAKS_DIR.exists():
                return None
            p = PAKS_DIR / f'default_pct_{n}.pak'
            if not p.exists():
                return None
            try:
                _open_pct[n] = zipfile.ZipFile(p)
            except (zipfile.BadZipFile, OSError) as e:
                print(f"[texture_loader] cannot open {p.name}: {e}", file=sys.stderr)
                _bad_pct.add(n)
                return None
        return _open_pct.get(n)

def _find_mip(path):
    for n in range(18):
        z = _get_pct(n)
        if z:
            try:
                return z.read(path)
            except KeyError:
                continue
            except (OSError, ValueError, zipfile.BadZipFile) as e:
                print(f"[texture_loader] read {path} from default_pct_{n}: {e}", file=sys.stderr)
                continue
    # Fall back to scene PAKs for .pct_mip data not in default_pct_N. The cached mip
    # index knows which PAK holds each entry, so scene PAKs are not reopened per miss.
    root = get_game_root()
    if root is None:
        return None
    from lib.pak_textures import build_mip_index
    index = build_mip_index(root)
    mip_file = path.rsplit('/', 1)[-1]
    for candidate in (path, mip_file):
        pak = index.get(candidate)
        if pak is None:
            continue
        try:
            return get_cached_zip(pak).read(candidate)
        except (KeyError, OSError, ValueError, zipfile.BadZipFile) as e:
            print(f"[texture_loader] read {candidate} from {Path(pak).name}: {e}", file=sys.stderr)
    return None

def parse_meta(text):
    hdr, inh = {}, False
    mips = re.findall(r'^- (\S+\.pct_mip)\s*$', text, re.MULTILINE)
    if not mips:
        mips, inh = [], False
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            if line == 'header:':
                inh = True
                continue
            if inh and not line.startswith('  ') and not line.startswith('- '):
                inh = False
            m = re.match(r'(?: {2})?(\w+):\s*(.*)', line)
            if m:
                k, v = m.group(1), m.group(2)
                if k in ('sx', 'sy', 'format', 'nMipMap', 'faceSize', 'sign'):
                    hdr[k] = int(v, 0) if v.startswith('0x') else int(v)
                continue
            if line.startswith('- ') and not inh and line[2:].endswith('.pct_mip'):
                mips.append(line[2:].strip())
    else:
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            if line == 'header:':
                inh = True
                continue
            if inh and not line.startswith('  ') and not line.startswith('- '):
                inh = False
            m = re.match(r'(?: {2})?(\w+):\s*(.*)', line)
            if m:
                k, v = m.group(1), m.group(2)
                if k in ('sx', 'sy', 'sz', 'format', 'nMipMap', 'faceSize', 'sign'):
                    hdr[k] = int(v, 0) if v.startswith('0x') else int(v)
    return hdr, mips


def _sample_step(w: int, h: int, max_dim: int) -> int:
    if max_dim <= 0:
        return 1
    return max(1, max(w, h) // max_dim)


# The decoders below sample every ``step``-th pixel (``step`` from _sample_step) and
# are vectorised with numpy; they produce exactly the bytes the old per-pixel loops did.

def _decode_r8_preview(data, w: int, h: int, max_dim: int = 0):
    import numpy as np

    if len(data) < w * h:
        return None
    step = _sample_step(w, h, max_dim)
    plane = np.frombuffer(data, dtype=np.uint8, count=w * h).reshape(h, w)[::step, ::step]
    th, tw = plane.shape
    out = np.empty((th, tw, 4), dtype=np.uint8)
    out[..., 0] = out[..., 1] = out[..., 2] = plane
    out[..., 3] = 255
    return Image.frombytes("RGBA", (tw, th), out.tobytes(), "raw", "RGBA")


def _decode_rg8_preview(data, w: int, h: int, max_dim: int = 0):
    import numpy as np

    step = _sample_step(w, h, max_dim)
    tw = max(1, (w + step - 1) // step)
    th = max(1, (h + step - 1) // step)
    # Same bounds rule as before: the last sampled pixel must be fully present.
    last = (((th - 1) * step) * w + (tw - 1) * step) * 2
    if last + 1 >= len(data):
        return None
    usable = min(len(data) // 2, w * h)
    flat = np.frombuffer(data, dtype=np.uint8, count=usable * 2).reshape(-1, 2)
    if usable < w * h:
        flat = np.concatenate([flat, np.zeros((w * h - usable, 2), dtype=np.uint8)])
    rg = flat.reshape(h, w, 2)[::step, ::step]
    out = np.zeros((th, tw, 4), dtype=np.uint8)
    out[..., 0:2] = rg
    out[..., 3] = 255
    return Image.frombytes("RGBA", (tw, th), out.tobytes(), "raw", "RGBA")


def _decode_rgba16_plane(data, w: int, h: int, max_dim: int = 0):
    import numpy as np

    need = w * h * 8
    if len(data) < need:
        return None
    step = _sample_step(w, h, max_dim)
    px = np.frombuffer(data, dtype="<u2", count=w * h * 4).reshape(h, w, 4)[::step, ::step]
    th, tw = px.shape[0], px.shape[1]
    out = ((px.astype(np.uint32) * 255) // 65535).astype(np.uint8)
    return Image.frombytes("RGBA", (tw, th), out.tobytes(), "raw", "RGBA")


def _decode_rgba16_volume_preview(data, w: int, h: int, sz: int, max_dim: int = 0):
    plane_bytes = w * h * 8
    if plane_bytes <= 0 or sz <= 0:
        return None
    slice_z = sz // 2
    offset = slice_z * plane_bytes
    if len(data) < offset + plane_bytes:
        return None
    return _decode_rgba16_plane(data[offset:offset + plane_bytes], w, h, max_dim)


def decode_texture(data, w, h, fmt, sz: int = 1, max_dim: int = 0):
    if fmt in _RGBA8_FORMATS:
        need = w * h * 4
        if len(data) < need:
            return None
        return Image.frombytes("RGBA", (w, h), data[:need], 'raw', ('BGRA'))
    if fmt in _R8_FORMATS:
        need = w * h * max(1, sz)
        if len(data) < need:
            return None
        return _decode_r8_preview(data[: w * h], w, h, max_dim)
    if fmt in _RG8_FORMATS:
        need = w * h * 2
        if len(data) < need:
            return None
        return _decode_rg8_preview(data, w, h, max_dim)
    if fmt in _RGBA16_FORMATS:
        if fmt == 38 and sz > 1:
            return _decode_rgba16_volume_preview(data, w, h, sz, max_dim)
        return _decode_rgba16_plane(data, w, h, max_dim)
    bw, bh = (w + 3) // 4, (h + 3) // 4
    dec = FORMATS.get(fmt)
    if not dec:
        return None
    if fmt in _BC1_FORMATS or fmt in _BC4_FORMATS:
        bpt = 8
    else:
        bpt = 16
    need = bw * bh * bpt
    if len(data) < need:
        return None
    raw = dec(data[:need], w, h)
    return Image.frombytes("RGBA", (w, h), raw, 'raw', ('BGRA'))

_meta_cache = {}
def load_texture_pil(tex_path, max_dim: int = 0):
    """Decode a .texture package path. With ``max_dim`` > 0 the smallest mip that still
    fits ``max_dim`` is decoded (thumbnails), falling back to mip 0."""
    if tex_path in _meta_cache:
        hdr, mips, md = _meta_cache[tex_path]
    else:
        name = tex_path.rstrip('/').split('/')[-1]
        ad = tex_path + '.asset'
        try:
            z = _get_resources()
            ta = z.read(f"{ad}/{name}.texture.asset").decode('utf-8')
            m = re.search(r'linkPct:\s*res://(\S+)', ta)
            if not m: return None
            meta = z.read(m.group(1)).decode('utf-8')
        except (KeyError, OSError, ValueError, RuntimeError, zipfile.BadZipFile):
            return None
        hdr, mips = parse_meta(meta)
        if 'sx' not in hdr: return None
        md = '/'.join(m.group(1).replace('.pct.resource','').split('/')[:-1])
        _meta_cache[tex_path] = (hdr, mips, md)
    w, h, fmt = hdr['sx'], hdr['sy'], hdr['format']
    mip_files = [m for m in mips if m.endswith('.pct_mip')]
    if not mip_files:
        return None
    order = [0]
    if max_dim > 0:
        pick = _pick_pct_mip_index(w, h, len(mip_files), max_dim)
        if pick:
            order = [pick, 0]
    for level in order:
        raw = _find_mip(f"{md}/{mip_files[level]}")
        if not raw:
            continue
        img = decode_texture(raw, max(1, w >> level), max(1, h >> level), fmt)
        if img is not None:
            return img
    return None

def _pick_pct_mip_index(sx: int, sy: int, mip_count: int, max_dim: int) -> int:
    """Pick the largest mip level whose longest side is <= max_dim."""
    for i in range(mip_count):
        mw, mh = max(1, sx >> i), max(1, sy >> i)
        if max(mw, mh) <= max_dim:
            return i
    return max(0, mip_count - 1)


def load_pct_vfs_pil(pct_vfs: str, game_root, max_dim: int = 0) -> "Image.Image | None":
    """Decode a pct/*.pct.resource VFS path (e.g. livery truck parts).

    When max_dim > 0, decode the smallest mip that still fits within max_dim
    (much faster for grid thumbnails than always decoding mip 0).
    """
    from pathlib import Path
    from lib.pak_textures import (
        load_pct_resource, build_mip_index, find_mip_in_paks, resolve_mip_pak_entries,
    )
    root = Path(game_root)
    pct_info = load_pct_resource(pct_vfs, root)
    if not pct_info:
        return None
    sx, sy = pct_info.get("sx"), pct_info.get("sy")
    sz = int(pct_info.get("sz") or 1)
    fmt = int(pct_info.get("format", 50))
    if not sx or not sy:
        return None
    resolved_vfs = pct_info.get("_vfs_path", pct_vfs)
    mip_entries = resolve_mip_pak_entries(pct_info)
    if not mip_entries:
        return None
    mip_count = len(mip_entries)
    mip_index = build_mip_index(root)
    if max_dim > 0:
        mip_order = [_pick_pct_mip_index(sx, sy, mip_count, max_dim)]
        if mip_order[0] != 0:
            mip_order.append(0)
    else:
        mip_order = [0]

    for mip_idx in mip_order:
        mip_name = mip_entries[mip_idx][1]
        mw, mh = max(1, sx >> mip_idx), max(1, sy >> mip_idx)
        pak, entry = find_mip_in_paks(mip_name, resolved_vfs, root, mip_index)
        if not pak or not entry:
            continue
        try:
            raw = get_cached_zip(pak).read(entry)  # reuse the open handle (one open per PAK)
        except (KeyError, OSError, ValueError, zipfile.BadZipFile):
            continue
        img = decode_texture(raw, mw, mh, fmt, sz=sz, max_dim=max_dim)
        if img is not None:
            if max_dim > 0 and max(img.size) < 48:
                scale = max(2, (48 + max(img.size) - 1) // max(img.size))
                img = img.resize(
                    (img.width * scale, img.height * scale),
                    Image.Resampling.NEAREST,
                )
            return img
    return None

def pil_to_qimage(pil_img):
    if pil_img is None:
        return None
    if pil_img.mode != 'RGBA':
        pil_img = pil_img.convert('RGBA')
    w, h = pil_img.size
    data = pil_img.tobytes('raw', 'BGRA')
    stride = w * 4
    qimg = QImage(data, w, h, stride, QImage.Format.Format_ARGB32)
    return qimg.copy()


def pil_to_pixmap(pil_img):
    qimg = pil_to_qimage(pil_img)
    return QPixmap.fromImage(qimg) if qimg is not None else None


def get_texture_thumb_qimage(tex_path, max_dim: int = 192):
    """Thread-safe thumbnail decode returning QImage (safe to call on worker threads)."""
    if tex_path.startswith(PCTVFS_PREFIX):
        root = get_game_root()
        vfs = tex_path[len(PCTVFS_PREFIX):]
        pil = load_pct_vfs_pil(vfs, root, max_dim=max_dim) if root else None
        return pil_to_qimage(pil) if pil else None
    if _is_plain_texture_path(tex_path):
        # Decode a small mip instead of the full-size texture.
        pil = load_texture_pil(tex_path, max_dim=max_dim)
        return pil_to_qimage(pil) if pil else None
    return get_texture_qimage(tex_path)


def _is_plain_texture_path(tex_path: str) -> bool:
    """True for .texture package paths handled by load_texture_pil (not BSVG/fonts/raw images)."""
    return not (
        tex_path.startswith((PCTVFS_PREFIX, PAKIMG_PREFIX, 'font_main/', 'svg/'))
        or tex_path.endswith(('.bsvg', '.ttf', '.otf'))
    )


def get_texture_qimage(tex_path):
    """Thread-safe full texture decode returning QImage (safe to call on worker threads)."""
    if tex_path.startswith(PCTVFS_PREFIX):
        root = get_game_root()
        pil = load_pct_vfs_pil(tex_path[len(PCTVFS_PREFIX):], root) if root else None
        return pil_to_qimage(pil) if pil else None
    if tex_path.startswith(PAKIMG_PREFIX):
        try:
            _, pak_name, vfs = tex_path.split(':', 2)
            raw = read_file(pak_name, vfs)
            if raw:
                from PyQt6.QtGui import QImageReader
                from PyQt6.QtCore import QBuffer, QByteArray
                reader = QImageReader()
                buf = QBuffer()
                buf.setData(QByteArray(raw))
                reader.setDevice(buf)
                qimg = reader.read()
                return qimg if qimg and not qimg.isNull() else None
        except Exception:
            return None
        return None
    if tex_path.startswith('font_main/'):
        pil = load_font_atlas_pil()
        return pil_to_qimage(pil) if pil else None
    if tex_path.endswith('.bsvg') or tex_path.startswith('svg/'):
        return bsvg_to_qimage(tex_path)
    if tex_path.endswith('.ttf') or tex_path.endswith('.otf'):
        name = tex_path.split('/')[-1].replace('.ttf', '').replace('.otf', '').replace('_', ' ')
        from PyQt6.QtGui import QFont, QImage as QI2, QPainter, QColor
        from PyQt6.QtCore import Qt as Qt2
        img = QI2(256, 64, QI2.Format.Format_ARGB32)
        img.fill(QColor(20, 20, 20, 255))
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QColor('#F0B800'))
        f = QFont('Segoe UI', 10)
        p.setFont(f)
        p.drawText(img.rect(), int(Qt2.AlignmentFlag.AlignCenter) | int(Qt2.TextFlag.TextWordWrap), name)
        p.end()
        return img
    pil = load_texture_pil(tex_path)
    return pil_to_qimage(pil) if pil else None

class _PixmapLRU:
    """Dict-like pixmap cache that evicts least-recently-used entries over a byte budget.

    Full-size textures are up to 64 MB each, so an unbounded cache grew until the app
    ran out of memory (for example during "Export all").
    """

    def __init__(self, max_bytes: int):
        self._max = max_bytes
        self._items: OrderedDict = OrderedDict()
        self._bytes = 0
        self._lock = threading.Lock()

    @staticmethod
    def _cost(pm) -> int:
        try:
            return 0 if pm is None else max(1, pm.width() * pm.height() * 4)
        except Exception:
            return 0

    def __contains__(self, key) -> bool:
        with self._lock:
            return key in self._items

    def __getitem__(self, key):
        with self._lock:
            value = self._items[key]
            self._items.move_to_end(key)
            return value

    def get(self, key, default=None):
        with self._lock:
            if key not in self._items:
                return default
            self._items.move_to_end(key)
            return self._items[key]

    def __setitem__(self, key, value) -> None:
        with self._lock:
            if key in self._items:
                self._bytes -= self._cost(self._items.pop(key))
            self._items[key] = value
            self._bytes += self._cost(value)
            while self._bytes > self._max and len(self._items) > 1:
                _, old = self._items.popitem(last=False)
                self._bytes -= self._cost(old)

    def pop(self, key, default=None):
        with self._lock:
            if key not in self._items:
                return default
            value = self._items.pop(key)
            self._bytes -= self._cost(value)
            return value

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
            self._bytes = 0

    def __len__(self) -> int:
        return len(self._items)


_cache = _PixmapLRU(384 * 1024 * 1024)
_thumb_cache = _PixmapLRU(128 * 1024 * 1024)


def get_texture_thumb_pixmap(tex_path, max_dim: int = 192):
    """Fast grid thumbnail decode (smaller mips for PCT, separate cache)."""
    key = (tex_path, max_dim)
    if key not in _thumb_cache:
        if tex_path.startswith(PCTVFS_PREFIX):
            root = get_game_root()
            vfs = tex_path[len(PCTVFS_PREFIX):]
            pil = load_pct_vfs_pil(vfs, root, max_dim=max_dim) if root else None
            _thumb_cache[key] = pil_to_pixmap(pil) if pil else None
        elif _is_plain_texture_path(tex_path):
            pil = load_texture_pil(tex_path, max_dim=max_dim)
            _thumb_cache[key] = pil_to_pixmap(pil) if pil else None
        else:
            _thumb_cache[key] = get_texture_pixmap(tex_path)
    return _thumb_cache.get(key)


def get_texture_pixmap(tex_path):
    if tex_path not in _cache:
        if tex_path.startswith(PCTVFS_PREFIX):
            root = get_game_root()
            pil = load_pct_vfs_pil(tex_path[len(PCTVFS_PREFIX):], root) if root else None
            _cache[tex_path] = pil_to_pixmap(pil) if pil else None
        elif tex_path.startswith(PAKIMG_PREFIX):
            try:
                _, pak_name, vfs = tex_path.split(':', 2)
                raw = read_file(pak_name, vfs)
                if raw:
                    from PyQt6.QtGui import QImageReader
                    from PyQt6.QtCore import QBuffer, QByteArray
                    reader = QImageReader()
                    buf = QBuffer()
                    buf.setData(QByteArray(raw))
                    reader.setDevice(buf)
                    qimg = reader.read()
                    _cache[tex_path] = QPixmap.fromImage(qimg) if qimg and not qimg.isNull() else None
                else:
                    _cache[tex_path] = None
            except Exception:
                _cache[tex_path] = None
        elif tex_path.startswith('font_main/'):
            pil = load_font_atlas_pil()
            _cache[tex_path] = pil_to_pixmap(pil) if pil else None
        elif tex_path.endswith('.bsvg') or tex_path.startswith('svg/'):
            qimg = bsvg_to_qimage(tex_path)
            _cache[tex_path] = QPixmap.fromImage(qimg) if qimg else None
        elif tex_path.endswith('.ttf') or tex_path.endswith('.otf'):
            name = tex_path.split('/')[-1].replace('.ttf','').replace('.otf','').replace('_',' ')
            from PyQt6.QtGui import QFont, QImage as QI2, QPainter, QColor
            from PyQt6.QtCore import Qt as Qt2
            img = QI2(256, 64, QI2.Format.Format_ARGB32)
            img.fill(QColor(20,20,20,255))
            p = QPainter(img)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QColor('#F0B800'))
            f = QFont('Segoe UI', 10)
            p.setFont(f)
            p.drawText(img.rect(), int(Qt2.AlignmentFlag.AlignCenter) | int(Qt2.TextFlag.TextWordWrap), name)
            p.end()
            _cache[tex_path] = QPixmap.fromImage(img)
        else:
            pil = load_texture_pil(tex_path)
            _cache[tex_path] = pil_to_pixmap(pil) if pil else None
    return _cache.get(tex_path)

_DEFAULT_PAK = None
def _get_default():
    global _DEFAULT_PAK
    with _LOCK:
        if _DEFAULT_PAK is None and PAKS_DIR is not None:
            p = PAKS_DIR / 'default.pak'
            if p.exists(): _DEFAULT_PAK = zipfile.ZipFile(p)
        return _DEFAULT_PAK

def load_font_atlas_pil():
    z = _get_default()
    if z is None: return None
    try:
        meta = z.read('font_main/font_main_meta.ps').decode('utf-8')
        m = re.search(r'w\s*=\s*(\d+)', meta)
        w = int(m.group(1)) if m else 512
        m = re.search(r'h\s*=\s*(\d+)', meta)
        h = int(m.group(1)) if m else 512
        data = z.read('font_main/font_main_00_0.pct_mip')
        bw, bh = (w+3)//4, (h+3)//4
        if len(data) >= bw * bh * 16:
            raw = texture2ddecoder.decode_bc3(data[:bw*bh*16], w, h)
            return Image.frombytes('RGBA', (w, h), raw, 'raw', ('BGRA'))
    except Exception: return None
    return None

_OTHER_PAK = None
def _get_other():
    global _OTHER_PAK
    with _LOCK:
        if _OTHER_PAK is None and PAKS_DIR is not None:
            p = PAKS_DIR / 'default_other.pak'
            if p.exists(): _OTHER_PAK = zipfile.ZipFile(p)
        return _OTHER_PAK

# BSVG binary command table.
# Byte sizes are the TOTAL argument payload for each command code,
# all must be multiples of 4 (each argument is a float32).
#   0 = MoveTo      → 2 floats (x, y)         = 8 bytes
#   1 = LineTo      → 2 floats (x, y)         = 8 bytes
#   2 = CubicBezier → 6 floats (x1,y1,x2,y2,x,y) = 24 bytes
#   3 = ColorMarker → 1 float (ignored)        = 4 bytes  (overlaps color header)
#   4 = ClosePath   → 0 bytes
#   5 = LineTo2     → 2 floats (x, y)         = 8 bytes  (same as cmd 1)
#   6 = CubicBez2   → 6 floats                = 24 bytes (same as cmd 2)
#   7 = EndShape    → 0 bytes (shape boundary marker)
#   8 = StartShape  → 0 bytes (shape boundary marker)
#   9 = QuadBezier  → 4 floats (x1,y1,x,y)   = 16 bytes
_BSVG_CMD_BYTES = {0: 8, 1: 8, 2: 24, 3: 4, 4: 0, 5: 8, 6: 24, 7: 0, 8: 0, 9: 8}

# Map command byte → SVG command letter (None = no geometry emitted)
#  cmd 0,1,2 = absolute (M/L/C); cmd 5,6 = relative (l/c)
_BSVG_CMD_SVG = {0: 'M', 1: 'L', 2: 'C', 4: 'Z', 5: 'l', 6: 'c'}

# Game theme gold — used when cmd3 carries 0xFFFFFFFF (inherit / tint in-engine).
_BSVG_THEME_GOLD = (240, 184, 0, 255)


def _bsvg_cmd3_color(raw, current=_BSVG_THEME_GOLD):
    """Decode cmd3 BGRA payload. 0xFFFFFFFF means inherit theme gold, not literal white."""
    if len(raw) < 4:
        return current
    b2, g2, r2, a2 = raw[0], raw[1], raw[2], raw[3]
    if a2 == 0:
        return current
    if raw == b'\xff\xff\xff\xff':
        return _BSVG_THEME_GOLD
    return (r2, g2, b2, a2)


def bsvg_get_size(data):
    """Return (width, height) from raw BSVG bytes, or (None, None) on failure."""
    if not data or len(data) < 12 or data[:4] != b'BSVG':
        return None, None
    import math
    w = struct.unpack('<f', data[4:8])[0]
    h = struct.unpack('<f', data[8:12])[0]
    if math.isfinite(w) and math.isfinite(h) and w > 0 and h > 0:
        return w, h
    return None, None


def bsvg_parse(data):
    """Parse a BSVG binary blob into shape layers + dimensions.

    Returns (shapes, width, height) where shapes is a list of
    (svg_path_str, (r, g, b, a)).  Returns (None, None, None) on error.

    Header layout (confirmed by game binary at FUN_7ff73f79a630):
      [0-3]  magic 'BSVG'
      [4-7]  width  float32
      [8-11] height float32
      [12+]  command stream (single-byte opcodes 0-9, each with fixed arg size
             from _BSVG_CMD_BYTES table; bytes > 9 are extension markers)
    """
    import math
    if len(data) < 12 or data[:4] != b'BSVG':
        return None, None, None

    w = struct.unpack('<f', data[4:8])[0]
    h = struct.unpack('<f', data[8:12])[0]

    if not (math.isfinite(w) and math.isfinite(h) and w > 0 and h > 0):
        return None, None, None

    shape_color = _BSVG_THEME_GOLD
    parts = []
    has_m = False
    shapes = []
    cur_x = 0.0
    cur_y = 0.0

    def _flush_shape():
        nonlocal parts, has_m
        if not parts:
            return
        shapes.append((' '.join(parts), shape_color))
        parts = []
        has_m = False

    i = 12  # confirmed: game's parser starts at byte 12

    # Extended BSVG variants: some files begin with a metadata/transform
    # header block before the first real command stream.  The block always
    # ends with at least 6 consecutive null bytes immediately before the
    # first real StartShape opcode (0x08).
    #
    # Variant A – byte 12 == 0x04:  block starts directly with 0x04.
    # Variant B – byte 12 == 0x08 followed by 0x04 (fake StartShape +
    #             ClosePath acting as a wrapper for metadata garbage).
    _META_END = b'\x00\x00\x00\x00\x00\x00\x08'
    _needs_header_skip = (
        (i < len(data) and data[i] == 0x04)
        or (i + 1 < len(data) and data[i] == 0x08 and data[i + 1] == 0x04)
    )
    if _needs_header_skip:
        pat = data.find(_META_END, 12)
        if pat < 0:
            return None, None, None
        i = pat + 6  # advance past the zeros so i points at the 0x08 byte

    while i < len(data):
        cmd = data[i]

        if cmd > 9:
            # Unknown command byte: signals the start of an inter-shape
            # metadata block.  These blocks always end with 6 zero bytes
            # followed by a real StartShape (0x08).  Jump there directly
            # rather than crawling byte-by-byte and risking garbage path
            # accumulation from coincidentally valid bytes in the block.
            _flush_shape()
            pat = data.find(_META_END, i + 1)
            if pat >= 0 and pat - i <= 300:
                i = pat + 6  # jump to the cmd8 of the next real shape
            else:
                i += 1
            continue

        arg_bytes = _BSVG_CMD_BYTES.get(cmd, 0)
        svg_cmd = _BSVG_CMD_SVG.get(cmd)

        cmd_start = i
        i += 1

        if arg_bytes == 0:
            if cmd == 4:
                if has_m:
                    parts.append('Z')
            elif cmd == 7:
                if has_m:
                    parts.append('Z')
                    has_m = False
                _flush_shape()
            elif cmd == 8:
                _flush_shape()
            continue

        arg_end = i + arg_bytes
        if arg_end > len(data):
            break

        if cmd == 3 and arg_bytes == 4:
            raw = data[cmd_start + 1:cmd_start + 5]
            shape_color = _bsvg_cmd3_color(raw, shape_color)
            i = arg_end
            continue

        # cmd 9 = GoTo (set current position, emit no SVG geometry)
        if cmd == 9 and arg_bytes == 8:
            if i + 8 <= len(data):
                cur_x = struct.unpack('<f', data[i:i + 4])[0]
                cur_y = struct.unpack('<f', data[i + 4:i + 8])[0]
            i = arg_end
            continue

        vals = []
        j = i
        nan_found = False
        while j + 4 <= arg_end:
            v = struct.unpack('<f', data[j:j + 4])[0]
            j += 4
            if not math.isfinite(v):
                nan_found = True
                if not vals:  # first value is NaN → sub-stream mode for cmd 2
                    pass
                else:
                    vals = None
                break
            if abs(v) > 1_000_000:
                vals = None
                break
            vals.append(v)

        i = arg_end

        if vals is None or not vals:
            # NaN detected in first float of cmd 2 → enter sub-stream mode
            # Re-read the arg bytes as a standard command sub-stream
            if cmd == 2 and nan_found and not vals:
                i = cmd_start + 1  # rewind to first arg byte
            continue

        if svg_cmd == 'M' and len(vals) >= 2:
            cur_x, cur_y = vals[0], vals[1]
            parts.append('M {:.4f} {:.4f}'.format(vals[0], vals[1]))
            has_m = True

        elif svg_cmd == 'L' and len(vals) >= 2:
            cur_x, cur_y = vals[0], vals[1]
            op = 'M' if not has_m else 'L'
            parts.append('{} {:.4f} {:.4f}'.format(op, vals[0], vals[1]))
            has_m = True

        elif svg_cmd == 'l' and len(vals) >= 2:
            dx, dy = vals[0], vals[1]
            if not has_m:
                parts.append('M {:.4f} {:.4f}'.format(cur_x, cur_y))
                has_m = True
            parts.append('l {:.4f} {:.4f}'.format(dx, dy))
            cur_x += dx; cur_y += dy

        elif svg_cmd == 'C' and len(vals) >= 6:
            # BSVG stores cubic bezier as (end_x, end_y, c1x, c1y, c2x, c2y)
            # SVG C command expects: C c1x c1y c2x c2y end_x end_y
            ex, ey = vals[0], vals[1]
            cur_x, cur_y = ex, ey
            if not has_m:
                parts.append('M {:.4f} {:.4f}'.format(ex, ey))
                has_m = True
            parts.append(
                'C {:.4f} {:.4f} {:.4f} {:.4f} {:.4f} {:.4f}'.format(
                    vals[2], vals[3], vals[4], vals[5], ex, ey)
            )

        elif svg_cmd == 'c' and len(vals) >= 6:
            # BSVG relative: (end_dx, end_dy, c1dx, c1dy, c2dx, c2dy)
            dx, dy = vals[0], vals[1]
            if not has_m:
                parts.append('M {:.4f} {:.4f}'.format(cur_x, cur_y))
                has_m = True
            parts.append(
                'c {:.4f} {:.4f} {:.4f} {:.4f} {:.4f} {:.4f}'.format(
                    vals[2], vals[3], vals[4], vals[5], dx, dy)
            )
            cur_x += dx; cur_y += dy

        elif svg_cmd == 'Q' and len(vals) >= 4:
            cur_x, cur_y = vals[2], vals[3]
            if not has_m:
                parts.append('M {:.4f} {:.4f}'.format(vals[2], vals[3]))
                has_m = True
            parts.append('Q {:.4f} {:.4f} {:.4f} {:.4f}'.format(*vals[:4]))

    _flush_shape()

    if not shapes:
        return None, None, None

    import math as _m
    for path_str, _ in shapes:
        for tok in path_str.split():
            try:
                v = float(tok)
                if not _m.isfinite(v) or abs(v) > 1_000_000:
                    return None, None, None
            except ValueError:
                pass

    return shapes, w, h

def _render_svg_qimage(svg_text, w, h, scale=24):
    from PyQt6.QtCore import QByteArray, QRectF
    from PyQt6.QtGui import QImage, QPainter, QColor
    from PyQt6.QtSvg import QSvgRenderer
    sw = max(1, int(w * scale)); sh = max(1, int(h * scale))
    img = QImage(sw, sh, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer = QSvgRenderer(QByteArray(svg_text.encode('utf-8')))
    if renderer.isValid(): renderer.render(painter, QRectF(0, 0, sw, sh))
    painter.end()
    return img

def _color_to_hex(r, g, b, a):
    """Convert RGBA integers (0-255) to an SVG colour string."""
    if a < 255:
        return 'rgba({},{},{},{:.3f})'.format(r, g, b, a / 255.0)
    return '#{:02X}{:02X}{:02X}'.format(r, g, b)


def _bsvg_raw_to_svg(data):
    """Parse raw BSVG bytes and return a complete SVG string, or None on failure."""
    shapes, w, h = bsvg_parse(data)
    if not shapes or not w or not h:
        # Show a placeholder for undecodable files (extension bytecode)
        if w and h and w > 0 and h > 0:
            placeholder = (
                '<svg xmlns="http://www.w3.org/2000/svg" '
                'viewBox="0 0 {w:.1f} {h:.1f}">'
                '<rect x="0.5" y="0.5" width="{w1:.1f}" height="{h1:.1f}" '
                'fill="none" stroke="#666" stroke-width="0.5" rx="2"/>'
                '<text x="{cx:.1f}" y="{cy:.1f}" text-anchor="middle" '
                'fill="#888" font-size="4" font-family="sans-serif">?</text>'
                '</svg>'
            ).format(w=w, h=h, w1=w - 1, h1=h - 1, cx=w / 2, cy=h / 2 + 1)
            return placeholder, w, h
        return None, None, None

    path_elements = []
    for path_str, color in shapes:
        r, g, b, a = color
        if a == 0:
            fill = '#F0B800'
        else:
            fill = _color_to_hex(r, g, b, a)
        path_elements.append(
            '<path d="{d}" fill="{fill}" fill-rule="evenodd"/>'.format(d=path_str, fill=fill)
        )

    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" '
        'viewBox="0 0 {w:.4f} {h:.4f}">{paths}</svg>'
    ).format(w=w, h=h, paths=''.join(path_elements))
    return svg, w, h


def _build_bsvg_svg(tex_path):
    z = _get_other()
    if z is None:
        return None
    try:
        data = z.read(tex_path)
        svg, w, h = _bsvg_raw_to_svg(data)
        if svg is None:
            return None
        name = tex_path.rstrip('/').split('/')[-1].replace('.bsvg', '.svg')
        return svg, name
    except Exception:
        return None


def get_texture_svg(tex_path):
    if tex_path.endswith('.bsvg') or tex_path.startswith('svg/'):
        return _build_bsvg_svg(tex_path)
    return None


def bsvg_to_qimage(tex_path):
    try:
        # If it's an .svg.asset text file instead of binary BSVG, it lives in resources.pak
        if tex_path.endswith('.svg.asset'):
            zr = _get_resources()
            if not zr: return None
            data = zr.read(tex_path)
            text = data.decode('utf-8', errors='ignore')
            import re
            m = re.search(r'bytecodeBlob:\s*(\S+\.bsvg)', text)
            if not m:
                return None
            bsvg_name = m.group(1)
            parts = tex_path.split('/')
            tex_path = '/'.join(parts[:-1]) + '/' + bsvg_name
            
        # Read actual BSVG binary from default_other.pak
        z = _get_other()
        if not z: return None
        data = z.read(tex_path)
        
        svg, w, h = _bsvg_raw_to_svg(data)
        if svg is None:
            return None
        return _render_svg_qimage(svg, w, h)
    except Exception:
        return None

def get_font_bytes(tex_path):
    z = _get_other()
    if z is None: return None
    try: return z.read(tex_path)
    except Exception: return None

# === NEW: Universal PAK file reader ===

_TEXT_EXTENSIONS = {'.txt', '.xml', '.json', '.js', '.html', '.htm', '.css', '.yaml', '.yml', '.md',
                   '.ps', '.ssc', '.sso', '.prop', '.cls', '.td', '.mm', '.fx', '.hlsl', '.vsh',
                   '.psh', '.csh', '.hsh', '.dsh', '.sdrproj', '.sd', '.str', '.csv', '.cfg',
                   '.conf', '.ini', '.log', '.bat', '.sh', '.py', '.lua', '.s3dprs', '.mtl_mutator',
                   '.part_aliases', '.link', '.view', '.ags', '.xseq'}

def is_text_file(filename):
    ext = os.path.splitext(filename)[1].lower()
    return ext in _TEXT_EXTENSIONS

# Cache for PAK file listings
_pak_archives = {}

def _get_pak(name):
    """Open a PAK file by name (e.g. 'resources.pak', 'default/default_other.pak')."""
    with _LOCK:
        if name not in _pak_archives:
            if name == 'resources.pak':
                _pak_archives[name] = _get_resources()
            elif name.startswith('default/') and PAKS_DIR is not None:
                path = PAKS_DIR / name[8:]
                if path.exists():
                    _pak_archives[name] = zipfile.ZipFile(path)
            elif name.startswith('pct/'):
                idx = name.split('_')[2] if 'pct_' in name else '0'
                _pak_archives[name] = _get_pct(int(idx))
        return _pak_archives.get(name)

def scan_all_files():
    """Return a dict of {pak_name: file_count} — contents are loaded on demand."""
    result = {}
    # resources.pak
    try:
        z = _get_resources()
        result['resources.pak'] = len(z.namelist())
    except Exception: pass
    
    # All PAKs in default/ directory (skip large chunk-only PAKs)
    if PAKS_DIR and PAKS_DIR.exists():
        for f in sorted(PAKS_DIR.iterdir()):
            if not f.name.endswith('.pak'): continue
            if any(f.name.startswith(p) for p in ('default_pct_', 'default_video_', 'default_tpl_')):
                continue
            try:
                with zipfile.ZipFile(f) as z:
                    result['default/' + f.name] = len(z.namelist())
            except Exception: pass
    
    # Scene PAKs
    scenes_dir = PAKS_DIR / 'scenes'
    if scenes_dir.exists():
        for f in sorted(scenes_dir.iterdir()):
            if not f.name.endswith('.pak'): continue
            try:
                with zipfile.ZipFile(f) as z:
                    result['default/scenes/' + f.name] = len(z.namelist())
            except Exception: pass
    
    return result

def list_pak_files(pak_name):
    """Get the list of files in a PAK. Returns [(path, size, is_text), ...]."""
    if pak_name == 'resources.pak':
        archive = _get_resources()
        if archive is None:
            return []
        try:
            return [(n, zinfo.file_size, is_text_file(n)) for n, zinfo in sorted(archive.NameToInfo.items()) if not n.endswith('/')]
        except Exception:
            return []
    path = None
    if pak_name.startswith('default/scenes/'):
        path = PAKS_DIR / 'scenes' / pak_name[15:]
    elif pak_name.startswith('default/'):
        path = PAKS_DIR / pak_name[8:]
    if path is None or not path.exists():
        return []
    try:
        with zipfile.ZipFile(path, 'r') as archive:
            return [(n, zinfo.file_size, is_text_file(n)) for n, zinfo in sorted(archive.NameToInfo.items()) if not n.endswith('/')]
    except Exception:
        return []

def is_binary_data(data, sample_size=1024):
    """Check if bytes look like binary or text by examining content."""
    if not data: return True
    sample = data[:sample_size]
    control = sum(1 for b in sample if b == 0 or (b < 32 and b not in (9, 10, 13)))
    return control > len(sample) * 0.05

def detect_file_type(data, filename):
    """Detect if file is text, image, font, or binary based on content."""
    if not data: return 'binary'
    ext = os.path.splitext(filename)[1].lower()
    if data[:4] == b'BSVG': return 'bsvg'
    if data[:3] == b'\xff\xd8\xff': return 'image'
    if data[:4] == b'\x89PNG': return 'image'
    if data[:4] == b'DDS ': return 'image'
    if ext in ('.ttf', '.otf'): return 'font'
    if ext in ('.texture',) or '.texture.asset' in filename: return 'texture'
    if ext in ('.pct', '.pct_mip', '.pct.resource'): return 'texture_pct'
    if not is_binary_data(data): return 'text'
    return 'binary'

def decode_pct(data, max_dim=256):
    """Decode a standalone .pct file (text meta header + compressed blocks)."""
    try:
        text = data.decode('utf-8', errors='replace')
        hdr, mips = parse_meta(text)
        if 'sx' not in hdr or 'sy' not in hdr:
            return None
        w, h = hdr['sx'], hdr['sy']
        fmt = hdr.get('format', 0x32)
        # Find last mip line in decoded text to locate binary start
        last_mip_line = ''
        for line in text.splitlines():
            ls = line.strip()
            if ls.startswith('- '):
                last_mip_line = ls
        if not last_mip_line:
            return None
        # Search raw bytes for last occurrence of that mip line
        line_bytes = last_mip_line.encode('utf-8')
        idx = data.rfind(line_bytes)
        if idx < 0:
            return None
        raw_start = idx + len(line_bytes)
        while raw_start < len(data) and data[raw_start:raw_start+1] in (b'\n', b'\r'):
            raw_start += 1
        raw = data[raw_start:]
        if not raw:
            return None
        # The block data is laid out for the full w x h, so decode at full size and
        # shrink afterwards (decoding with clamped dimensions produced garbage).
        pil = decode_texture(raw, w, h, fmt)
        if pil is not None and max_dim and max(pil.size) > max_dim:
            pil.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        return pil
    except Exception:
        return None

def read_file(pak_name, file_path):
    """Read raw bytes of a file from its PAK."""
    with _LOCK:
        if pak_name not in _pak_archives:
            if pak_name == 'resources.pak':
                _pak_archives[pak_name] = _get_resources()
            elif pak_name.startswith('default/') and PAKS_DIR is not None:
                path = PAKS_DIR / pak_name[8:]
                if path.exists():
                    _pak_archives[pak_name] = zipfile.ZipFile(path)
                else:
                    full = PAKS_DIR / pak_name.replace('default/', '')
                    if full.exists():
                        _pak_archives[pak_name] = zipfile.ZipFile(full)
            elif PAKS_DIR:
                full = PAKS_DIR / pak_name.replace('default/', '')
                if full.exists():
                    _pak_archives[pak_name] = zipfile.ZipFile(full)
        archive = _pak_archives.get(pak_name)
    if archive is None: return None
    try: return archive.read(file_path)
    except (KeyError, OSError, ValueError, zipfile.BadZipFile): return None

def decode_text_bytes(data: bytes) -> tuple[str, str, str]:
    """Decode text bytes with a codec that round-trips them. Returns (text, codec, label).

    UTF-16 is only assumed when the data starts with a UTF-16 BOM; any other
    non-UTF-8 data is cp1252 (latin-1 when cp1252 has undefined bytes).
    """
    if data.startswith(codecs.BOM_UTF8):
        try:
            return data.decode("utf-8-sig"), "utf-8-sig", "UTF-8 (BOM)"
        except UnicodeDecodeError:
            pass
    else:
        try:
            return data.decode("utf-8"), "utf-8", "UTF-8"
        except UnicodeDecodeError:
            pass
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        try:
            return data.decode("utf-16"), "utf-16", "UTF-16 (BOM)"
        except UnicodeDecodeError:
            pass
    try:
        return data.decode("cp1252"), "cp1252", "Windows-1252"
    except UnicodeDecodeError:
        return data.decode("latin-1"), "latin-1", "Latin-1"


def encode_text_bytes(text: str, codec: str, original: bytes = b"") -> bytes:
    """Encode editor text back to bytes using the original file's conventions.

    Restores CRLF line endings when ``original`` used them (Qt editors return
    ``\\n``) and keeps the original UTF-16 BOM / byte order.
    """
    try:
        had_crlf = "\r\n" in original.decode(codec, errors="replace")
    except LookupError:
        had_crlf = b"\r\n" in original
    if had_crlf:
        text = text.replace("\r\n", "\n").replace("\n", "\r\n")
    if codec == "utf-16":
        bom = original[:2]
        if bom == codecs.BOM_UTF16_BE:
            return bom + text.encode("utf-16-be")
        return codecs.BOM_UTF16_LE + text.encode("utf-16-le")
    return text.encode(codec)


def read_text_file(pak_name, file_path):
    """Read and decode a text file from its PAK. Returns (text, encoding) or None."""
    data = read_file(pak_name, file_path)
    if data is None: return None
    text, codec, _label = decode_text_bytes(data)
    return text, codec

def file_exists(pak_name, file_path):
    archive = _get_pak(pak_name)
    if archive is None:
        if pak_name == 'resources.pak':
            archive = _get_resources()
        elif PAKS_DIR:
            full = PAKS_DIR / pak_name.replace('default/', '')
            if full.exists():
                with _LOCK:
                    archive = _pak_archives.get(pak_name)
                    if archive is None:
                        archive = zipfile.ZipFile(full)
                        _pak_archives[pak_name] = archive
    if archive is None: return False
    try:
        archive.getinfo(file_path)
        return True
    except KeyError:
        return False

PCTVFS_PREFIX = "pctvfs:"
PAKIMG_PREFIX = "pakimg:"
_IMAGE_EXTS = ('.png', '.jpg', '.jpeg', '.dds', '.tga', '.bmp', '.webp')


def build_index():
    """Build categorized index of textures/BSVG/PCT/raw images for thumbnail browsing."""
    if RESOURCES is None or not RESOURCES.exists():
        raise RuntimeError("Call set_game_dir() first.")
    cats = {}
    with zipfile.ZipFile(RESOURCES) as z:
        names = z.namelist()
        for entry in names:
            if not entry.endswith('.texture.asset'):
                continue
            parts = entry.split('/')
            cat = 'misc'
            for p in parts:
                if p.startswith('package_'):
                    cat = p
                    break
            name = parts[-1].replace('.texture.asset', '').replace('.svg.asset', '')
            path = entry if entry.endswith('.svg.asset') else '/'.join(parts[:-1]).replace('.asset', '')
            cats.setdefault(cat, []).append((name, path))
        for entry in names:
            if entry.endswith('.pct.resource'):
                name = entry.split('/')[-1].replace('.pct.resource', '')
                cat = _pct_image_category(entry)
                cats.setdefault(cat, []).append((name, f"{PCTVFS_PREFIX}{entry}"))
            else:
                ext = os.path.splitext(entry)[1].lower()
                if ext in _IMAGE_EXTS:
                    name = entry.split('/')[-1]
                    cats.setdefault('images_raw', []).append(
                        (name, f"{PAKIMG_PREFIX}resources.pak:{entry}")
                    )
    def _index_raw_images(pak_name, archive):
        for n in archive.namelist():
            ext = os.path.splitext(n)[1].lower()
            if ext in _IMAGE_EXTS:
                name = n.split('/')[-1]
                cats.setdefault('images_raw', []).append(
                    (name, f"{PAKIMG_PREFIX}{pak_name}:{n}")
                )

    dz = _get_default()
    if dz:
        for n in dz.namelist():
            if n.endswith('.pct_mip') and n.startswith('font_main/'):
                name = n.replace('.pct_mip', '').replace('/', '_')
                cats.setdefault('font_main', []).append((name, n))
        _index_raw_images('default/default.pak', dz)

    oz = _get_other()
    if oz:
        for n in oz.namelist():
            if n.endswith('.bsvg'):
                parts = n.split('/')
                cat = 'bsvg'
                for p in parts:
                    if p.startswith('package_'): cat = p; break
                name = parts[-1].replace('.bsvg', '')
                cats.setdefault(cat, []).append((name, n))
            elif n.endswith('.ttf') or n.endswith('.otf'):
                name = n.split('/')[-1]
                cats.setdefault('fonts', []).append((name, n))
        _index_raw_images('default/default_other.pak', oz)

    # Scan scene PAKs for raw images and .bsvg / .pct.resource
    if PAKS_DIR and PAKS_DIR.exists():
        scenes_dir = PAKS_DIR / 'scenes'
        if scenes_dir.is_dir():
            for f in sorted(scenes_dir.iterdir()):
                if not f.name.endswith('.pak'):
                    continue
                try:
                    with zipfile.ZipFile(f) as z:
                        for n in z.namelist():
                            ext = os.path.splitext(n)[1].lower()
                            if ext in _IMAGE_EXTS:
                                name = n.split('/')[-1]
                                cats.setdefault('images_raw', []).append(
                                    (name, f"{PAKIMG_PREFIX}default/scenes/{f.name}:{n}")
                                )
                            elif n.endswith('.bsvg'):
                                parts = n.split('/')
                                name = parts[-1].replace('.bsvg', '')
                                cats.setdefault('bsvg', []).append((name, n))
                            elif n.endswith('.pct.resource'):
                                name = n.split('/')[-1].replace('.pct.resource', '')
                                cat = _pct_image_category(n)
                                cats.setdefault(cat, []).append((name, f"{PCTVFS_PREFIX}{n}"))
                except Exception:
                    continue

    # Scan remaining default_*.pak (non-pct, non-video, non-tpl) for raw images
    if PAKS_DIR and PAKS_DIR.exists():
        for f in sorted(PAKS_DIR.iterdir()):
            if not f.name.endswith('.pak'):
                continue
            if any(f.name.startswith(p) for p in ('default_pct_', 'default_video_', 'default_tpl_')):
                continue
            if f.name in ('default.pak', 'default_other.pak'):
                continue  # already scanned above
            try:
                with zipfile.ZipFile(f) as z:
                    _index_raw_images(f'default/{f.name}', z)
            except Exception:
                continue

    for k in cats: cats[k].sort(key=lambda x: x[0])
    return cats
