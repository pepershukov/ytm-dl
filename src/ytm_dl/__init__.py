from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

PACKAGE_NAME = "ytm-dl"

try:
    __version__ = version(PACKAGE_NAME)
except PackageNotFoundError:
    __version__ = "10.2.0"