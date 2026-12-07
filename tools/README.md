# tools/ — external binaries

This folder holds **executables and scripts**, not Python app code (that lives in `lib/`).

| File | Purpose |
|------|---------|
| `vgmstream-cli.exe` + DLLs | Auto-downloaded on first use (pinned r2117, SHA-256 checked) — decodes `.wem` / `.bnk` for preview |
| `zSound2wem.cmd` | Optional third-party Wwise helper ([sound2wem](https://github.com/EternalLeo/sound2wem)) for encoding audio to `.wem`. Self-update is turned off in this copy. |
| `ffmpeg.exe` | Optional — used by WEM conversion if present |

Binaries (`*.exe`, `*.dll`) are not committed to the repository (see `.gitignore`).

Python modules that use these binaries: `lib/vgmstream.py`, `lib/wem_convert.py`.
