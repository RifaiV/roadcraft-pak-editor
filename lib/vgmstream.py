"""Decode WEM/BNK to WAV via vgmstream-cli (binary lives in tools/)."""
import hashlib, io, os, subprocess, sys, tempfile, urllib.request, zipfile
from pathlib import Path

if getattr(sys, "frozen", False):
    TOOLS_BIN = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming")) / "RoadCraftPakEditor" / "tools"
else:
    TOOLS_BIN = Path(__file__).resolve().parent.parent / "tools"
VGSTREAM_EXE = TOOLS_BIN / "vgmstream-cli.exe"
VGSTREAM_URL = "https://github.com/vgmstream/vgmstream/releases/download/r2117/vgmstream-win64.zip"
# SHA-256 of the r2117 vgmstream-win64.zip release asset. The download is rejected if it differs.
VGSTREAM_SHA256 = "6c4a8a3813864fefed081bbd337dbc0ad93bf88e0b92f5db98d7ab258b22dc6c"
_MAX_DOWNLOAD = 32 * 1024 * 1024
# Only these files are extracted from the archive; the license is renamed so it can't clash.
_ALLOWED = {
    "vgmstream-cli.exe": "vgmstream-cli.exe",
    "COPYING": "vgmstream-COPYING.txt",
}


def has_any():
    return VGSTREAM_EXE.exists()


def _extract_name(member: str) -> str | None:
    name = member.replace("\\", "/").rsplit("/", 1)[-1]
    if name in _ALLOWED:
        return _ALLOWED[name]
    if name.lower().endswith(".dll") and "/" not in member.replace("\\", "/").strip("/"):
        return name
    return None


def download_vgmstream():
    if has_any():
        return True
    print("Downloading vgmstream (4.3 MB)...")
    sys.stdout.flush()
    try:
        req = urllib.request.Request(VGSTREAM_URL, headers={"User-Agent": "RoadCraft-Pak-Editor"})
        with urllib.request.urlopen(req, timeout=120) as resp:
            payload = resp.read(_MAX_DOWNLOAD + 1)
        if len(payload) > _MAX_DOWNLOAD:
            print("Download failed: file is larger than expected.")
            return False
        digest = hashlib.sha256(payload).hexdigest()
        if digest != VGSTREAM_SHA256:
            print(f"Download failed: checksum mismatch (got {digest}). Nothing was installed.")
            return False
        TOOLS_BIN.mkdir(parents=True, exist_ok=True)
        staged: list[tuple[Path, Path]] = []
        with zipfile.ZipFile(io.BytesIO(payload)) as z, \
                tempfile.TemporaryDirectory(dir=TOOLS_BIN) as stage_dir:
            for info in z.infolist():
                if info.is_dir():
                    continue
                name = _extract_name(info.filename)
                if not name:
                    continue
                tmp = Path(stage_dir) / name
                tmp.write_bytes(z.read(info))
                staged.append((tmp, TOOLS_BIN / name))
            if not any(dst == VGSTREAM_EXE for _, dst in staged):
                print("Download failed: vgmstream-cli.exe missing from archive.")
                return False
            for tmp, dst in staged:
                os.replace(tmp, dst)
        return has_any()
    except Exception as e:
        print(f"Download failed: {e}")
        return False

def convert_to_wav(input_path, output_path=None):
    """Convert WEM/BNK to WAV using vgmstream. Returns output path or None."""
    if output_path is None:
        output_path = str(Path(input_path).with_suffix('.wav'))
    if not has_any():
        return None
    try:
        r = subprocess.run(
            [str(VGSTREAM_EXE), '-o', str(output_path), str(input_path)],
            capture_output=True, timeout=300, cwd=str(TOOLS_BIN))
        if r.returncode == 0 and os.path.exists(output_path) and os.path.getsize(output_path) > 0:
            return output_path
        # Log stderr for debugging
        err = r.stderr.decode(errors='replace')[:500]
        if err.strip():
            print(f"vgmstream error: {err}", file=sys.stderr)
        return None
    except subprocess.TimeoutExpired:
        print(f"vgmstream timeout on {input_path}", file=sys.stderr)
        return None
    except Exception as e:
        print(f"vgmstream exception: {e}", file=sys.stderr)
        return None

if __name__ == '__main__':
    if download_vgmstream():
        print("vgmstream ready!")
    else:
        print("Failed")
