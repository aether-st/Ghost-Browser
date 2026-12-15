"""Ядро Ghost Browser: Tor, приватность, шифрование, отпечаток."""

from core.version import VERSION, version_string

__version__ = version_string()

__all__ = ["VERSION", "__version__", "version_string"]
