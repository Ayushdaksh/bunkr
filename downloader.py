"""This module contains the function to download images from bunkrr albums."""

import os
from typing import Optional, Tuple

from aiohttp import ClientSession

from bunkrr.data_processing import (
    create_download_folder,
    download_media,
    fetch_data,
)
from bunkrr.utils import sanitize
from bunkrr.config import DOWNLOAD_DIR


async def fetch_album_data(
    session: ClientSession, url: str
) -> Tuple[Optional[str], Optional[list]]:
    album_name = await fetch_data(session, url, "album-name")
    if album_name:
        print(f"\n[*] Downloading file(s) from album: {album_name}")

    image_data = await fetch_data(session, url, "image-url")
    return album_name, image_data


async def download_album(url: str):
    """
    Async generator.
    Yields file paths one by one as soon as they are downloaded.
    Stops on ANY permanent failure.
    """

    async with ClientSession() as session:
        album_name, image_data = await fetch_album_data(session, url)
        if not image_data:
            return

        folder = sanitize(album_name or "album")
        folder_path = create_download_folder(DOWNLOAD_DIR, folder)

        for data in image_data:
            img = data.find("img")
            name_tag = data.find("p")

            if not img or not name_tag:
                continue

            src = img.get("src")
            filename = name_tag.text.strip()

            if not src or not filename:
                continue

            base = src.replace("/thumbs/", "/").rsplit(".", 1)[0]
            ext = os.path.splitext(filename)[1]
            media_url = base + ext

            try:
                file_path = await download_media(
                    session,
                    media_url,
                    folder_path,
                    suggested_name=filename,
                )
                print(f"[DOWNLOADED] {file_path}")
                yield file_path

            except Exception as e:
                # ❌ DO NOT SKIP — STOP PIPELINE
                raise RuntimeError(
                    f"Download failed permanently:\n{media_url}\nReason: {e}"
                )