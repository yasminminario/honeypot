import os
from uuid import UUID

LAB_DATASET_ID = UUID("a039522a-98d9-4ad3-98ca-17c8fc523c82")
COOKIE = "cyberbee_session"
SESSION_LIFETIME = 8 * 60 * 60


def setting(name):
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing environment setting: {name}")
    return value
