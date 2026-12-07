# RoadCraft Pak Editor

All-in-one desktop modding suite for **RoadCraft** (Windows / PyQt6). Browse, preview, export, and safely patch game `.pak` archives — including **Images & Textures** (BC1/BC3/BC7/BSVG), **PAK Files**, **Audio Studio** (WEM/BNK), and **Paint & Livery Studio** (solid truck paints, 3-layer liveries, per-truck UV kits, and company logos).

> Looking to edit career saves, money, XP, trucks, or map objectives? Check out the companion tool: [RoadCraft Save Editor](https://github.com/RifaiV/roadcraft-save-editor).

---

## Screenshots

| Paint & Livery Studio | Images & Textures |
|---|---|
| ![Paint Studio](screenshot/PaintStudio.png) | ![Images](screenshot/Images.png) |

| PAK Files | Audio Studio |
|---|---|
| ![PAK Files](screenshot/PakFiles.png) | ![Audio Studio](screenshot/AudioStudio.png) |

---

## Download (Windows)

Download the latest standalone `RoadCraft PakEditor.exe` from the [Latest Release](https://github.com/RifaiV/roadcraft-pak-editor/releases/latest) page — no Python installation required.

On first launch, point the editor to your RoadCraft `root` folder (the folder containing `paks/client/`). Settings, backups, and downloaded audio decoders are stored in `%APPDATA%\RoadCraftPakEditor`.

---

## Features

### Images & Textures
- Browse and search game textures by category with background thumbnail decoding and fullscreen preview (`F11`).
- Decodes **BC1, BC3, BC4, BC5, BC7, RGBA8, R8, RG8**, and **BSVG** vector icons; export single textures, categories, or full batches to PNG.
- **In-game safe texture replacement**: Re-encodes your PNG/JPG/TGA/WebP to the original BC format (`ispc-texcomp`), patches every mip level in `default_pct_*.pak`, verifies exact byte sizes, and clears `*.pak.cache` sidecars automatically.

### PAK Files Browser & Patcher
- Inspect every `.pak` archive in a searchable, filterable tree (textures, text/configs, BSVG, fonts, audio, binary).
- Edit text/config assets in-place with encoding preservation, replace files safely, and restore from timestamped backups via **Backups**.
- Surgical **ZIP64** archive patching (`rebuild_pak`) preserves untouched entries byte-for-byte, preserves per-entry compression methods, and enforces strict size checks to prevent game crashes.

### Audio Studio (WEM / BNK)
- Browse `.bnk` engine banks and streamed `.zip` `.wem` packages with live search, header **Play / Export / Replace Audio** actions, and an always-visible bottom media player bar.
- Built-in playback decodes Wwise `.wem` / `.bnk` audio via `vgmstream-cli`.
- Replace `.wem` tracks inside streamed sound archives or swap `.bnk` engine banks directly inside game PAKs.

### Paint & Livery Studio
- Responsive full-width card studio with instant section filter pills (**All · Solid Paint · Liveries · Logo Tints · Logo Icons · Backgrounds**) and live card search.
- Edit, add (`+ Add paint` / `+ Add tint`), and customize solid truck paints (RGB + hex + finish shader), 3-layer livery tints, and company logo tints in `auto_materials_library.sso`.
- Replace company logo icons and background frames (`pct/ui_logos_*.pct`).
- Export and re-import full per-truck **Livery UV Kits** (2048×2048 UV sheets + `UV_OVERVIEW.png` + `manifest.json`).

### Safety, Backups & Preferences
- Blocks PAK writes while RoadCraft is running so locked archives are never corrupted.
- Automatic timestamped `.bak` backups before every PAK modification, with one-click **Restore Backup** and rollback on write failure.
- Configurable backup folder, disk usage summary, and thumbnail refresh in **Prefs**.

---

## Optional External Tools (Audio Only)

All texture, PAK, and Paint & Livery Studio features work **100% offline** with no extra downloads. Only Audio features use optional external tools:

| Tool | When Needed | How It's Obtained |
| :--- | :--- | :--- |
| **`vgmstream-cli`** (~4.3 MB) | Listening to `.wem` / `.bnk` audio in Audio Studio | Auto-downloaded on first Play (with prompt) from official GitHub (`vgmstream/vgmstream`), verified with a hardcoded SHA-256 checksum. |
| **Audiokinetic Wwise** (free) | Converting `.wav` / `.mp3` → `.wem` when replacing tracks *(not needed if replacing with `.wem` or `.bnk`)* | Free download from [audiokinetic.com](https://www.audiokinetic.com/en/download/); auto-detected once installed. |
| **`ffmpeg`** | Converting `.mp3` / `.ogg` / `.flac` / `.m4a` to `.wav` before Wwise *(not needed for `.wav` or `.wem`)* | Auto-detected from `PATH` or `%APPDATA%\RoadCraftPakEditor\tools\ffmpeg.exe`. |

---

## Run from Source & Build

Requires **Python 3.10+** (tested on Python 3.12):

```powershell
pip install -r requirements.txt
python main.py
```

To build the standalone Windows executable:

```powershell
pip install -r requirements.txt
python scripts\build_exe.py
```

Outputs `dist\RoadCraft PakEditor.exe` with its SHA-256 checksum.

---

## Usage Notes

- Close RoadCraft before replacing textures, audio, or paint/livery files.
- Always replace textures via **Replace Texture…** on `.texture.asset` entries — never replace raw `.pct_mip` or `.pct.resource` files with a PNG.
- 3D vehicle mesh format notes (research reference) are documented in [docs/3D_VEHICLE_MESHES.md](docs/3D_VEHICLE_MESHES.md).

---

## License & Disclaimer

Licensed under the [MIT License](LICENSE). Independent open-source community tool — not affiliated with RoadCraft, Saber Interactive, or Focus Entertainment.
