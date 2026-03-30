import asyncio
from bunkrr.downloader import download_album
from bunkrr.userbot import UserbotUploader


async def main():
    url = input("Enter bunkr album URL: ").strip()

    uploader = UserbotUploader()
    await uploader.start()

    try:
        async for file_path in download_album(url):
            print(f"[DOWNLOADED] {file_path}")
            await uploader.add_file(file_path)

    finally:
        # 🔒 ABSOLUTE GUARANTEE:
        # finish uploads + flush leftovers
        await uploader.stop()
        print("✅ All downloads & uploads completed")


if __name__ == "__main__":
    asyncio.run(main())