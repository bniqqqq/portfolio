import email
import html
import imaplib
import re
from email import policy
from email.utils import parseaddr

IMAP_TIMEOUT = 30
BATCH_LIMIT = 50          # максимум писем за один цикл
FETCH_LIMIT = 524288      # читаем не больше 512 КБ письма
BODY_CHARS = 3000         # длина тела в сообщении Telegram
SUBJECT_CHARS = 300


def _login(cfg: dict) -> imaplib.IMAP4_SSL:
    conn = imaplib.IMAP4_SSL(cfg["host"], cfg["port"], timeout=IMAP_TIMEOUT)
    try:
        conn.login(cfg["user"], cfg["password"])
        typ, _ = conn.select(cfg.get("folder", "INBOX"), readonly=True)
        if typ != "OK":
            raise RuntimeError(f"не удалось открыть папку {cfg.get('folder', 'INBOX')}")
    except Exception:
        _logout(conn)
        raise
    return conn


def _logout(conn: imaplib.IMAP4_SSL) -> None:
    try:
        conn.logout()
    except Exception:
        pass


def max_uid(cfg: dict) -> int:
    """Максимальный UID в папке (нужно при первом запуске)."""
    conn = _login(cfg)
    try:
        typ, data = conn.uid("SEARCH", None, "ALL")
        if typ != "OK" or not data or not data[0]:
            return 0
        uids = [int(x) for x in data[0].split()]
        return max(uids) if uids else 0
    finally:
        _logout(conn)


def fetch_since(cfg: dict, last: int) -> list[tuple[int, str]]:
    """Письма с UID > last в виде (uid, готовый текст для Telegram).

    За один вызов отдаёт не больше BATCH_LIMIT писем, остальные
    подберутся в следующем цикле.
    """
    conn = _login(cfg)
    try:
        typ, data = conn.uid("SEARCH", None, f"UID {last + 1}:*")
        if typ != "OK" or not data or not data[0]:
            return []

        # "UID n:*" всегда возвращает хотя бы последнее письмо, поэтому фильтруем
        uids = sorted(int(x) for x in data[0].split())
        uids = [u for u in uids if u > last][:BATCH_LIMIT]

        out: list[tuple[int, str]] = []
        for uid in uids:
            raw = _fetch_raw(conn, uid)
            out.append((uid, _format_mail(raw)))
        return out
    finally:
        _logout(conn)


def _fetch_raw(conn: imaplib.IMAP4_SSL, uid: int) -> bytes:
    # BODY.PEEK не ставит \Seen, частичная выборка ограничивает трафик
    typ, data = conn.uid("FETCH", str(uid), f"BODY.PEEK[]<0.{FETCH_LIMIT}>")
    if typ != "OK" or not data:
        return b""
    for item in data:
        if isinstance(item, tuple) and len(item) >= 2:
            return item[1]  # type: ignore[return-value]
    return b""


def _format_mail(raw: bytes) -> str:
    if not raw:
        return "(не удалось получить письмо)"
    try:
        msg = email.message_from_bytes(raw, policy=policy.default)
    except Exception:
        return "(не удалось разобрать письмо)"

    try:
        _, addr = parseaddr(str(msg.get("From", "")))
    except Exception:
        addr = ""
    from_ = addr or "?"

    try:
        subject = str(msg.get("Subject") or "").strip()
    except Exception:
        subject = ""
    subject = re.sub(r"\s+", " ", subject)[:SUBJECT_CHARS] or "(без темы)"

    body = _text_body(msg).strip()[:BODY_CHARS]

    return f"✉️ {from_}\n{subject}\n\n{body}".rstrip()


def _text_body(msg) -> str:
    try:
        part = msg.get_body(preferencelist=("plain", "html"))
    except Exception:
        return ""
    if part is None:
        return ""
    try:
        content = part.get_content()
    except Exception:
        return ""
    if not isinstance(content, str):
        return ""
    if part.get_content_type() == "text/html":
        content = _html_to_text(content)
    return content


def _html_to_text(src: str) -> str:
    src = re.sub(r"(?is)<(script|style|head).*?</\1>", "", src)
    src = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h[1-6])>", "\n", src)
    src = re.sub(r"(?s)<[^>]+>", " ", src)
    src = html.unescape(src)
    src = re.sub(r"[ \t\xa0]+", " ", src)
    src = re.sub(r"\n\s*\n+", "\n\n", src)
    return src.strip()
