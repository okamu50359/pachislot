"""Build human-labeling sheets for pachislot floor map seat coordinates.

The source images are small enough that OCR is unreliable. This script detects
seat-like rectangles, assigns stable IDs, and renders enlarged contact sheets so
we can label seat numbers collaboratively.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import struct
import unicodedata
import zlib
from collections import deque
from pathlib import Path
from typing import Iterable


ROOT = Path(__file__).resolve().parents[1]
ASSET_DIR = ROOT / "android_app" / "app" / "src" / "main" / "assets" / "floor_maps"
OUTPUT_DIR = ROOT / "output" / "floor_labeling"

STORE_IMAGES = {
    "island_akihabara": ASSET_DIR / "island_akihabara.png",
    "espace_akihabara": ASSET_DIR / "espace_akihabara.png",
    "espace_ueno_shinkan": ASSET_DIR / "espace_ueno_shinkan.png",
    "maruhan_toho_shinjuku": ASSET_DIR / "maruhan_toho_shinjuku.png",
    "big_apple_akihabara": ASSET_DIR / "big_apple_akihabara.png",
}

STORE_PREFIX = {
    "island_akihabara": "I",
    "espace_akihabara": "E",
    "espace_ueno_shinkan": "U",
    "maruhan_toho_shinjuku": "M",
    "big_apple_akihabara": "B",
}

BASE_CELL_SIZE = {
    "island_akihabara": (60, 60),
    "espace_akihabara": (60, 60),
    "espace_ueno_shinkan": (56, 72),
    "maruhan_toho_shinjuku": (41, 41),
    "big_apple_akihabara": (60, 60),
}

MASK_MODE = {
    "island_akihabara": "color",
    "espace_akihabara": "color",
    "espace_ueno_shinkan": "mono",
    "maruhan_toho_shinjuku": "color",
    "big_apple_akihabara": "color",
}


FONT_5X7 = {
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00010", "00100", "01000", "11111"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "10000", "11110", "00001", "00001", "11110"),
    "6": ("00110", "01000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00010", "11100"),
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "I": ("11111", "00100", "00100", "00100", "00100", "00100", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
}


class PngImage:
    def __init__(self, width: int, height: int, pixels: list[tuple[int, int, int]]):
        self.width = width
        self.height = height
        self.pixels = pixels

    def get(self, x: int, y: int) -> tuple[int, int, int]:
        return self.pixels[y * self.width + x]


def read_png(path: Path) -> PngImage:
    data = path.read_bytes()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError(f"Not a PNG: {path}")

    pos = 8
    width = height = color_type = bit_depth = None
    palette: list[tuple[int, int, int]] = []
    chunks: list[bytes] = []

    while pos < len(data):
        length = struct.unpack(">I", data[pos : pos + 4])[0]
        ctype = data[pos + 4 : pos + 8]
        payload = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            width, height, bit_depth, color_type, _, _, _ = struct.unpack(">IIBBBBB", payload)
        elif ctype == b"PLTE":
            palette = [
                (payload[i], payload[i + 1], payload[i + 2])
                for i in range(0, len(payload), 3)
            ]
        elif ctype == b"IDAT":
            chunks.append(payload)
        elif ctype == b"IEND":
            break

    if width is None or height is None or color_type is None or bit_depth != 8:
        raise ValueError(f"Unsupported PNG header: {path}")

    raw = zlib.decompress(b"".join(chunks))
    if color_type == 3:
        bpp = 1
        stride = width
    elif color_type == 2:
        bpp = 3
        stride = width * 3
    elif color_type == 6:
        bpp = 4
        stride = width * 4
    else:
        raise ValueError(f"Unsupported PNG color type {color_type}: {path}")

    rows: list[bytearray] = []
    i = 0
    prev = bytearray(stride)
    for _ in range(height):
        filter_type = raw[i]
        i += 1
        row = bytearray(raw[i : i + stride])
        i += stride
        recon = bytearray(stride)
        for x in range(stride):
            left = recon[x - bpp] if x >= bpp else 0
            up = prev[x]
            up_left = prev[x - bpp] if x >= bpp else 0
            value = row[x]
            if filter_type == 0:
                recon[x] = value
            elif filter_type == 1:
                recon[x] = (value + left) & 255
            elif filter_type == 2:
                recon[x] = (value + up) & 255
            elif filter_type == 3:
                recon[x] = (value + ((left + up) // 2)) & 255
            elif filter_type == 4:
                p = left + up - up_left
                pa = abs(p - left)
                pb = abs(p - up)
                pc = abs(p - up_left)
                pr = left if pa <= pb and pa <= pc else up if pb <= pc else up_left
                recon[x] = (value + pr) & 255
            else:
                raise ValueError(f"Unsupported PNG filter {filter_type}: {path}")
        rows.append(recon)
        prev = recon

    pixels: list[tuple[int, int, int]] = []
    for row in rows:
        if color_type == 3:
            if not palette:
                raise ValueError(f"Indexed PNG without palette: {path}")
            pixels.extend(palette[idx] for idx in row)
        elif color_type == 2:
            pixels.extend((row[j], row[j + 1], row[j + 2]) for j in range(0, len(row), 3))
        else:
            pixels.extend((row[j], row[j + 1], row[j + 2]) for j in range(0, len(row), 4))
    return PngImage(width, height, pixels)


def write_png(path: Path, width: int, height: int, pixels: list[tuple[int, int, int]]) -> None:
    def chunk(kind: bytes, payload: bytes) -> bytes:
        return (
            struct.pack(">I", len(payload))
            + kind
            + payload
            + struct.pack(">I", zlib.crc32(kind + payload) & 0xFFFFFFFF)
        )

    raw = bytearray()
    for y in range(height):
        raw.append(0)
        start = y * width
        for r, g, b in pixels[start : start + width]:
            raw.extend((r, g, b))

    path.parent.mkdir(parents=True, exist_ok=True)
    payload = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", payload)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )


def is_floor_cell_pixel(rgb: tuple[int, int, int], mode: str = "color") -> bool:
    r, g, b = rgb
    if r > 248 and g > 248 and b > 248:
        return False
    if mode == "mono":
        avg = (r + g + b) // 3
        # Ueno Shinkan's map is mostly white cells with black borders/text.
        # Treat dark grayscale strokes as the anchor for each seat rectangle.
        if avg < 205:
            return True
        if avg < 235 and max(rgb) - min(rgb) < 16:
            return True
        return False
    # Seat boxes are mostly pale blue/yellow/orange/red. Ignore dark text here;
    # the connected component is anchored by the colored cell background.
    if max(rgb) >= 135 and min(rgb) >= 80 and (max(rgb) - min(rgb)) >= 12:
        return True
    if r > 200 and g > 20 and b < 90:
        return True
    if r > 200 and g > 120 and b < 70:
        return True
    if r > 220 and g > 220 and b < 80:
        return True
    return False


def dark_pixel_count(img: PngImage, x: int, y: int, w: int, h: int) -> int:
    count = 0
    x2 = min(img.width, x + w)
    y2 = min(img.height, y + h)
    for yy in range(max(0, y), y2):
        for xx in range(max(0, x), x2):
            r, g, b = img.get(xx, yy)
            if r < 120 and g < 130 and b < 145:
                count += 1
    return count


def has_internal_blank_gap(img: PngImage, x: int, y: int, w: int, h: int) -> bool:
    """Return true when a candidate crop appears to contain multiple cells."""

    def has_gap(active: list[bool]) -> bool:
        if not any(active):
            return True
        first = next(index for index, value in enumerate(active) if value)
        last = len(active) - 1 - next(index for index, value in enumerate(reversed(active)) if value)
        gap = 0
        for value in active[first : last + 1]:
            if value:
                gap = 0
            else:
                gap += 1
                if gap >= 3:
                    return True
        return False

    row_active: list[bool] = []
    for yy in range(y, min(img.height, y + h)):
        colored = 0
        for xx in range(x, min(img.width, x + w)):
            if is_floor_cell_pixel(img.get(xx, yy)):
                colored += 1
        row_active.append(colored >= max(4, w * 0.30))

    col_active: list[bool] = []
    for xx in range(x, min(img.width, x + w)):
        colored = 0
        for yy in range(y, min(img.height, y + h)):
            if is_floor_cell_pixel(img.get(xx, yy)):
                colored += 1
        col_active.append(colored >= max(4, h * 0.30))

    return has_gap(row_active) or has_gap(col_active)


def detect_components(img: PngImage, mode: str = "color") -> list[tuple[int, int, int, int]]:
    width, height = img.width, img.height
    mask = bytearray(width * height)
    for idx, rgb in enumerate(img.pixels):
        if is_floor_cell_pixel(rgb, mode=mode):
            mask[idx] = 1

    seen = bytearray(width * height)
    boxes: list[tuple[int, int, int, int]] = []
    for idx, value in enumerate(mask):
        if not value or seen[idx]:
            continue
        x = idx % width
        y = idx // width
        queue: deque[tuple[int, int]] = deque([(x, y)])
        seen[idx] = 1
        min_x = max_x = x
        min_y = max_y = y
        area = 0
        while queue:
            cx, cy = queue.popleft()
            area += 1
            if cx < min_x:
                min_x = cx
            if cx > max_x:
                max_x = cx
            if cy < min_y:
                min_y = cy
            if cy > max_y:
                max_y = cy
            for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                if 0 <= nx < width and 0 <= ny < height:
                    nidx = ny * width + nx
                    if mask[nidx] and not seen[nidx]:
                        seen[nidx] = 1
                        queue.append((nx, ny))
        box_w = max_x - min_x + 1
        box_h = max_y - min_y + 1
        if area >= 40 and box_w >= 12 and box_h >= 12:
            boxes.append((min_x, min_y, box_w, box_h))
    return boxes


def split_to_cells(
    img: PngImage,
    boxes: Iterable[tuple[int, int, int, int]],
    base_w: int,
    base_h: int,
    mode: str = "color",
) -> list[dict[str, float | int | str | None]]:
    cells: list[tuple[int, int, int, int, int]] = []
    for x, y, w, h in boxes:
        if w > base_w * 1.65 or h > base_h * 1.65:
            cols = max(1, round(w / base_w))
            rows = max(1, round(h / base_h))
            cell_w = max(1, round(w / cols))
            cell_h = max(1, round(h / rows))
            for row in range(rows):
                for col in range(cols):
                    cx = x + col * cell_w
                    cy = y + row * cell_h
                    cw = cell_w if col < cols - 1 else x + w - cx
                    ch = cell_h if row < rows - 1 else y + h - cy
                    cells.append((cx, cy, cw, ch, dark_pixel_count(img, cx, cy, cw, ch)))
        else:
            cells.append((x, y, w, h, dark_pixel_count(img, x, y, w, h)))

    filtered: list[tuple[int, int, int, int, int]] = []
    for x, y, w, h, dark in cells:
        if w < base_w * 0.45 or h < base_h * 0.45:
            continue
        if w > base_w * 1.35 or h > base_h * 1.35:
            continue
        # A blank decorative rectangle may look like a seat background, but it
        # will not contain enough dark text strokes. A higher threshold keeps
        # the collaborative sheets focused on boxes that actually contain
        # machine/seat text.
        if dark < 80:
            continue
        if mode != "mono" and has_internal_blank_gap(img, x, y, w, h):
            continue
        filtered.append((x, y, w, h, dark))

    filtered.sort(key=lambda c: (c[1], c[0]))
    deduped: list[tuple[int, int, int, int, int]] = []
    for cell in filtered:
        x, y, w, h, dark = cell
        cx = x + w / 2
        cy = y + h / 2
        duplicate = False
        for ox, oy, ow, oh, _ in deduped:
            ocx = ox + ow / 2
            ocy = oy + oh / 2
            if abs(cx - ocx) <= max(4, base_w * 0.15) and abs(cy - ocy) <= max(4, base_h * 0.15):
                duplicate = True
                break
        if not duplicate:
            deduped.append(cell)

    result: list[dict[str, float | int | str | None]] = []
    for index, (x, y, w, h, dark) in enumerate(deduped, start=1):
        result.append(
            {
                "id_index": index,
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "dark": dark,
                "nx": x / img.width,
                "ny": y / img.height,
                "nw": w / img.width,
                "nh": h / img.height,
                "seat_no": None,
            }
        )
    return result


def ensure_cells(store_id: str, force: bool = False) -> tuple[PngImage, list[dict[str, float | int | str | None]]]:
    image_path = STORE_IMAGES[store_id]
    out_path = OUTPUT_DIR / f"{store_id}_cells.json"
    img = read_png(image_path)
    prefix = STORE_PREFIX[store_id]
    if out_path.exists() and not force:
        cells = json.loads(out_path.read_text(encoding="utf-8"))
        return img, cells

    boxes = detect_components(img, mode=MASK_MODE.get(store_id, "color"))
    base_w, base_h = BASE_CELL_SIZE[store_id]
    cells = split_to_cells(img, boxes, base_w, base_h, mode=MASK_MODE.get(store_id, "color"))
    for cell in cells:
        cell["id"] = f"{prefix}{cell['id_index']:03d}"
        cell["store_id"] = store_id

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(cells, ensure_ascii=False, indent=2), encoding="utf-8")
    return img, cells


def in_region(cell: dict[str, float | int | str | None], region: tuple[int, int, int, int] | None) -> bool:
    if region is None:
        return True
    x1, y1, x2, y2 = region
    cx = int(cell["x"]) + int(cell["w"]) / 2
    cy = int(cell["y"]) + int(cell["h"]) / 2
    return x1 <= cx <= x2 and y1 <= cy <= y2


def draw_rect(
    pixels: list[tuple[int, int, int]],
    width: int,
    height: int,
    x: int,
    y: int,
    w: int,
    h: int,
    color: tuple[int, int, int],
) -> None:
    for yy in range(max(0, y), min(height, y + h)):
        if 0 <= x < width:
            pixels[yy * width + x] = color
        if 0 <= x + w - 1 < width:
            pixels[yy * width + x + w - 1] = color
    for xx in range(max(0, x), min(width, x + w)):
        if 0 <= y < height:
            pixels[y * width + xx] = color
        if 0 <= y + h - 1 < height:
            pixels[(y + h - 1) * width + xx] = color


def draw_text(
    pixels: list[tuple[int, int, int]],
    width: int,
    height: int,
    text: str,
    x: int,
    y: int,
    scale: int = 3,
    color: tuple[int, int, int] = (20, 20, 20),
) -> None:
    cursor = x
    for char in text.upper():
        glyph = FONT_5X7.get(char)
        if glyph is None:
            cursor += 4 * scale
            continue
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit != "1":
                    continue
                for sy in range(scale):
                    for sx in range(scale):
                        px = cursor + gx * scale + sx
                        py = y + gy * scale + sy
                        if 0 <= px < width and 0 <= py < height:
                            pixels[py * width + px] = color
        cursor += 6 * scale


def paste_scaled_crop(
    src: PngImage,
    dst: list[tuple[int, int, int]],
    dst_w: int,
    dst_h: int,
    cell: dict[str, float | int | str | None],
    x0: int,
    y0: int,
    scale: int,
) -> None:
    sx = int(cell["x"])
    sy = int(cell["y"])
    sw = int(cell["w"])
    sh = int(cell["h"])
    for yy in range(sh):
        for xx in range(sw):
            rgb = src.get(min(src.width - 1, sx + xx), min(src.height - 1, sy + yy))
            for dy in range(scale):
                for dx in range(scale):
                    px = x0 + xx * scale + dx
                    py = y0 + yy * scale + dy
                    if 0 <= px < dst_w and 0 <= py < dst_h:
                        dst[py * dst_w + px] = rgb


def make_sheet(
    store_id: str,
    region: tuple[int, int, int, int] | None,
    offset: int,
    limit: int,
    cols: int,
    scale: int,
    force: bool,
    name: str,
) -> Path:
    img, cells = ensure_cells(store_id, force=force)
    selected = [cell for cell in cells if in_region(cell, region)]
    selected.sort(key=lambda c: (int(c["y"]), int(c["x"])))
    selected = selected[offset : offset + limit]
    if not selected:
        raise SystemExit("No cells selected. Try a wider region or smaller offset.")

    max_w = max(int(cell["w"]) for cell in selected)
    max_h = max(int(cell["h"]) for cell in selected)
    label_h = 34
    margin = 18
    gap = 18
    tile_w = max_w * scale + margin * 2
    tile_h = label_h + max_h * scale + margin * 2
    rows = math.ceil(len(selected) / cols)
    sheet_w = cols * tile_w + (cols + 1) * gap
    sheet_h = rows * tile_h + (rows + 1) * gap
    out = [(255, 255, 255)] * (sheet_w * sheet_h)

    for idx, cell in enumerate(selected):
        col = idx % cols
        row = idx // cols
        tx = gap + col * (tile_w + gap)
        ty = gap + row * (tile_h + gap)
        draw_rect(out, sheet_w, sheet_h, tx, ty, tile_w, tile_h, (180, 180, 180))
        draw_text(out, sheet_w, sheet_h, str(cell["id"]), tx + margin, ty + 8, scale=3)
        paste_scaled_crop(img, out, sheet_w, sheet_h, cell, tx + margin, ty + label_h + margin // 2, scale)

    suffix = name or (f"region_{offset + 1:03d}" if region else f"batch_{offset + 1:03d}")
    out_path = OUTPUT_DIR / f"{store_id}_{suffix}.png"
    write_png(out_path, sheet_w, sheet_h, out)
    return out_path


def apply_labels(store_id: str, labels_text: str) -> int:
    _, cells = ensure_cells(store_id, force=False)
    normalized = unicodedata.normalize("NFKC", labels_text).upper()
    pairs = re.findall(r"([A-Z]\d{3})\s*=\s*(\d+|\?)", normalized)
    if not pairs:
        raise SystemExit("No labels found. Use a format like I161=850,I162=851.")

    by_id = {str(cell["id"]).upper(): cell for cell in cells}
    applied = 0
    for cell_id, value in pairs:
        cell = by_id.get(cell_id)
        if cell is None:
            print(f"skip_unknown={cell_id}")
            continue
        cell["seat_no"] = None if value == "?" else int(value)
        applied += 1

    out_path = OUTPUT_DIR / f"{store_id}_cells.json"
    out_path.write_text(json.dumps(cells, ensure_ascii=False, indent=2), encoding="utf-8")
    return applied


def add_manual_cells(store_id: str, manual_text: str) -> int:
    _, cells = ensure_cells(store_id, force=False)
    normalized = unicodedata.normalize("NFKC", manual_text).upper()
    entries = re.findall(r"(\d+)\s*@\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", normalized)
    if not entries:
        raise SystemExit("No manual cells found. Use 731@340,1437,59,59.")

    image = read_png(STORE_IMAGES[store_id])
    by_seat = {int(cell["seat_no"]): cell for cell in cells if cell.get("seat_no") is not None}
    prefix = STORE_PREFIX[store_id]
    applied = 0
    for seat_text, x_text, y_text, w_text, h_text in entries:
        seat_no = int(seat_text)
        x = int(x_text)
        y = int(y_text)
        w = int(w_text)
        h = int(h_text)
        cell = by_seat.get(seat_no)
        if cell is None:
            cell = {
                "id_index": f"MANUAL_{seat_no}",
                "id": f"{prefix}M{seat_no}",
                "store_id": store_id,
            }
            cells.append(cell)
        cell.update(
            {
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "dark": dark_pixel_count(image, x, y, w, h),
                "nx": x / image.width,
                "ny": y / image.height,
                "nw": w / image.width,
                "nh": h / image.height,
                "seat_no": seat_no,
                "manual": True,
            }
        )
        by_seat[seat_no] = cell
        applied += 1

    cells.sort(key=lambda c: (int(c["y"]), int(c["x"]), str(c["id"])))
    out_path = OUTPUT_DIR / f"{store_id}_cells.json"
    out_path.write_text(json.dumps(cells, ensure_ascii=False, indent=2), encoding="utf-8")
    return applied


def export_coordinate_asset(store_id: str, output_path: Path | None = None) -> Path:
    image = read_png(STORE_IMAGES[store_id])
    _, cells = ensure_cells(store_id, force=False)
    seats = []
    for cell in sorted(
        (cell for cell in cells if cell.get("seat_no") is not None),
        key=lambda item: int(item["seat_no"]),
    ):
        seats.append(
            {
                "seat_no": str(cell["seat_no"]),
                "x": round(float(cell["x"]) / image.width, 8),
                "y": round(float(cell["y"]) / image.height, 8),
                "w": round(float(cell["w"]) / image.width, 8),
                "h": round(float(cell["h"]) / image.height, 8),
            }
        )

    path = output_path or ASSET_DIR / f"{store_id}_seats.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "store_id": store_id,
        "image_asset": f"floor_maps/{store_id}.png",
        "image_width": image.width,
        "image_height": image.height,
        "seat_count": len(seats),
        "seats": seats,
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def parse_region(value: str | None) -> tuple[int, int, int, int] | None:
    if not value:
        return None
    parts = [int(part.strip()) for part in value.split(",")]
    if len(parts) != 4:
        raise argparse.ArgumentTypeError("region must be x1,y1,x2,y2")
    x1, y1, x2, y2 = parts
    if x2 <= x1 or y2 <= y1:
        raise argparse.ArgumentTypeError("region must have x2>x1 and y2>y1")
    return x1, y1, x2, y2


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        nargs="?",
        choices=("make_sheet", "apply_labels", "add_manual", "export_asset"),
        default="make_sheet",
    )
    parser.add_argument("--store-id", required=True, choices=sorted(STORE_IMAGES))
    parser.add_argument("--region", type=parse_region)
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=48)
    parser.add_argument("--cols", type=int, default=4)
    parser.add_argument("--scale", type=int, default=5)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--name", default="")
    parser.add_argument("--labels", default="")
    parser.add_argument("--output", default="")
    args = parser.parse_args()

    if args.action == "apply_labels":
        applied = apply_labels(args.store_id, args.labels)
        print(f"applied={applied}")
        return
    if args.action == "add_manual":
        applied = add_manual_cells(args.store_id, args.labels)
        print(f"manual_applied={applied}")
        return
    if args.action == "export_asset":
        out_path = export_coordinate_asset(
            args.store_id,
            Path(args.output) if args.output else None,
        )
        print(out_path)
        return

    out_path = make_sheet(
        store_id=args.store_id,
        region=args.region,
        offset=args.offset,
        limit=args.limit,
        cols=args.cols,
        scale=args.scale,
        force=args.force,
        name=args.name,
    )
    _, cells = ensure_cells(args.store_id)
    print(f"cells={len(cells)}")
    print(out_path)


if __name__ == "__main__":
    main()
