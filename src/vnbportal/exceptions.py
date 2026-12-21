class VnbportalError(Exception):
    """Basis aller Fehler, die die CLI als „Fehler: …“ ausgibt (Exit-Code 1)."""


class ConfigError(VnbportalError):
    """Konfiguration fehlt, ist ungültig oder unsicher."""


class NotSupportedError(VnbportalError):
    """Das Netzbetreiber-Modul kann diesen Befehl/Prozess (noch) nicht."""
