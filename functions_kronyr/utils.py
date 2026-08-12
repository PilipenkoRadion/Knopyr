import re

TG_LINK_RE = re.compile(
    r"^(?:https?://)?(?:t\.me|telegram\.me)/(?:@)?([a-zA-Z0-9_]{4,32})/?$"
)


def normalize_telegram_identifier(raw: str) -> str:
    if raw is None:
        raise ValueError("Пустой идентификатор")

    value = raw.strip()
    if not value:
        raise ValueError("Пустой идентификатор")

    m = TG_LINK_RE.match(value)
    if m:
        return m.group(1).lower()

    if value.startswith("@"):
        value = value[1:]


    if re.fullmatch(r"-?\d+", value):
        return value

    if not re.fullmatch(r"[a-zA-Z0-9_]{4,32}", value):
        raise ValueError(
            "Некорректный формат. Укажите @username, username, ID или ссылку t.me/..."
        )

    return value.lower()


def identifier_for_telethon(identifier: str):
    if re.fullmatch(r"-?\d+", identifier):
        return int(identifier)
    return identifier