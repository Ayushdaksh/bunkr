import asyncio
import os
from telethon import TelegramClient

from bunkrr.config import (
    API_ID,
    API_HASH,
    SESSION_NAME,
    TARGET_CHANNEL_ID,
    ALBUM_SIZE,
)


class UserbotUploader:
    def __init__(self):
        self.client = TelegramClient(SESSION_NAME, API_ID, API_HASH)
        self.queue = asyncio.Queue()
        self.worker_task = None

    async def start(self):
        await self.client.start()
        print("[USERBOT] Logged in")
        self.worker_task = asyncio.create_task(self._worker())

    async def add_file(self, path: str):
        await self.queue.put(path)

    async def _worker(self):
        buffer = []

        while True:
            path = await self.queue.get()

            if path is None:
                break

            buffer.append(path)

            if len(buffer) >= ALBUM_SIZE:
                await self._upload_batch(buffer[:])
                buffer.clear()

        # flush leftovers
        if buffer:
            await self._upload_batch(buffer)

    async def _upload_batch(self, files):
        try:
            uploads = [await self.client.upload_file(f) for f in files]
            await self.client.send_file(TARGET_CHANNEL_ID, uploads)

            for f in files:
                os.remove(f)

            print(f"[UPLOAD] Album uploaded ({len(files)})")

        except Exception as e:
            print(f"[ALBUM FAILED] {e}")
            for f in files:
                await self._upload_single(f)

    async def _upload_single(self, path, retries=5):
        for attempt in range(1, retries + 1):
            try:
                await self.client.send_file(TARGET_CHANNEL_ID, path)
                os.remove(path)
                print(f"[UPLOAD] Single uploaded: {os.path.basename(path)}")
                return
            except Exception as e:
                await asyncio.sleep(3 * attempt)

        raise RuntimeError(f"Upload failed permanently: {path}")

    async def stop(self):
        await self.queue.put(None)
        await self.worker_task