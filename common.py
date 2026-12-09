from datetime import datetime


def isonow() -> str:
    return datetime.now().isoformat()
