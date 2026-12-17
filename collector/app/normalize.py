from datetime import datetime, timezone
from hashlib import sha256
from ipaddress import ip_address
import json

OUTCOMES = {
    "cowrie.session.connect": None,
    "cowrie.session.closed": None,
    "cowrie.login.failed": False,
    "cowrie.login.success": True,
}


def normalize(line: bytes):
    if len(line) > 65536:
        return None
    try:
        record = json.loads(line)
        if not isinstance(record, dict):
            return None
        kind = record["eventid"]
        if not isinstance(kind, str) or kind not in OUTCOMES:
            return None
        session = record["session"]
        username = record.get("username") if OUTCOMES[kind] is not None else None
        if not isinstance(session, str) or not session or len(session) > 128:
            return None
        if username is not None and (not isinstance(username, str) or len(username) > 255):
            return None
        for field in (session, username):
            if field is not None:
                field.encode("utf-8")
                if any(ord(char) < 32 or ord(char) == 127 for char in field):
                    return None
        occurred_at = datetime.fromisoformat(record["timestamp"])
        if occurred_at.utcoffset() is None:
            return None
        occurred_at = occurred_at.astimezone(timezone.utc)
        source = record.get("src_ip")
        if source is not None and (not isinstance(source, str) or "%" in source):
            return None
        source_ip = str(ip_address(source)) if source is not None else None
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
        return None

    fields = [kind, session, occurred_at.isoformat(), source_ip, username]
    return dict(
        fingerprint=sha256(json.dumps(fields).encode()).hexdigest(),
        event_type=kind, session_key=session, occurred_at=occurred_at,
        source_ip=source_ip, username=username, simulated_success=OUTCOMES[kind], details={},
    )
