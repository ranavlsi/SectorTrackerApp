#!/usr/bin/env python3
"""
Zero-Dependency Pure-Python PNG Chart Renderer for Premarket Brief
==================================================================
Renders crisp 1080x560 dark institutional PNG charts using only Python stdlib
(zlib, struct, math) so Telegram sendPhoto attachments work without matplotlib/PIL.
"""

import math
import os
import struct
import zlib
from typing import Dict, List, Optional, Tuple

# Compact crisp 5x7 uppercase bitmap font
_FONT_5X7: Dict[str, List[str]] = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "J": ["00111", "00010", "00010", "00010", "10010", "10010", "01100"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["01110", "10000", "11110", "10001", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00001", "01110"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    ",": ["00000", "00000", "00000", "00000", "00100", "00100", "01000"],
    ":": ["00000", "01100", "01100", "00000", "01100", "01100", "00000"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    "+": ["00000", "00100", "00100", "11111", "00100", "00100", "00000"],
    "/": ["00001", "00010", "00010", "00100", "01000", "01000", "10000"],
    "|": ["00100", "00100", "00100", "00100", "00100", "00100", "00100"],
    "%": ["11001", "11010", "00010", "00100", "01000", "01011", "10011"],
    "$": ["00100", "01111", "10100", "01110", "00101", "11110", "00100"],
    "(": ["00010", "00100", "01000", "01000", "01000", "00100", "00010"],
    ")": ["01000", "00100", "00010", "00010", "00010", "00100", "01000"],
    "±": ["00100", "00100", "11111", "00100", "00100", "00000", "11111"],
    "&": ["01100", "10010", "10100", "01000", "10101", "10010", "01101"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


class _Canvas:
    def __init__(self, width: int, height: int, bg: Tuple[int, int, int] = (7, 11, 22)):
        self.w = int(width)
        self.h = int(height)
        row = bytes(bg) * self.w
        self.buf = bytearray(row * self.h)

    def blend_px(self, x: int, y: int, rgb: Tuple[int, int, int], alpha: float = 1.0):
        if x < 0 or x >= self.w or y < 0 or y >= self.h or alpha <= 0.0:
            return
        idx = (y * self.w + x) * 3
        if alpha >= 0.999:
            self.buf[idx] = rgb[0]
            self.buf[idx + 1] = rgb[1]
            self.buf[idx + 2] = rgb[2]
        else:
            inv = 1.0 - alpha
            self.buf[idx] = int(self.buf[idx] * inv + rgb[0] * alpha)
            self.buf[idx + 1] = int(self.buf[idx + 1] * inv + rgb[1] * alpha)
            self.buf[idx + 2] = int(self.buf[idx + 2] * inv + rgb[2] * alpha)

    def fill_rect(self, x0: int, y0: int, x1: int, y1: int, rgb: Tuple[int, int, int], alpha: float = 1.0):
        ix0 = max(0, min(self.w, int(round(x0))))
        iy0 = max(0, min(self.h, int(round(y0))))
        ix1 = max(0, min(self.w, int(round(x1))))
        iy1 = max(0, min(self.h, int(round(y1))))
        if ix1 <= ix0 or iy1 <= iy0:
            return
        if alpha >= 0.999:
            span = bytes(rgb) * (ix1 - ix0)
            stride = self.w * 3
            for y in range(iy0, iy1):
                start = y * stride + ix0 * 3
                self.buf[start:start + len(span)] = span
        else:
            for y in range(iy0, iy1):
                for x in range(ix0, ix1):
                    self.blend_px(x, y, rgb, alpha)

    def stroke_rect(self, x0: int, y0: int, x1: int, y1: int, rgb: Tuple[int, int, int], alpha: float = 1.0):
        self.fill_rect(x0, y0, x1, y0 + 1, rgb, alpha)
        self.fill_rect(x0, y1 - 1, x1, y1, rgb, alpha)
        self.fill_rect(x0, y0, x0 + 1, y1, rgb, alpha)
        self.fill_rect(x1 - 1, y0, x1, y1, rgb, alpha)

    def draw_hline(self, x0: float, x1: float, y: float, rgb: Tuple[int, int, int], thick: int = 1, dash: int = 0, gap: int = 0, alpha: float = 1.0):
        iy = int(round(y))
        ix0 = max(0, min(self.w - 1, int(round(min(x0, x1)))))
        ix1 = max(0, min(self.w - 1, int(round(max(x0, x1)))))
        period = dash + gap if (dash > 0 and gap > 0) else 0
        for x in range(ix0, ix1 + 1):
            if period and ((x - ix0) % period) >= dash:
                continue
            for dy in range(thick):
                self.blend_px(x, iy + dy, rgb, alpha)

    def draw_line(self, x0: float, y0: float, x1: float, y1: float, rgb: Tuple[int, int, int], thick: float = 2.0, alpha: float = 1.0):
        dx = x1 - x0
        dy = y1 - y0
        steps = max(1, int(math.hypot(dx, dy) * 1.5))
        r = max(0.6, thick * 0.5)
        ri = int(math.ceil(r))
        for i in range(steps + 1):
            t = i / steps
            px = x0 + dx * t
            py = y0 + dy * t
            cx = int(round(px))
            cy = int(round(py))
            for oy in range(-ri, ri + 1):
                for ox in range(-ri, ri + 1):
                    d = math.hypot((cx + ox) - px, (cy + oy) - py)
                    if d <= r + 0.45:
                        cov = max(0.0, min(1.0, (r + 0.45 - d)))
                        self.blend_px(cx + ox, cy + oy, rgb, alpha * cov)

    def draw_circle(self, cx: float, cy: float, radius: float, rgb: Tuple[int, int, int], alpha: float = 1.0):
        ri = int(math.ceil(radius + 1))
        icx, icy = int(round(cx)), int(round(cy))
        for oy in range(-ri, ri + 1):
            for ox in range(-ri, ri + 1):
                d = math.hypot((icx + ox) - cx, (icy + oy) - cy)
                if d <= radius + 0.6:
                    cov = max(0.0, min(1.0, radius + 0.6 - d))
                    self.blend_px(icx + ox, icy + oy, rgb, alpha * cov)

    def text_width(self, text: str, scale: int = 1) -> int:
        if not text:
            return 0
        return len(text) * (6 * scale) - scale

    def draw_text(self, x: int, y: int, text: str, rgb: Tuple[int, int, int], scale: int = 1, align: str = "left", alpha: float = 1.0):
        s = str(text or "").upper()
        # Map unicode arrows/symbols safely
        s = s.replace("—", "-").replace("–", "-").replace("→", ">").replace("·", ".")
        tw = self.text_width(s, scale)
        if align == "right":
            x = int(x - tw)
        elif align == "center":
            x = int(x - tw / 2)
        cur_x = int(x)
        for ch in s:
            glyph = _FONT_5X7.get(ch) or _FONT_5X7.get(" ")
            for ry, row_bits in enumerate(glyph):
                for rx, bit in enumerate(row_bits):
                    if bit == "1":
                        self.fill_rect(
                            cur_x + rx * scale,
                            y + ry * scale,
                            cur_x + (rx + 1) * scale,
                            y + (ry + 1) * scale,
                            rgb,
                            alpha,
                        )
            cur_x += 6 * scale

    def save_png(self, out_path: str) -> str:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        stride = self.w * 3
        raw_rows = bytearray()
        for y in range(self.h):
            raw_rows.append(0)
            start = y * stride
            raw_rows.extend(self.buf[start:start + stride])
        comp = zlib.compress(bytes(raw_rows), level=6)

        def _chunk(ctype: bytes, data: bytes) -> bytes:
            return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)

        ihdr = struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0)
        png_bytes = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", comp) + _chunk(b"IEND", b"")
        tmp_path = out_path + ".tmp"
        with open(tmp_path, "wb") as f:
            f.write(png_bytes)
        os.replace(tmp_path, out_path)
        return out_path


def _pack_labels(raw: List[Tuple[float, str, Tuple[int, int, int]]], min_gap: int, top_b: int, bot_b: int):
    items = sorted([x for x in raw if top_b - 12 <= x[0] <= bot_b + 12], key=lambda t: t[0])
    out = [[max(top_b, min(bot_b, x[0])), x[1], x[2]] for x in items]
    for i in range(1, len(out)):
        if out[i][0] - out[i - 1][0] < min_gap:
            out[i][0] = out[i - 1][0] + min_gap
    if out and out[-1][0] > bot_b:
        out[-1][0] = bot_b
        for i in range(len(out) - 2, -1, -1):
            if out[i + 1][0] - out[i][0] < min_gap:
                out[i][0] = out[i + 1][0] - min_gap
    return out


def render_index_expected_moves_png(index_cards: dict, out_path: str, timestamp_et: str = "") -> str:
    """Render 1080x560 3-panel SPY / QQQ / SPX Expected Move & Dealer GEX Walls chart."""
    c = _Canvas(1080, 560, bg=(8, 12, 24))
    # Header bar
    c.fill_rect(0, 0, 1080, 62, (15, 23, 42))
    c.fill_rect(0, 61, 1080, 62, (56, 189, 248), alpha=0.55)
    c.draw_text(22, 14, "SECTORTRACKER PREMARKET BRIEF", (248, 250, 252), scale=2)
    c.draw_text(22, 39, "SPY / QQQ / SPX  -  1D EXPECTED MOVE CONES & DEALER GEX WALLS", (148, 163, 184), scale=1)
    if timestamp_et:
        c.draw_text(1058, 22, timestamp_et, (125, 211, 252), scale=1, align="right")

    syms = ["SPY", "QQQ", "SPX"]
    gap = 18
    panel_w = (1080 - 2 * 22 - 2 * gap) // 3
    top_y = 82
    panel_h = 446

    for idx, sym in enumerate(syms):
        px0 = 22 + idx * (panel_w + gap)
        px1 = px0 + panel_w
        py0 = top_y
        py1 = top_y + panel_h
        c.fill_rect(px0, py0, px1, py1, (11, 18, 34))
        c.stroke_rect(px0, py0, px1, py1, (51, 65, 85))

        card = index_cards.get(sym) or {}
        spot = float(card.get("spot") or 0.0)
        chg_pct = float(card.get("change_pct") or 0.0)
        em_1d = float(card.get("move_1d") or 0.0)
        em_pct = float(card.get("move_1d_pct") or 0.0)
        em_lo = float(card.get("em_low_1d") or (spot - em_1d))
        em_hi = float(card.get("em_high_1d") or (spot + em_1d))
        cw = float(card.get("call_wall") or 0.0)
        pw = float(card.get("put_wall") or 0.0)
        zg = float(card.get("zero_gamma") or 0.0)
        iv_pct = float(card.get("atm_iv_pct") or 0.0)
        net_gex = float(card.get("net_gex_m") or 0.0)
        hist = card.get("history") or []

        is_up = chg_pct >= 0
        chg_col = (52, 211, 153) if is_up else (251, 113, 133)

        # Panel Header
        c.fill_rect(px0 + 1, py0 + 1, px1 - 1, py0 + 56, (17, 26, 46))
        c.draw_text(px0 + 14, py0 + 12, sym, (248, 250, 252), scale=2)
        c.draw_text(px1 - 14, py0 + 12, f"{spot:.2f}", (248, 250, 252), scale=2, align="right")
        c.draw_text(px0 + 14, py0 + 36, f"EM +/-{em_1d:.2f} ({em_pct:.2f}%)", (125, 211, 252), scale=1)
        c.draw_text(px1 - 14, py0 + 36, f"{chg_pct:+.2f}%", chg_col, scale=1, align="right")

        # Plot area
        gx0 = px0 + 14
        gx1 = px1 - 78
        gy0 = py0 + 78
        gy1 = py1 - 74
        gh = gy1 - gy0
        gw = gx1 - gx0

        vals = [float(p.get("close", spot)) for p in hist if p.get("close")]
        if not vals:
            vals = [spot] * 10
        all_v = list(vals) + [em_lo, em_hi, spot]
        for lv in (cw, pw, zg):
            if lv > 0 and abs(lv - spot) / max(1.0, spot) <= 0.08:
                all_v.append(lv)
        v_min = min(all_v)
        v_max = max(all_v)
        v_rng = max(0.05, v_max - v_min)
        v_min -= v_rng * 0.12
        v_max += v_rng * 0.12
        v_rng = v_max - v_min

        def y_of(val: float) -> float:
            return gy1 - ((val - v_min) / v_rng) * gh

        # Gridlines
        for f in (0.0, 0.25, 0.5, 0.75, 1.0):
            yy = gy1 - f * gh
            c.draw_hline(gx0, gx1, yy, (51, 65, 85), dash=2, gap=4, alpha=0.55)

        # Shaded +-1 sigma EM channel on right projection area
        y_hi = max(gy0, min(gy1, y_of(em_hi)))
        y_lo = max(gy0, min(gy1, y_of(em_lo)))
        c.fill_rect(gx0, y_hi, gx1, y_lo, (56, 189, 248), alpha=0.10)
        c.draw_hline(gx0, gx1, y_hi, (56, 189, 248), thick=1, dash=4, gap=3, alpha=0.85)
        c.draw_hline(gx0, gx1, y_lo, (56, 189, 248), thick=1, dash=4, gap=3, alpha=0.85)

        label_items = [
            (y_hi, f"+1S {em_hi:.0f}", (125, 211, 252)),
            (y_lo, f"-1S {em_lo:.0f}", (125, 211, 252)),
            (y_of(spot), f"S {spot:.0f}", chg_col),
        ]

        if cw > 0 and v_min <= cw <= v_max:
            ycw = y_of(cw)
            c.draw_hline(gx0, gx1, ycw, (16, 185, 129), thick=1, dash=5, gap=3, alpha=0.9)
            label_items.append((ycw, f"CW {cw:.0f}", (52, 211, 153)))
        if pw > 0 and v_min <= pw <= v_max:
            ypw = y_of(pw)
            c.draw_hline(gx0, gx1, ypw, (244, 63, 94), thick=1, dash=5, gap=3, alpha=0.9)
            label_items.append((ypw, f"PW {pw:.0f}", (251, 113, 133)))
        if zg > 0 and v_min <= zg <= v_max:
            yzg = y_of(zg)
            c.draw_hline(gx0, gx1, yzg, (168, 85, 247), thick=1, dash=4, gap=3, alpha=0.9)
            label_items.append((yzg, f"ZG {zg:.0f}", (192, 132, 252)))

        # Trailing 20-bar price line
        n_v = len(vals)
        line_col = (52, 211, 153) if vals[-1] >= vals[0] else (251, 113, 133)
        for i in range(1, n_v):
            x0 = gx0 + ((i - 1) / max(1, n_v - 1)) * (gw * 0.88)
            x1 = gx0 + (i / max(1, n_v - 1)) * (gw * 0.88)
            c.draw_line(x0, y_of(vals[i - 1]), x1, y_of(vals[i]), line_col, thick=2.2)

        last_x = gx0 + gw * 0.88
        last_y = y_of(spot)
        c.draw_circle(last_x, last_y, 4.5, chg_col)
        c.draw_circle(last_x, last_y, 2.0, (255, 255, 255))

        # Packed right-side labels (zero overlap)
        packed = _pack_labels(label_items, min_gap=16, top_b=gy0 + 6, bot_b=gy1 - 6)
        for yy, txt, col in packed:
            c.fill_rect(gx1 + 4, int(yy - 6), px1 - 6, int(yy + 8), col, alpha=0.22)
            c.draw_text(gx1 + 7, int(yy - 3), txt, col, scale=1)

        # Bottom summary footer inside panel
        c.fill_rect(px0 + 1, py1 - 56, px1 - 1, py1 - 1, (15, 23, 42))
        c.draw_text(px0 + 12, py1 - 44, f"IV:{iv_pct:.1f}%  GEX:{net_gex:+.0f}M", (203, 213, 225), scale=1)
        c.draw_text(px0 + 12, py1 - 24, f"CW:{cw:.0f}  PW:{pw:.0f}  ZG:{zg:.0f}", (148, 163, 184), scale=1)

    c.draw_text(22, 540, "BLUE BAND: +/-1S 1D EXPECTED MOVE   GREEN: CALL WALL   RED: PUT WALL   PURPLE: ZERO GAMMA", (100, 116, 139), scale=1)
    return c.save_png(out_path)


def render_macro_vix_regime_png(regime: dict, vix_data: dict, cross_assets: list, sectors: list, out_path: str, timestamp_et: str = "") -> str:
    """Render 1080x560 VIX 20D regime chart + Cross-Asset & Sector horizontal diverged bars."""
    c = _Canvas(1080, 560, bg=(8, 12, 24))
    score = float(regime.get("risk_score") or 50.0)
    r_label = str(regime.get("regime_short") or "NEUTRAL").upper()
    r_col = (52, 211, 153) if score >= 60 else ((251, 113, 133) if score <= 40 else (251, 191, 36))

    # Header bar
    c.fill_rect(0, 0, 1080, 62, (15, 23, 42))
    c.fill_rect(0, 61, 1080, 62, r_col, alpha=0.6)
    c.draw_text(22, 14, f"RISK REGIME: {r_label}  ({score:.0f}/100)", r_col, scale=2)
    v_spot = float(vix_data.get("spot") or 0.0)
    v_ratio = float(vix_data.get("term_ratio") or 1.0)
    imp_spx = float(vix_data.get("implied_spx_1d_pct") or 0.0)
    c.draw_text(22, 39, f"VIX {v_spot:.2f}  |  VIX/VIX3M {v_ratio:.2f} ({vix_data.get('term_state', 'FLAT')})  |  IMPLIED SPX 1D +/-{imp_spx:.2f}%", (203, 213, 225), scale=1)
    if timestamp_et:
        c.draw_text(1058, 22, timestamp_et, (125, 211, 252), scale=1, align="right")

    # Top Panel: VIX 20D Trend + Volatility Bands
    vx0, vy0, vx1, vy1 = 22, 82, 1058, 286
    c.fill_rect(vx0, vy0, vx1, vy1, (11, 18, 34))
    c.stroke_rect(vx0, vy0, vx1, vy1, (51, 65, 85))
    c.draw_text(vx0 + 14, vy0 + 10, "VIX 20-DAY TREND & VOLATILITY REGIME ZONES", (226, 232, 240), scale=1)

    gx0, gy0, gx1, gy1 = vx0 + 54, vy0 + 30, vx1 - 80, vy1 - 22
    gh = gy1 - gy0
    gw = gx1 - gx0
    hist = vix_data.get("history_20d") or []
    v_vals = [float(p.get("close", v_spot)) for p in hist if p.get("close")]
    if not v_vals:
        v_vals = [v_spot or 16.0] * 10
    v3m = float(vix_data.get("vix3m") or 0.0)
    all_v = list(v_vals) + ([v3m] if v3m > 0 else []) + [12.0, 26.0]
    lo_v = max(8.0, min(all_v) - 1.5)
    hi_v = max(all_v) + 1.5
    rng_v = max(1.0, hi_v - lo_v)

    def y_v(val: float) -> float:
        return gy1 - ((max(lo_v, min(hi_v, val)) - lo_v) / rng_v) * gh

    # Regime bands
    bands = [
        (lo_v, 15.0, (16, 185, 129), 0.10),
        (15.0, 20.0, (56, 189, 248), 0.08),
        (20.0, 25.0, (245, 158, 11), 0.10),
        (25.0, hi_v, (244, 63, 94), 0.12),
    ]
    for b0, b1, bcol, balpha in bands:
        if b1 <= lo_v or b0 >= hi_v:
            continue
        c.fill_rect(gx0, y_v(b1), gx1, y_v(b0), bcol, alpha=balpha)

    for g_lvl in (12, 15, 20, 25, 30, 35):
        if lo_v <= g_lvl <= hi_v:
            yy = y_v(g_lvl)
            c.draw_hline(gx0, gx1, yy, (71, 85, 105), dash=2, gap=4, alpha=0.55)
            c.draw_text(gx0 - 8, int(yy - 3), str(g_lvl), (148, 163, 184), scale=1, align="right")

    if v3m > 0 and lo_v <= v3m <= hi_v:
        yv3 = y_v(v3m)
        c.draw_hline(gx0, gx1, yv3, (168, 85, 247), thick=1, dash=5, gap=3, alpha=0.9)
        c.draw_text(gx1 + 6, int(yv3 - 3), f"V3M {v3m:.1f}", (192, 132, 252), scale=1)

    for i in range(1, len(v_vals)):
        x0 = gx0 + ((i - 1) / max(1, len(v_vals) - 1)) * gw
        x1 = gx0 + (i / max(1, len(v_vals) - 1)) * gw
        c.draw_line(x0, y_v(v_vals[i - 1]), x1, y_v(v_vals[i]), (251, 191, 36), thick=2.4)
    c.draw_circle(gx1, y_v(v_vals[-1]), 4.2, (251, 191, 36))
    c.draw_text(gx1 + 6, int(y_v(v_vals[-1]) - 14), f"VIX {v_vals[-1]:.1f}", (253, 224, 71), scale=1)

    # Bottom Panel: Cross-Asset & Sector Performance Bars
    bx0, by0, bx1, by1 = 22, 304, 1058, 538
    c.fill_rect(bx0, by0, bx1, by1, (11, 18, 34))
    c.stroke_rect(bx0, by0, bx1, by1, (51, 65, 85))
    c.draw_text(bx0 + 14, by0 + 10, "CROSS-ASSET & SECTOR PERFORMANCE (% CHANGE)", (226, 232, 240), scale=1)

    combined = []
    for x in (cross_assets or [])[:6]:
        combined.append((str(x.get("label") or x.get("symbol") or ""), float(x.get("change_pct") or 0.0)))
    for s in (sectors or [])[:6]:
        combined.append((str(s.get("symbol") or ""), float(s.get("change_pct") or 0.0)))
    combined.sort(key=lambda t: t[1], reverse=True)

    mid_cols = 2
    per_col = max(1, (len(combined) + 1) // mid_cols)
    max_abs = max([1.0] + [abs(v) for _, v in combined])
    col_w = (bx1 - bx0 - 44) // 2

    for i, (lbl, pct) in enumerate(combined[:12]):
        col_i = i // per_col
        row_i = i % per_col
        rx0 = bx0 + 16 + col_i * (col_w + 12)
        ry = by0 + 36 + row_i * 31
        center_x = rx0 + 110 + (col_w - 170) // 2
        half_bar = max(40, (col_w - 180) // 2)
        bar_len = int((abs(pct) / max_abs) * half_bar)

        c.draw_text(rx0, ry + 4, lbl[:11], (203, 213, 225), scale=1)
        c.fill_rect(center_x, ry + 1, center_x + 1, ry + 17, (71, 85, 105))
        if pct >= 0:
            c.fill_rect(center_x + 1, ry + 2, center_x + 1 + bar_len, ry + 16, (16, 185, 129), alpha=0.85)
            c.draw_text(rx0 + col_w - 4, ry + 4, f"{pct:+.2f}%", (52, 211, 153), scale=1, align="right")
        else:
            c.fill_rect(center_x - bar_len, ry + 2, center_x, ry + 16, (244, 63, 94), alpha=0.85)
            c.draw_text(rx0 + col_w - 4, ry + 4, f"{pct:+.2f}%", (251, 113, 133), scale=1, align="right")

    return c.save_png(out_path)
