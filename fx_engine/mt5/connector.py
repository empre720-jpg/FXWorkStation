"""Reusable MT5 connection layer used by fetchers and tests."""

from __future__ import annotations

import datetime as dt
from typing import Any

import MetaTrader5 as mt5


class MT5Connector:
    """Simple wrapper around MetaTrader5 initialization and symbol selection."""

    def __init__(self, login: int | None = None, password: str | None = None, server: str | None = None, path: str | None = None):
        self.login = login
        self.password = password
        self.server = server
        self.path = path
        self._connected = False

    def initialize(self) -> bool:
        if self._connected:
            return True

        params = {"path": self.path} if self.path else {}
        if self.login is not None:
            params["login"] = self.login
        if self.password is not None:
            params["password"] = self.password
        if self.server is not None:
            params["server"] = self.server

        ok = mt5.initialize(**params)
        self._connected = bool(ok)
        return ok

    def shutdown(self) -> None:
        if self._connected:
            mt5.shutdown()
            self._connected = False

    def verify_account(self) -> dict | None:
        if not self.initialize():
            return None
        return mt5.account_info()

    def select_symbol(self, symbol: str, enable: bool = True) -> bool:
        if not self.initialize():
            return False
        return bool(mt5.symbol_select(symbol, enable))

    def last_error(self) -> Any:
        return mt5.last_error()

    def is_connected(self) -> bool:
        return bool(self._connected or mt5.terminal_info())

    @staticmethod
    def to_utc_datetime(value: dt.datetime) -> dt.datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=dt.timezone.utc)
        return value.astimezone(dt.timezone.utc)

    def __enter__(self):
        self.initialize()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.shutdown()
