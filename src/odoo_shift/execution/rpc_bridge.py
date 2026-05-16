"""Optional RPC bridge for connecting to a running Odoo instance."""

from __future__ import annotations

import logging
import xmlrpc.client
from typing import Any

logger = logging.getLogger(__name__)


class OdooRpcBridge:
    """XML-RPC client for connecting to a running Odoo instance.

    Provides proxy methods for ORM operations that cannot be done via SQL alone,
    such as recomputing stored fields, triggering module upgrades, etc.

    Usage:
        bridge = OdooRpcBridge("http://localhost:8069", "mydb", "admin", "admin")
        if bridge.connect():
            bridge.recompute_fields("account.move", ["tax_totals"])
            bridge.disconnect()
    """

    def __init__(self, url: str, db: str, user: str, password: str, timeout: int = 120) -> None:
        self.url = url.rstrip("/")
        self.db = db
        self.user = user
        self.password = password
        self.timeout = timeout
        self.uid: int | None = None
        self._common: xmlrpc.client.ServerProxy | None = None
        self._object: xmlrpc.client.ServerProxy | None = None

    def connect(self) -> bool:
        """Authenticate and establish the RPC connection."""
        try:
            self._common = xmlrpc.client.ServerProxy(
                f"{self.url}/xmlrpc/2/common",
                allow_none=True,
            )
            self.uid = self._common.authenticate(self.db, self.user, self.password, {})
            if not self.uid:
                logger.error("RPC authentication failed for user %s on %s", self.user, self.db)
                return False

            self._object = xmlrpc.client.ServerProxy(
                f"{self.url}/xmlrpc/2/object",
                allow_none=True,
            )
            logger.info("RPC connected to %s (db=%s, uid=%d)", self.url, self.db, self.uid)
            return True
        except Exception as exc:
            logger.error("RPC connection failed: %s", exc)
            return False

    def disconnect(self) -> None:
        """Clean up RPC resources."""
        self._common = None
        self._object = None
        self.uid = None
        logger.info("RPC disconnected")

    @property
    def is_connected(self) -> bool:
        return self.uid is not None and self._object is not None

    # ── ORM Proxy Methods ──────────────────────────────────────

    def execute(self, model: str, method: str, *args: Any, **kwargs: Any) -> Any:
        """Execute an arbitrary ORM method via RPC."""
        if not self.is_connected:
            raise RuntimeError("RPC not connected")
        return self._object.execute_kw(
            self.db, self.uid, self.password,
            model, method, list(args), kwargs,
        )

    def search_read(
        self, model: str, domain: list, fields: list[str], limit: int | None = None
    ) -> list[dict]:
        """Proxy to env[model].search_read()."""
        kwargs: dict[str, Any] = {"fields": fields}
        if limit:
            kwargs["limit"] = limit
        return self.execute(model, "search_read", domain, **kwargs)

    def search(self, model: str, domain: list, limit: int | None = None) -> list[int]:
        """Proxy to env[model].search()."""
        kwargs: dict[str, Any] = {}
        if limit:
            kwargs["limit"] = limit
        return self.execute(model, "search", domain, **kwargs)

    def read(self, model: str, ids: list[int], fields: list[str]) -> list[dict]:
        """Proxy to env[model].read()."""
        return self.execute(model, "read", ids, {"fields": fields})

    def write(self, model: str, ids: list[int], vals: dict) -> bool:
        """Proxy to env[model].write()."""
        return self.execute(model, "write", ids, vals)

    def create(self, model: str, vals: dict) -> int:
        """Proxy to env[model].create()."""
        return self.execute(model, "create", vals)

    def unlink(self, model: str, ids: list[int]) -> bool:
        """Proxy to env[model].unlink()."""
        return self.execute(model, "unlink", ids)

    # ── Odoo-Specific Operations ──────────────────────────────

    def recompute_fields(self, model: str, fields: list[str]) -> None:
        """Trigger recomputation of stored computed fields.

        Calls _recompute_todo() or equivalent depending on Odoo version.
        """
        try:
            # Try the modern approach: flush + recompute
            self.execute(model, "flush_model", fields)
            logger.info("Recomputed %s fields via RPC: %s", model, fields)
        except Exception:
            # Fallback: search all records and trigger write to force recompute
            try:
                ids = self.search(model, [])
                if ids:
                    # Reading the fields forces recomputation
                    self.execute(model, "read", ids, {"fields": fields})
                    logger.info("Triggered recompute by read for %s.%s", model, fields)
            except Exception as exc:
                logger.warning("Could not recompute %s.%s via RPC: %s", model, fields, exc)

    def update_module_list(self) -> None:
        """Call base.module.update to refresh the module list."""
        try:
            self.execute("base.module.update", "update_module")
            logger.info("Module list updated via RPC")
        except Exception as exc:
            logger.warning("Could not update module list: %s", exc)

    def upgrade_module(self, module_name: str) -> None:
        """Trigger a module upgrade via the ORM."""
        try:
            ids = self.search("ir.module.module", [("name", "=", module_name)])
            if ids:
                self.execute("ir.module.module", "button_immediate_upgrade", ids)
                logger.info("Module '%s' upgrade triggered via RPC", module_name)
            else:
                logger.warning("Module '%s' not found for upgrade", module_name)
        except Exception as exc:
            logger.warning("Could not upgrade module '%s': %s", module_name, exc)

    def invalidate_caches(self) -> None:
        """Invalidate all ORM caches."""
        try:
            self.execute("ir.model", "clear_caches")
            logger.info("ORM caches invalidated via RPC")
        except Exception as exc:
            logger.warning("Could not invalidate caches: %s", exc)
