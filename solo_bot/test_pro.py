"""Pro rejimni Telegram'siz sinash: .venv/bin/python test_pro.py"""
import asyncio
import os
import time

from dotenv import load_dotenv

load_dotenv()

import ai  # noqa: E402
from db import Store  # noqa: E402


async def main() -> None:
    uid = int(os.environ["OWNER_TELEGRAM_ID"])
    store = Store(os.getenv("DB_PATH", "solo.db"))
    store.ensure_player(uid, "Player")
    t = time.time()
    print("1) Tizim vositalari bilan so'rov yuborildi, kuting...")
    reply = await ai.SystemAI(store).ask_pro(uid, "Salom. get_overview bilan holatimni ko'rib, bir jumlada ayt.")
    print(f"2) {time.time() - t:.0f} soniyada javob keldi:\n{reply}")


asyncio.run(main())
