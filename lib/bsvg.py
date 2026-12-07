"""Convert SVG to BSVG using proper SVG path parsing + raster fallback."""
import os, sys, struct, re
from pathlib import Path
from io import BytesIO
from svg.path import parse_path
from svg.path.path import Line, CubicBezier, Move, Close, QuadraticBezier, Arc

def _path_to_cmds(path_str):
    """Parse SVG path string → list of (cmd, [x,y,...]) tuples using svg.path."""
    try:
        path = parse_path(path_str)
    except Exception:
        return None
    cmds = []
    for segment in path:
        if isinstance(segment, Move):
            cmds.append(('M', [segment.start.real, segment.start.imag]))
            if segment.start != segment.end:
                cmds.append(('L', [segment.end.real, segment.end.imag]))
        elif isinstance(segment, Line):
            cmds.append(('L', [segment.end.real, segment.end.imag]))
        elif isinstance(segment, CubicBezier):
            c1 = segment.control1
            c2 = segment.control2
            e = segment.end
            cmds.append(('C', [c1.real, c1.imag, c2.real, c2.imag, e.real, e.imag]))
        elif isinstance(segment, QuadraticBezier):
            c = segment.control
            e = segment.end
            s = segment.start
            # Q → C conversion
            cmds.append(('C', [
                s.real + 2/3*(c.real - s.real), s.imag + 2/3*(c.imag - s.imag),
                e.real + 2/3*(c.real - e.real), e.imag + 2/3*(c.imag - e.imag),
                e.real, e.imag
            ]))
        elif isinstance(segment, Arc):
            # Arc → approximate with line
            steps = 16
            for i in range(1, steps + 1):
                t = i / steps
                pt = segment.point(t)
                cmds.append(('L', [pt.real, pt.imag]))
        elif isinstance(segment, Close):
            cmds.append(('Z', []))
    return cmds

def _svg_color_to_bgra(fill):
    fill = (fill or "").strip()
    r, g, b, a = 240, 184, 0, 255
    if fill.startswith('#'):
        h = fill[1:]
        if len(h) == 3:
            h = ''.join(c * 2 for c in h)
        if len(h) == 6:
            h += 'FF'
        if len(h) == 8:
            try:
                r, g, b, a = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), int(h[6:8], 16)
            except ValueError:
                pass
    elif fill.startswith('rgb'):
        m = re.match(r'rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,\s*([\d.]+))?\s*\)', fill)
        if m:
            r, g, b = min(255, int(m[1])), min(255, int(m[2])), min(255, int(m[3]))
            a = max(0, min(255, int(float(m[4]) * 255))) if m[4] else 255
    return (b << 0) | (g << 8) | (r << 16) | (a << 24)

