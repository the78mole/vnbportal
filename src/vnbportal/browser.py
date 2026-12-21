"""Browser-Transport für Module mit `transport = "browser"` oder `login_mode = "interactive"`.

Nutzt Playwright (optionales Extra: `uv tool install 'vnbportal[browser]'`). Bei
`login_mode = "interactive"` (Bot-Schutz, Captcha, 2FA) öffnet sich ein **sichtbares** Fenster,
der Mensch meldet sich an, danach übernimmt der Client die Sitzung (Cookies/Storage) und legt sie
im Cache ab (`~/.cache/vnbportal/<nb>/session.json`, 0600). Bot-Schutz wird nie automatisch gelöst.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from vnbportal.exceptions import VnbportalError

INSTALL_HINT = "Playwright fehlt: uv tool install 'vnbportal[browser]' und einmal 'playwright install chromium'"


def _sync_playwright() -> Any:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # optionales Extra
        raise VnbportalError(INSTALL_HINT) from exc
    return sync_playwright


def interactive_login(
    url: str,
    session_path: Path,
    *,
    is_logged_in: Callable[[Any], bool],
    timeout_s: float = 600.0,
    wait: Callable[[str], Any] = input,
) -> Path:
    """Sichtbares Fenster öffnen, Mensch loggt sich ein, Sitzung speichern.

    `is_logged_in(page)` prüft, ob die Anmeldung geklappt hat (z. B. Begrüßungstext sichtbar).
    """
    sync_playwright = _sync_playwright()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()
        page.goto(url)
        wait("Bitte im Browserfenster anmelden (inkl. Captcha/2FA), dann hier Enter drücken: ")
        if not is_logged_in(page):
            browser.close()
            raise VnbportalError("Anmeldung nicht erkannt, Sitzung nicht gespeichert")
        session_path.parent.mkdir(parents=True, exist_ok=True)
        context.storage_state(path=str(session_path))
        os.chmod(session_path, 0o600)
        browser.close()
    return session_path


def open_session(session_path: Path, *, headed: bool = False) -> tuple[Any, Any, Any]:
    """Gespeicherte Sitzung laden. Gibt (playwright, browser, context) zurück; Aufrufer schließt."""
    if not session_path.exists():
        raise VnbportalError("Keine gespeicherte Sitzung, zuerst 'vnbportal <nb> login' ausführen")
    sync_playwright = _sync_playwright()
    pw = sync_playwright().start()
    browser = pw.chromium.launch(headless=not headed)
    context = browser.new_context(storage_state=str(session_path))
    return pw, browser, context
