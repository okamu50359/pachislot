from __future__ import annotations

import argparse
import re
from pathlib import Path
from urllib.parse import urljoin
from urllib.request import Request, urlopen


STORE_LIST_PAGES = {
    "island_akihabara": "https://ana-slo.com/%e3%83%9b%e3%83%bc%e3%83%ab%e3%83%87%e3%83%bc%e3%82%bf/%e6%9d%b1%e4%ba%ac%e9%83%bd/%e3%82%a2%e3%82%a4%e3%83%a9%e3%83%b3%e3%83%89%e7%a7%8b%e8%91%89%e5%8e%9f%e5%ba%97-%e3%83%87%e3%83%bc%e3%82%bf%e4%b8%80%e8%a6%a7/",
    "espace_akihabara": "https://ana-slo.com/%e3%83%9b%e3%83%bc%e3%83%ab%e3%83%87%e3%83%bc%e3%82%bf/%e6%9d%b1%e4%ba%ac%e9%83%bd/%e3%82%a8%e3%82%b9%e3%83%91%e3%82%b9%e6%97%a5%e6%8b%93%e7%a7%8b%e8%91%89%e5%8e%9f%e9%a7%85%e5%89%8d%e5%ba%97-%e3%83%87%e3%83%bc%e3%82%bf%e4%b8%80%e8%a6%a7/",
    "big_apple_akihabara": "https://ana-slo.com/%e3%83%9b%e3%83%bc%e3%83%ab%e3%83%87%e3%83%bc%e3%82%bf/%e6%9d%b1%e4%ba%ac%e9%83%bd/%e3%83%93%e3%83%83%e3%82%b0%e3%82%a2%e3%83%83%e3%83%97%e3%83%ab%ef%bc%8e%e7%a7%8b%e8%91%89%e5%8e%9f%e5%ba%97-%e3%83%87%e3%83%bc%e3%82%bf%e4%b8%80%e8%a6%a7/",
    "maruhan_toho_shinjuku": "https://ana-slo.com/%e3%83%9b%e3%83%bc%e3%83%ab%e3%83%87%e3%83%bc%e3%82%bf/%e6%9d%b1%e4%ba%ac%e9%83%bd/%e3%83%9e%e3%83%ab%e3%83%8f%e3%83%b3%e6%96%b0%e5%ae%bf%e6%9d%b1%e5%ae%9d%e3%83%93%e3%83%ab%e5%ba%97-%e3%83%87%e3%83%bc%e3%82%bf%e4%b8%80%e8%a6%a7/",
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
    "Accept-Language": "ja,en-US;q=0.9,en;q=0.8",
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Download Anaslo floor maps with seat numbers.")
    parser.add_argument(
        "--output-dir",
        default="android_app/app/src/main/assets/floor_maps",
        help="Directory to write <store_id>.png files.",
    )
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    for store_id, list_url in STORE_LIST_PAGES.items():
        daily_url = latest_daily_page(list_url)
        image_url = floor_map_url(daily_url, referer=list_url)
        output_path = output_dir / f"{store_id}.png"
        output_path.write_bytes(fetch_bytes(image_url, referer=daily_url))
        print(f"{store_id}: {output_path} <- {image_url}")


def latest_daily_page(list_url: str) -> str:
    html = fetch_text(list_url, referer="https://ana-slo.com/")
    match = re.search(r'href=["\']([^"\']*20\d{2}-\d{2}-\d{2}[^"\']*-data/)["\']', html)
    if not match:
        raise RuntimeError(f"daily page not found: {list_url}")
    return urljoin(list_url, match.group(1))


def floor_map_url(daily_url: str, referer: str) -> str:
    html = fetch_text(daily_url, referer=referer)
    candidates = re.findall(
        r"https://ana-slo\.com/wp-content/uploads/20\d{2}/\d{2}/\d{8}_[A-Za-z0-9_]+_1\.png",
        html,
    )
    candidates = [url for url in candidates if "total_get_medals" not in url]
    if not candidates:
        raise RuntimeError(f"floor map image not found: {daily_url}")
    return candidates[0]


def fetch_text(url: str, referer: str) -> str:
    return fetch_bytes(url, referer=referer).decode("utf-8", errors="ignore")


def fetch_bytes(url: str, referer: str) -> bytes:
    headers = dict(HEADERS)
    headers["Referer"] = referer
    return urlopen(Request(url, headers=headers), timeout=60).read()


if __name__ == "__main__":
    main()
