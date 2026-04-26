"""Recolor floor-map seat cells to a uniform blue while preserving text.

The Anaslo-style floor maps use several background colors for seat cells
(light blue, red, orange, yellow, etc.). For the app we want the map itself to
stay visually quiet, so this script converts only colored seat backgrounds to a
single blue and leaves dark text, white paper, and neutral floor lines intact.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from floor_labeling import ASSET_DIR, OUTPUT_DIR, STORE_IMAGES, read_png, write_png


UNIFORM_BLUE = (169, 213, 255)
OUTPUT_SUFFIX = "_uniform_blue"


def should_recolor(rgb: tuple[int, int, int]) -> bool:
    r, g, b = rgb
    high = max(rgb)
    low = min(rgb)
    spread = high - low

    # Keep paper, gray guide shapes, and dark/anti-aliased text untouched.
    if r >= 246 and g >= 246 and b >= 246:
        return False
    if high < 135:
        return False
    if spread <= 12:
        return False

    # Saturated or pastel colored pixels are seat backgrounds/legend chips.
    if high >= 165 and spread >= 18:
        return True

    # Some exported pale-blue cells have low saturation but a clear blue tint.
    if b >= 150 and g >= 145 and r <= 235 and b - r >= 10:
        return True

    return False


def recolor_pixels(pixels: list[tuple[int, int, int]]) -> tuple[list[tuple[int, int, int]], int]:
    changed = 0
    recolored: list[tuple[int, int, int]] = []
    for rgb in pixels:
        if should_recolor(rgb):
            recolored.append(UNIFORM_BLUE)
            changed += 1
        else:
            recolored.append(rgb)
    return recolored, changed


def recolor_map(source: Path, destination: Path) -> int:
    image = read_png(source)
    pixels, changed = recolor_pixels(image.pixels)
    write_png(destination, image.width, image.height, pixels)
    return changed


def asset_path(store_id: str) -> Path:
    return ASSET_DIR / f"{store_id}{OUTPUT_SUFFIX}.png"


def preview_path(store_id: str) -> Path:
    return OUTPUT_DIR / f"{store_id}{OUTPUT_SUFFIX}_preview.png"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--store-id",
        choices=sorted(STORE_IMAGES),
        help="Only recolor one store. By default all configured maps are processed.",
    )
    parser.add_argument(
        "--preview",
        action="store_true",
        help="Write to output/floor_labeling instead of app assets.",
    )
    args = parser.parse_args()

    store_ids = [args.store_id] if args.store_id else sorted(STORE_IMAGES)
    for store_id in store_ids:
        source = STORE_IMAGES[store_id]
        destination = preview_path(store_id) if args.preview else asset_path(store_id)
        changed = recolor_map(source, destination)
        print(f"{store_id}: wrote {destination} ({changed} pixels recolored)")


if __name__ == "__main__":
    main()
