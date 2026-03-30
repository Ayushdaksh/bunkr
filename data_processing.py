"""Data processing functions for bunkrr."""

import asyncio
import os
import time
from urllib.parse import urlparse

from aiohttp import (
    ClientSession,
    ClientTimeout,
    ClientPayloadError,
    client_exceptions,
)
from bs4 import BeautifulSoup

from bunkrr.utils import dedupe_path, get_filename


# =========================
# CONFIG
# =========================

DOMAIN_COOLDOWN = 2.0          # seconds per domain
MAX_RETRIES = 5                # per file
RETRY_BACKOFF = 2.0            # seconds
READ_CHUNK = 64 * 1024         # 64 KB

# Bunkr CDN mirrors (rotated on 5xx)
BUNKR_MIRRORS = [
    "i-kebab.bunkr.ru",
    "i-taquito.bunkr.ru",
    "i-nachos.bunkr.ru",
    "i-burrito.bunkr.ru",
]

# domain -> last request time
_LAST_DOMAIN_ACCESS: dict[str, float] = {}


# =========================
# HELPERS
# =========================

async def _respect_domain_cooldown(url: str) -> None:
    domain = urlparse(url).netloc
    now = time.monotonic()
    last = _LAST_DOMAIN_ACCESS.get(domain)

    if last is not None:
        delta = now - last
        if delta < DOMAIN_COOLDOWN:
            await asyncio.sleep(DOMAIN_COOLDOWN - delta)

    _LAST_DOMAIN_ACCESS[domain] = time.monotonic()


def _swap_bunkr_mirror(url: str, mirror: str) -> str:
    p = urlparse(url)
    return p._replace(netloc=mirror).geturl()


# =========================
# HTML FETCHING
# =========================

async def fetch_data(session: ClientSession, base_url: str, data_type: str):
    try:
        await _respect_domain_cooldown(base_url)

        async with session.get(base_url) as response:
            response.raise_for_status()
            html = await response.text()

        soup = BeautifulSoup(html, "html.parser")

        if data_type == "album-name":
            album_info = soup.find("div", class_="sm:text-lg")
            if album_info:
                h1 = album_info.find("h1")
                return h1.text.strip() if h1 else None
            return None

        if data_type == "image-url":
            data = soup.find_all("div", class_="grid-images_box-txt")
            return data if data else None

    except client_exceptions.ClientError as e:
        print(f"[FETCH ERROR] {e}")
        return None


def create_download_folder(base_path: str, *args) -> str:
    path = os.path.join(base_path, *args)
    os.makedirs(path, exist_ok=True)
    return path


# =========================
# MEDIA DOWNLOAD
# =========================

async def download_media(
    session: ClientSession,
    url: str,
    path: str,
    suggested_name: str | None = None,
) -> str:
    """
    Downloads ONE media file.
    Returns file path on success.
    Raises RuntimeError on final failure.
    """

    last_error = None

    for attempt in range(1, MAX_RETRIES + 1):
        for mirror in BUNKR_MIRRORS:
            try:
                attempt_url = _swap_bunkr_mirror(url, mirror)
                await _respect_domain_cooldown(attempt_url)

                async with session.get(attempt_url) as response:
                    response.raise_for_status()

                    filename = get_filename(
                        url, suggested_name, response.headers
                    )
                    file_path = dedupe_path(os.path.join(path, filename))

                    with open(file_path, "wb") as f:
                        while True:
                            chunk = await response.content.read(READ_CHUNK)
                            if not chunk:
                                break
                            f.write(chunk)

                    return file_path  # ✅ SUCCESS

            except client_exceptions.ClientResponseError as e:
                # Retry only on temporary CDN errors
                if e.status in (502, 503, 504):
                    last_error = e
                    continue
                raise

            except ClientPayloadError as e:
                last_error = e
                continue

            except client_exceptions.ClientError as e:
                last_error = e
                continue

        # backoff before next full retry cycle
        await asyncio.sleep(RETRY_BACKOFF * attempt)

    # ❌ FINAL FAILURE — STOP PIPELINE
    raise RuntimeError(
        f"Download failed after retries: {url}\nReason: {last_error}"
    )


# =========================
# LEGACY SEQUENTIAL HELPER
# =========================

async def download_images_from_urls(urls, album_folder):
    """
    Sequential downloader (legacy compatibility).
    Returns (downloaded_paths, failed_urls, errors)
    """

    timeout = ClientTimeout(total=None)
    downloaded, failed, errors = [], [], []

    async with ClientSession(timeout=timeout) as session:
        for item in urls:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                url, nice = item[0], item[1]
            else:
                url, nice = item, None

            try:
                path = await download_media(
                    session, url, album_folder, suggested_name=nice
                )
                downloaded.append(path)

            except Exception as e:
                failed.append(url)
                errors.append(str(e))

    return downloaded, failed, errors