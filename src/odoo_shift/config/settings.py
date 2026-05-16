"""Configuration system using Pydantic Settings + TOML."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, model_validator

if sys.version_info >= (3, 11):
    import tomllib
else:
    import tomli as tomllib


class DatabaseSettings(BaseModel):
    connect_timeout: int = 10
    statement_timeout: int = 300_000


class AnalysisWeights(BaseModel):
    name_similarity: float = Field(0.30, ge=0)
    same_ttype: float = Field(0.25, ge=0)
    same_relation: float = Field(0.15, ge=0)
    xmlid_similarity: float = Field(0.20, ge=0)
    same_attributes: float = Field(0.10, ge=0)

    @model_validator(mode="after")
    def validate_weights_sum(self) -> AnalysisWeights:
        total = (
            self.name_similarity + 
            self.same_ttype + 
            self.same_relation + 
            self.xmlid_similarity + 
            self.same_attributes
        )
        # On autorise une petite marge d'erreur pour les flottants (ex: 0.999)
        if not (0.99 <= total <= 1.01):
            raise ValueError(f"La somme des poids doit être égale à 1.0 (actuellement {total})")
        return self


class AnalysisSettings(BaseModel):
    rename_threshold: float = 0.70
    rename_confirm_threshold: float = 0.50
    weights: AnalysisWeights = Field(default_factory=AnalysisWeights)


class MigrationSettings(BaseModel):
    default_mode: str = "dry_run"
    enable_checkpoints: bool = True
    checkpoint_db: str = ".oshift_checkpoints.db"
    isolation_level: str = "serializable"
    max_retries: int = 5
    retry_base_delay_ms: int = 100


class ValidationSettings(BaseModel):
    pre_checks: bool = True
    post_checks: bool = True
    strict_pre_checks: bool = False


class ReportingSettings(BaseModel):
    default_format: str = "html"
    output_dir: str = "./reports"


class WebSettings(BaseModel):
    host: str = "127.0.0.1"
    port: int = 8080
    workspace_dir: str = "oshift_workspace"


class RpcSettings(BaseModel):
    enabled: bool = False
    url: str = "http://localhost:8069"
    db: str = ""
    user: str = "admin"
    password: str = "admin"
    timeout: int = 120


class ShiftSettings(BaseModel):
    """Root configuration model."""

    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    analysis: AnalysisSettings = Field(default_factory=AnalysisSettings)
    migration: MigrationSettings = Field(default_factory=MigrationSettings)
    validation: ValidationSettings = Field(default_factory=ValidationSettings)
    reporting: ReportingSettings = Field(default_factory=ReportingSettings)
    web: WebSettings = Field(default_factory=WebSettings)
    rpc: RpcSettings = Field(default_factory=RpcSettings)


# Backward-compatible alias
OwlSettings = ShiftSettings


def load_settings(config_path: Path | None = None) -> ShiftSettings:
    """Load settings from a TOML file, falling back to defaults."""
    if config_path is None:
        # Search for oshift.toml then owl.toml in cwd and parent directories
        cwd = Path.cwd()
        for directory in [cwd, *cwd.parents]:
            for name in ("oshift.toml", "owl.toml"):
                candidate = directory / name
                if candidate.exists():
                    config_path = candidate
                    break
            if config_path is not None:
                break

    if config_path is not None and config_path.exists():
        with open(config_path, "rb") as f:
            data: dict[str, Any] = tomllib.load(f)
        return ShiftSettings(**data)

    return ShiftSettings()
