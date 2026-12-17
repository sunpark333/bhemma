"""Generate a Telethon StringSession locally for the hosted /fdel userbot."""
import asyncio
import os

from telethon import TelegramClient
from telethon.sessions import StringSession


async def main():
    api_id = os.getenv("TELEGRAM_API_ID")
    api_hash = os.getenv("TELEGRAM_API_HASH")
    if not api_id or not api_hash:
        raise SystemExit("Set TELEGRAM_API_ID and TELEGRAM_API_HASH first.")

    phone = input("Userbot phone number (international format): ").strip()
    client = TelegramClient(StringSession(), int(api_id), api_hash)
    try:
        await client.start(phone=phone)
        print("\nCopy this session string directly into the hosting secret")
        print("TELEGRAM_USERBOT_SESSION. Never share it or commit it:\n")
        print(client.session.save())
    finally:
        await client.disconnect()


if __name__ == "__main__":
    asyncio.run(main())
