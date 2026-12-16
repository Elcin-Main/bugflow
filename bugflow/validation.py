"""Проверки на стороне сервера не зависят от формы в браузере."""

import base64
import binascii


class Problem(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def field(data, key, label, limit, required=True):
    value = data.get(key, "")
    if not isinstance(value, str) or "\x00" in value or len(value.strip()) > limit:
        raise Problem(422, f"Поле «{label}» должно содержать текст до {limit} символов.")
    value = value.strip()
    if required and not value:
        raise Problem(422, f"Заполните поле «{label}».")
    return value


def choice(value, options, label):
    if not isinstance(value, str) or value not in options:
        raise Problem(422, f"Недопустимое значение поля «{label}».")
    return value


def positive(value):
    return type(value) is int and 0 < value < 2**63


def screenshot(value):
    if value is None:
        return None
    signatures = {
        "data:image/png;base64": b"\x89PNG\r\n\x1a\n",
        "data:image/jpeg;base64": b"\xff\xd8\xff",
    }
    if isinstance(value, str):
        prefix, _, body = value.partition(",")
        if prefix in signatures:
            try:
                content = base64.b64decode(body, validate=True)
            except (ValueError, binascii.Error):
                content = b""
            if len(content) > 2 * 1024 * 1024:
                raise Problem(413, "Скриншот превышает 2 МБ.")
            if content.startswith(signatures[prefix]):
                return value
    raise Problem(422, "Нужен скриншот в формате PNG или JPEG.")
