"""Livery and sound bank matching helpers."""
import re

__all__ = [
    "_paint_finish_label", "_score_livery_key_to_truck_id", "_normalize_vhc_match_key",
    "_sound_lookup_keys", "_livery_truck_key_from_vfs",
]

from app.constants import _LIVERY_PART_SUFFIXES, _PAINT_FINISH_BY_ID, _SOUND_BANK_ALIASES


def _paint_finish_label(material_id: str) -> str:
    return _PAINT_FINISH_BY_ID.get(material_id, (material_id, ""))[0]


def _score_livery_key_to_truck_id(key: str, truck_id: str) -> int:
    """Fuzzy match a livery texture stem to a trucks.json game id."""
    key = key.lower()
    tid = re.sub(r"_(new|res|old|ai)$", "", truck_id.lower())
    if key == tid:
        return 300
    if tid.startswith(key + "_") or key.startswith(tid + "_"):
        return 250
    if tid in key or key in tid:
        return 200
    key_t = key.split("_")
    tid_t = tid.split("_")
    prefix = 0
    for a, b in zip(key_t, tid_t):
        if a == b:
            prefix += 1
        else:
            break
    if prefix >= 3:
        return 120 + prefix * 15
    overlap = set(key_t) & set(tid_t)
    if len(overlap) >= 3:
        return 60 + len(overlap) * 12
    if len(overlap) >= 2:
        brand = key.split("_")[0]
        if brand and brand == tid.split("_")[0]:
            return 35 + len(overlap) * 10
    return 0


def _normalize_vhc_match_key(key: str) -> str:
    """Normalize truck/sound ids so etv89≈etv_89, typea≈type_a, etc."""
    s = key.lower()
    s = re.sub(r"_(new|res|old|ai)$", "", s)
    if s.startswith("base_"):
        s = s[5:]
    s = s.replace("typea", "type_a")
    s = re.sub(r"etv(\d)", r"etv_\1", s)
    s = re.sub(r"39331", "", s)
    s = re.sub(r"_+", "_", s).strip("_")
    return s


def _sound_lookup_keys(truck_key: str, truck_id: str | None) -> list[str]:
    keys: list[str] = []
    for raw in (truck_key, truck_id or ""):
        if not raw:
            continue
        low = raw.lower()
        base = re.sub(r"_(new|res|old|ai)$", "", low)
        keys.extend([low, base])
        for candidate in (base, low):
            alias = _SOUND_BANK_ALIASES.get(candidate)
            if not alias and candidate.startswith("base_"):
                alias = _SOUND_BANK_ALIASES.get(candidate[5:])
            if alias:
                keys.append(alias)
    out: list[str] = []
    seen: set[str] = set()
    for k in keys:
        if k and k not in seen:
            seen.add(k)
            out.append(k)
    return out


def _livery_truck_key_from_vfs(vfs: str) -> str:
    fn = vfs.split("/")[-1].replace(".pct.resource", "")
    fn = re.sub(r"_livery_0\d+_cc$", "", fn)
    for hint in sorted(_LIVERY_PART_SUFFIXES, key=len, reverse=True):
        token = f"_{hint}"
        if fn.endswith(token):
            return fn[: -len(token)]
    if "_" in fn:
        return fn.rsplit("_", 1)[0]
    return fn