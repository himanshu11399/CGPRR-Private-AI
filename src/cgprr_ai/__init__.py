"""CGPRR private AI platform prototype (case Part E)."""

import sys


def utf8_console() -> None:
    """Windows consoles default to cp1252; answers may contain non-Latin text or the rupee sign."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")