def svg_to_bsvg(svg_path, output_path=None, target_size=None):
    """Convert an SVG file to the game's BSVG binary format.

    Parameters
    ----------
    svg_path    : path to the source .svg file
    output_path : destination .bsvg path (default: same name, .bsvg extension)
    target_size : optional (w, h) floats.  When provided every path coordinate is
                  scaled from the SVG's natural coordinate space into this target
                  space, and the BSVG header also reports these dimensions.  Pass
                  the original BSVG's (w, h) here so the replacement icon renders
                  at the exact same size as the one it replaces.
    """
    svg_path = Path(svg_path)
    output_path = Path(output_path) if output_path else svg_path.with_suffix('.bsvg')
    text = svg_path.read_text(encoding='utf-8')

    # ── SVG natural coordinate space ─────────────────────────────────────────
    # viewBox may be space- and/or comma-separated; ignore it (and width/height)
    # when malformed or zero-sized so the scale factors below never divide by 0.
    import math

    def _positive(*vals):
        return all(math.isfinite(v) and v > 0 for v in vals)

    svg_w = svg_h = None
    vb = re.search(r'viewBox=["\']([^"\']*)["\']', text)
    if vb:
        try:
            parts = [float(p) for p in re.split(r'[\s,]+', vb.group(1).strip()) if p]
        except ValueError:
            parts = []
        if len(parts) == 4 and _positive(parts[2], parts[3]):
            svg_w, svg_h = parts[2], parts[3]
    if svg_w is None:
        wm = re.search(r'(?<![\w-])width=["\']([\d.]+)', text)
        hm = re.search(r'(?<![\w-])height=["\']([\d.]+)', text)
        try:
            w_val, h_val = float(wm.group(1)), float(hm.group(1))
        except (AttributeError, ValueError):
            w_val = h_val = 0.0
        svg_w, svg_h = (w_val, h_val) if _positive(w_val, h_val) else (64.0, 64.0)

    # ── Output coordinate space ───────────────────────────────────────────────
    # Use target_size when replacing an existing BSVG so the icon renders at
    # exactly the same size in-game.  Use scale_x / scale_y (not sx/sy — those
    # names are reused as loop variables in the raster fallback below).
    if target_size and target_size[0] > 0 and target_size[1] > 0:
        out_w, out_h = float(target_size[0]), float(target_size[1])
        scale_x = out_w / svg_w
        scale_y = out_h / svg_h
        print(f"  Auto-resize: {svg_w:.1f}x{svg_h:.1f} -> {out_w:.1f}x{out_h:.1f} "
              f"(scale {scale_x:.4f}x, {scale_y:.4f}y)")
    else:
        out_w, out_h = svg_w, svg_h
        scale_x = scale_y = 1.0

    # ── Colour ────────────────────────────────────────────────────────────────
    # Bytes 12-15 of the BSVG header are NOT the fill color — byte 12 is a
    # format-type code (0x03 = single-shape) and bytes 13-15 are always 0xFF.
    # Writing an arbitrary colour there breaks the game parser.
    # The actual fill colour must be conveyed via cmd3 inside the stream.
    fm = re.search(r'fill=["\']([^"\']+)["\']', text)
    color_bgra = _svg_color_to_bgra(fm.group(1)) if fm else 0xFFF0B800  # gold fallback
    b_ch = (color_bgra >> 0) & 0xFF
    g_ch = (color_bgra >> 8) & 0xFF
    r_ch = (color_bgra >> 16) & 0xFF
    a_ch = (color_bgra >> 24) & 0xFF

    # ── Path extraction (svg.path library) ───────────────────────────────────
    all_cmds = []
    for dm in re.finditer(r'd=["\']([^"\']+)["\']', text):
        cmds = _path_to_cmds(dm.group(1))
        if cmds:
            all_cmds.extend(cmds)

    # ── Raster fallback ───────────────────────────────────────────────────────
    if not all_cmds:
        print("No paths found — raster tracing SVG...")
        from PyQt6.QtSvg import QSvgRenderer
        from PyQt6.QtGui import QImage, QPainter, QColor
        from PyQt6.QtCore import QByteArray, QRectF
        max_raster = 2048
        oversample = min(16.0, max_raster / max(svg_w, svg_h, 1.0))
        oversample = max(oversample, 0.25)
        # Render at SVG natural size so that dividing by oversample gives coords
        # in [0..svg_w] × [0..svg_h] SVG space; scale_x/y will map to out_w/h.
        rw = max(2, min(max_raster, int(round(svg_w * oversample))))
        rh = max(2, min(max_raster, int(round(svg_h * oversample))))
        img = QImage(rw, rh, QImage.Format.Format_ARGB32)
        img.fill(QColor(0, 0, 0, 0))
        painter = QPainter(img)
        QSvgRenderer(QByteArray(text.encode('utf-8'))).render(painter, QRectF(0, 0, rw, rh))
        painter.end()
        raw_buf = img.constBits()
        raw_buf.setsize(rw * rh * 4)
        raw = bytes(raw_buf)

        def alpha(px, py):
            if px < 0 or py < 0 or px >= rw or py >= rh: return 0
            return raw[(py * rw + px) * 4 + 3]

        visited = set()
        for ry in range(1, rh - 1):
            for rx in range(1, rw - 1):
                if (rx, ry) in visited or alpha(rx, ry) < 128: continue
                pts = []
                cx, cy = rx, ry
                for _ in range(100000):
                    pts.append((cx, cy))
                    visited.add((cx, cy))
                    found = False
                    for ddx, ddy in [(1,0),(0,1),(-1,0),(0,-1),(1,1),(-1,1),(1,-1),(-1,-1)]:
                        nx, ny = cx + ddx, cy + ddy
                        if (nx, ny) not in visited and alpha(nx, ny) >= 128:
                            cx, cy = nx, ny
                            found = True
                            break
                    if not found or (cx == rx and cy == ry): break
                if len(pts) > 20:
                    def rdp(plist, eps=2.0):
                        if len(plist) <= 2: return plist
                        x1, y1 = plist[0]; x2, y2 = plist[-1]
                        ddx, ddy = x2 - x1, y2 - y1
                        best_d, best_i = -1, -1
                        for idx in range(1, len(plist) - 1):
                            px2, py2 = plist[idx]
                            d = abs(ddy*px2 - ddx*py2 + x2*y1 - y2*x1) / ((ddx*ddx + ddy*ddy)**0.5 + 0.001)
                            if d > best_d: best_d, best_i = d, idx
                        if best_d > eps:
                            return rdp(plist[:best_i+1], eps)[:-1] + rdp(plist[best_i:], eps)
                        return [plist[0], plist[-1]]
                    simp = rdp(pts, 1.5)
                    if len(simp) >= 3:
                        seg = []
                        for idx, (rpx, rpy) in enumerate(simp):
                            seg.append(('M' if idx == 0 else 'L',
                                        [rpx / oversample, rpy / oversample]))
                        all_cmds.extend(seg)
                if len(all_cmds) > 2000: break
            if len(all_cmds) > 2000: break

        if not all_cmds:
            print("ERROR: Cannot trace SVG.")
            return None
        print(f"Raster traced {len(all_cmds)} commands")

    # ── Build BSVG ────────────────────────────────────────────────────────────
    # All coordinates from all_cmds are in SVG space [0..svg_w] × [0..svg_h].
    # Apply scale_x / scale_y to map them into the output space [0..out_w] × [0..out_h].
    def sc_x(v): return v * scale_x
    def sc_y(v): return v * scale_y

    buf = BytesIO()
    buf.write(b'BSVG')
    buf.write(struct.pack('<f', out_w))
    buf.write(struct.pack('<f', out_h))
    buf.write(bytes([0x03, 0xFF, 0xFF, 0xFF]))  # byte12=format-type, 13-15=0xFF
    buf.write(bytes([0xFF]))                    # byte 16 = fill_type (filled)

    buf.write(bytes([3]))                            # cmd3 = ColorSet
    buf.write(bytes([b_ch, g_ch, r_ch, a_ch]))       # BGRA fill colour

    buf.write(bytes([8]))  # cmd8 = StartShape
    for c, args in all_cmds:
        if c == 'M' and len(args) >= 2:
            buf.write(bytes([0]))
            buf.write(struct.pack('<f', sc_x(args[0])))
            buf.write(struct.pack('<f', sc_y(args[1])))
        elif c == 'L' and len(args) >= 2:
            buf.write(bytes([1]))
            buf.write(struct.pack('<f', sc_x(args[0])))
            buf.write(struct.pack('<f', sc_y(args[1])))
        elif c == 'C' and len(args) >= 6:
            # BSVG stores cubic bezier as (end_x, end_y, c1x, c1y, c2x, c2y)
            # args from svg.path: [c1x, c1y, c2x, c2y, end_x, end_y]
            buf.write(bytes([2]))
            for v in [sc_x(args[4]), sc_y(args[5]),  # end
                      sc_x(args[0]), sc_y(args[1]),  # c1
                      sc_x(args[2]), sc_y(args[3])]: # c2
                buf.write(struct.pack('<f', v))
        elif c == 'Z':
            buf.write(bytes([4]))  # cmd4 = ClosePath
    buf.write(bytes([7]))  # cmd7 = EndShape

    output_path.write_bytes(buf.getvalue())
    sz = output_path.stat().st_size
    print(f"Created {output_path.name} ({sz}B, {out_w:.0f}x{out_h:.0f})")
    return str(output_path)

def convert_to_bsvg(input_path, output_path=None, target_size=None):
    ext = Path(input_path).suffix.lower()
    if ext == '.svg':
        return svg_to_bsvg(input_path, output_path, target_size=target_size)
    print("ERROR: Only SVG supported.")
    return None

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(f"Usage: python {Path(__file__).name} input.svg [output.bsvg]")
        sys.exit(1)
    convert_to_bsvg(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
