# RoadCraft vehicle 3D meshes (research notes)

This document records what was learned from static reverse engineering of Saber `.tpl_data` vehicle blobs and Ghidra analysis of `RoadCraft.exe`. **The Pak Editor does not include a 3D preview** — this is reference only for future work.

## Bundle layout (Ghidra: `FUN_7ff740fbc870`)

Each vehicle lives in a `.tpl.asset` bundle. Key fields deserialized from the manifest:

| Field | Role |
|-------|------|
| `tplData` | Raw byte blob — primary geometry container |
| `tplDataChunks` | Array of extra sub-blobs (0x20 bytes per entry, `memcpy` load) |
| `geomDbg` | Debug geometry metadata |
| `tplLodsBase` | LOD base paths |
| `linksPct` | Texture path links (manifest only — not UV coordinates) |
| `tplMarkup`, `linksTpl`, `linksTd`, … | Links and markup |

Mesh parts are resolved at runtime via **0x88-byte descriptors** (`FUN_7ff740fb02a0`, `FUN_7ff740fb74b0`):

- Index table at `+0x58` in the loaded resource
- Descriptor array at `+0xa8`
- Entry: low 16 bits = descriptor index, high 16 bits = count
- Offset into geometry pools computed from chunk pointers and ushort strides at descriptor `+2` / `+6`

The game does **not** only scan `tplData` linearly — it uses `tplDataChunks` + descriptors for many assets.

## Confirmed vertex layout (inline `tplData` meshes)

When geometry is stored inline in `tplData`:

```
[int16 x][int16 y][int16 z][int16 pad] × vert_capacity   (8 bytes, world = raw ÷ 512)
[u16 tri_count][u16 field2][u16×3 × tri_count]           (u16 indices, or u8 on small parts)
vert_offset = index_offset - vert_capacity × 8
```

**No UV coordinates** were found in this layout. Textured in-editor preview would require locating a separate UV channel (string `vertexStriding` exists in the binary but was not fully traced).

## `tplData` format families (static RE)

| Format | Detection | Notes |
|--------|-----------|-------|
| `compact_pool` | Magic `0xABC4192A` at offset 0 | e.g. some dump trucks |
| `palm_pool` | Bytes `\x8fLPAM` / LE `0x41504C8F` | e.g. `oshkosh_m1070` |
| `versioned_pool` | Magic `0x00010000` | Chunk-graph header, dense index markers |
| `indexed_pool` | 200+ `ff00000002020202` / `01010101` markers | e.g. `highway_semitruck` |
| `indexed_alt` | Small file + 16-byte index table | Shafts; **u8** indices, shared pool |
| `marker_pool` | 50+ markers, scattered index table | u16 scan, then u8 fallback |
| `mesh_pool` | No strong header | Heuristic u16 scan — most trucks |
| `wheel_chunk` | u16 tag `0xFD50` + float scale ~0.18 | One wheel family; shared vertex pool |
| `unknown` | Float-table headers, no markers | e.g. `menzi_a91`, many wheels |

## Coverage (last full scan, 273 vehicles)

- **~60%** produced decodable gray meshes from `tplData` alone
- **~40%** failed — mostly wheels, `menzi_a91`, large chunk-graph blobs, 54-byte wheel stubs
- Improving coverage requires parsing **`tplDataChunks`** and walking **0x88 descriptors**, not more `tplData` scanning

## What is realistic

| Goal | Status |
|------|--------|
| Gray mesh for most trucks (offline RE) | Achievable — majority decode from `tplData` |
| Gray mesh for every vehicle + wheel | Needs `tplDataChunks` + 0x88 descriptor implementation |
| Textured preview in editor | Not achieved — UV layout unknown |
| In-game accurate materials | Out of scope without full vertex stride RE |

## Pak paths

Many vehicles are in `default/default/default_tpl_0.pak` (triple `default/`), not only `default/default_tpl_1.pak`.

## Tools used

- Static blob analysis on extracted `.tpl_data` files
- Ghidra MCP on `RoadCraft.exe` (bundle deserializers, chunk loaders, 0x88 mesh lookup)
- No runtime debugger required for the above conclusions
