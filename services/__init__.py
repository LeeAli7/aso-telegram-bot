"""Services package — lazily imports ai_client on first send_message call."""


def send_message(*args, **kwargs):
    from .ai_client import send_message as _send_message
    return _send_message(*args, **kwargs)
