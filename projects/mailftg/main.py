import asyncio
import sys
from pathlib import Path

import config
import mail
import tg


async def main() -> None:
    cfg = config.load(Path("config.toml"))
    token = cfg["telegram"]["bot_token"]
    chat_id = cfg["telegram"]["chat_id"]

    state_file = Path(cfg["state_file"])
    last = load_state(state_file)
    if last is None:
        last = await asyncio.to_thread(mail.max_uid, cfg["mail"])
        save_state(state_file, last)
        print(f"первый запуск, стартовый UID = {last}", flush=True)

    print("работаю", flush=True)
    while True:
        try:
            items = await asyncio.to_thread(mail.fetch_since, cfg["mail"], last)
            for uid, text in items:
                await asyncio.to_thread(tg.send, token, chat_id, text)
                last = uid
                save_state(state_file, last)
        except Exception as e:
            print(f"ошибка: {e!r}", file=sys.stderr, flush=True)
        await asyncio.sleep(cfg["mail"]["interval_secs"])


def load_state(path: Path) -> int | None:
    try:
        return int(path.read_text().strip())
    except FileNotFoundError:
        return None


def save_state(path: Path, uid: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(str(uid))
    tmp.replace(path)


if __name__ == "__main__":
    asyncio.run(main())