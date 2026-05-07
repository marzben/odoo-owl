"""Fixtures partagées pour les tests.

Tests d'intégration :
    Les tests marqués @pytest.mark.integration nécessitent une vraie base
    PostgreSQL Odoo. Ils sont skippés par défaut.

    Pour les activer, définir la variable d'environnement :
        ODOO_TEST_DSN="postgresql://odoo:odoo@localhost:5432/odoo16"

    Pour les exécuter :
        pytest -m integration
        pytest -m integration --odoo-dsn "postgresql://..."
"""

from __future__ import annotations

import os

import pytest

from odoo_shift.db.connection import DatabaseConnection


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--odoo-dsn",
        action="store",
        default=None,
        help="DSN PostgreSQL pour les tests d'intégration (ex: postgresql://odoo:odoo@localhost:5432/odoo16)",
    )


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers",
        "integration: tests nécessitant une vraie base PostgreSQL Odoo",
    )


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Skip les tests d'intégration si pas de DSN disponible."""
    dsn = config.getoption("--odoo-dsn") or os.environ.get("ODOO_TEST_DSN")
    if dsn:
        return

    skip_marker = pytest.mark.skip(reason="Pas de DSN Odoo (--odoo-dsn ou ODOO_TEST_DSN)")
    for item in items:
        if "integration" in item.keywords:
            item.add_marker(skip_marker)


@pytest.fixture(scope="session")
def odoo_dsn(request: pytest.FixtureRequest) -> str:
    """Retourne le DSN pour les tests d'intégration."""
    dsn = request.config.getoption("--odoo-dsn") or os.environ.get("ODOO_TEST_DSN")
    if not dsn:
        pytest.skip("Pas de DSN Odoo disponible")
    return dsn


@pytest.fixture(scope="session")
def db_connection(odoo_dsn: str) -> DatabaseConnection:
    """Connexion DB partagée pour toute la session de tests d'intégration."""
    db = DatabaseConnection(odoo_dsn, autocommit=True)
    db.connect()
    yield db
    db.close()
