import time
import requests

MAX_CHARS = 4000
API = "https://api.telegram.org"


def send(token: str, chat_id: str | int, text: str) -> None:
    url = f"{API}/bot{token}/sendMessage"
    data = {
        "chat_id": chat_id,
        "text": text[:MAX_CHARS],
        "disable_web_page_preview": "true",
    }
    for attempt in range(5):
        try:
            r = requests.post(url, data=data, timeout=30)
        except requests.RequestException:
            time.sleep(2 ** attempt)
            continue
        if r.status_code == 429:
            retry = r.json().get("parameters", {}).get("retry_after", 5)
            time.sleep(retry + 1)
            continue
        if r.ok:
            return
        raise RuntimeError(f"Telegram {r.status_code}: {r.text}")
    raise RuntimeError("не удалось отправить после повторов")