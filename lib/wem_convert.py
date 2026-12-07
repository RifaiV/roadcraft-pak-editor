"""Convert any audio file to .wem format.

Needs WwiseConsole.exe (Audiokinetic Wwise, free) to produce a real Wwise Vorbis
WEM. There is no fallback: without Wwise, or when Wwise fails, conversion raises
WemConvertError with the tool output (a plain WAV renamed to .wem does not play
in-game). ffmpeg (tools/ffmpeg.exe or on PATH) is used to turn non-WAV input into
WAV first.
"""
import os, sys, struct, subprocess, tempfile, wave, shutil, glob
from pathlib import Path
from io import BytesIO

if getattr(sys, "frozen", False):
    TOOLS_BIN = Path(os.environ.get("APPDATA") or (Path.home() / "AppData" / "Roaming")) / "RoadCraftPakEditor" / "tools"
else:
    TOOLS_BIN = Path(__file__).resolve().parent.parent / "tools"


class WemConvertError(RuntimeError):
    """Conversion to .wem failed; the message includes the captured tool output."""


def _tail(raw, limit=800):
    """Last ``limit`` chars of captured subprocess output (bytes or str)."""
    if not raw:
        return ""
    text = raw.decode(errors="replace") if isinstance(raw, bytes) else str(raw)
    text = text.strip()
    return text[-limit:]


def _proc_output(r):
    parts = []
    err = _tail(r.stderr)
    out = _tail(r.stdout)
    if err:
        parts.append(f"stderr:\n{err}")
    if out:
        parts.append(f"stdout:\n{out}")
    return "\n".join(parts) or "(no output)"


_UNSET = object()
_wwise_cache = _UNSET  # Path, None (not found) or _UNSET (not searched yet)


def _wwise_search_roots():
    """Folders searched for WwiseConsole.exe, most specific first.

    Only %WWISEROOT% and the standard Program Files folders: scanning other
    (user-writable) drives could pick up a planted WwiseConsole.exe.
    """
    roots = []
    wwise_root = os.environ.get('WWISEROOT')
    if wwise_root:
        roots.append(Path(wwise_root))
    for var in ('ProgramFiles(x86)', 'ProgramFiles', 'ProgramW6432'):
        base = os.environ.get(var)
        if base:
            roots.append(Path(base) / 'Audiokinetic')
    unique = []
    for r in roots:
        if r not in unique:
            unique.append(r)
    return unique


def _scan_wwise():
    for root in _wwise_search_roots():
        try:
            if not root.is_dir():
                continue
            for f in root.rglob('WwiseConsole.exe'):
                if f.is_file():
                    return f
        except OSError:
            continue
    return None


def find_wwise(refresh=False):
    """Path to WwiseConsole.exe, or None. The result is cached; ``refresh=True`` rescans."""
    global _wwise_cache
    cached = _wwise_cache
    if refresh or cached is _UNSET or (cached is not None and not cached.is_file()):
        cached = _wwise_cache = _scan_wwise()
    return cached

def find_ffmpeg():
    """ffmpeg from the app's tools/ folder, else from PATH. None if not found."""
    for p in (TOOLS_BIN / 'ffmpeg.exe', TOOLS_BIN / 'ffmpeg'):
        if p.is_file():
            return p
    found = shutil.which('ffmpeg')
    return Path(found) if found else None

