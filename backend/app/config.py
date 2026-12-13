import os
COOKIE = "cyberbee_session"
SESSION_LIFETIME = 8 * 60 * 60


def setting(name):
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing environment setting: {name}")
    return value