def to_wav(input_path, sample_rate=48000, channels=2, errors=None):
    """Convert any audio to PCM WAV. Returns (wav_path, ch, sr) or None.

    When ``errors`` is a list, a description of each failed attempt is appended.
    """
    fd, tmp_name = tempfile.mkstemp(prefix=f'wem_wav_{Path(input_path).stem}_', suffix='.wav')
    os.close(fd)
    tmp = Path(tmp_name)
    ff = find_ffmpeg()
    if ff:
        try:
            r = subprocess.run(
                [str(ff), '-y', '-i', str(input_path),
                 '-acodec', 'pcm_s16le', '-ar', str(sample_rate), '-ac', str(channels),
                 str(tmp)], capture_output=True, timeout=120)
            if r.returncode == 0 and tmp.exists():
                with wave.open(str(tmp), 'rb') as w:
                    return str(tmp), w.getnchannels(), w.getframerate()
            if errors is not None:
                errors.append(f"ffmpeg failed (exit {r.returncode}):\n{_proc_output(r)}")
        except Exception as e:
            if errors is not None:
                errors.append(f"ffmpeg failed: {e}")
    elif errors is not None:
        errors.append("ffmpeg not found (put ffmpeg.exe in tools/ or on PATH) — only WAV input works.")
    # Direct wave read (WAV only)
    try:
        with wave.open(str(input_path), 'rb') as w:
            shutil.copy2(input_path, tmp)
            return str(tmp), w.getnchannels(), w.getframerate()
    except Exception as e:
        if errors is not None:
            errors.append(f"Not a readable PCM WAV: {e}")
    tmp.unlink(missing_ok=True)
    return None

def convert_with_wwise(wav_path, output_path, quality='Vorbis Quality High', errors=None):
    """Use WwiseConsole to encode proper WEM. Returns True on success.

    When ``errors`` is a list, the failure reason (with Wwise output) is appended.
    """
    ww = find_wwise()
    if not ww:
        if errors is not None:
            errors.append("WwiseConsole.exe not found (install Wwise from audiokinetic.com).")
        return False
    tmp_proj = Path(tempfile.mkdtemp()) / 'wem_project'
    try:
        (tmp_proj / 'GeneratedSoundBanks').mkdir(parents=True)
        (tmp_proj / 'Originals' / 'SFX').mkdir(parents=True)
        src = tmp_proj / 'Originals' / 'SFX' / 'input.wav'
        shutil.copy2(wav_path, src)
        r = subprocess.run([
            str(ww), 'ConvertExternalSource',
            '-ExternalSource', str(src),
            '-OutputBankPath', str(tmp_proj / 'GeneratedSoundBanks'),
            '-Platform', 'Windows',
            '-Conversion', quality,
        ], capture_output=True, timeout=600)
        if r.returncode == 0:
            for wem in (tmp_proj / 'GeneratedSoundBanks').rglob('*.wem'):
                shutil.copy2(wem, output_path)
                return True
            if errors is not None:
                errors.append(f"Wwise produced no .wem file.\n{_proc_output(r)}")
            return False
        if errors is not None:
            errors.append(f"WwiseConsole failed (exit {r.returncode}):\n{_proc_output(r)}")
        return False
    except Exception as e:
        if errors is not None:
            errors.append(f"WwiseConsole failed: {e}")
        return False
    finally:
        shutil.rmtree(tmp_proj.parent, ignore_errors=True)

def convert_to_wem(input_path, output_path=None, sample_rate=48000, channels=2):
    """Convert any audio → .wem. Returns the output path.

    Raises WemConvertError (message includes the captured tool output) on failure.
    """
    inp = Path(input_path)
    out = Path(output_path) if output_path else inp.with_suffix('.wem')
    errors = []

    # Step 1: Convert to WAV
    wav_info = to_wav(inp, sample_rate, channels, errors=errors)
    if not wav_info:
        raise WemConvertError(
            f"Cannot read {inp.name} as audio.\n\n" + "\n\n".join(errors)
        )
    wav_path, ch, sr = wav_info
    errors.clear()  # earlier attempts (e.g. ffmpeg on a plain WAV) are irrelevant now

    # Step 2: Wwise
    try:
        if convert_with_wwise(wav_path, out, errors=errors):
            sz = out.stat().st_size
            print(f"WEM created via Wwise: {out.name} ({sz//1024} KB)")
            return str(out)
    finally:
        Path(wav_path).unlink(missing_ok=True)

    raise WemConvertError(
        f"Cannot convert {inp.name} to .wem.\n\n" + "\n\n".join(errors)
    )

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(f"Usage: python {Path(__file__).name} input.mp3 [output.wem]")
        sys.exit(1)
    try:
        convert_to_wem(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
    except WemConvertError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)
