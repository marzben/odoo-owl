"""FastAPI web application for Odoo Shift."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from odoo_shift import __version__
from odoo_shift.config.settings import load_settings
from .routers import analysis, plans, executions
from .routers import operations, snapshots, validations
from .routers import js_migrate
from .workspace import WorkspaceManager
from .tasks import TaskManager

_BASE = Path(__file__).parent
_TEMPLATES = _BASE / "templates"
_STATIC = _BASE / "static"

# ── Global singletons (initialized at startup) ──────

_settings = load_settings()
workspace_manager = WorkspaceManager(Path(_settings.web.workspace_dir))
task_manager = TaskManager()

app = FastAPI(
    title="Odoo Shift",
    version=__version__,
    description="Odoo migration tool - Web interface",
)

# Mount static files
if _STATIC.exists():
    app.mount("/static", StaticFiles(directory=str(_STATIC)), name="static")

# Include routers
app.include_router(analysis.router, prefix="/api/analysis", tags=["analysis"])
app.include_router(plans.router, prefix="/api/plans", tags=["plans"])
app.include_router(executions.router, prefix="/api/executions", tags=["executions"])
app.include_router(operations.router, prefix="/api/operations", tags=["operations"])
app.include_router(snapshots.router, prefix="/api/snapshots", tags=["snapshots"])
app.include_router(validations.router, prefix="/api/validations", tags=["validations"])
app.include_router(js_migrate.router, prefix="/api/js-migrate", tags=["js-migrate"])

templates = Jinja2Templates(directory=str(_TEMPLATES))


@app.on_event("startup")
async def startup() -> None:
    workspace_manager.initialize()


@app.on_event("shutdown")
async def shutdown() -> None:
    from odoo_shift.db.connection import PooledConnectionManager
    PooledConnectionManager.close_all_pools()


# ── HTML page routes ──────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request) -> HTMLResponse:
    """Main dashboard page."""
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={"version": __version__},
    )


@app.get("/snapshots", response_class=HTMLResponse)
async def snapshots_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="snapshots.html",
        context={"version": __version__},
    )


@app.get("/snapshots/{snapshot_id}", response_class=HTMLResponse)
async def snapshot_detail_page(request: Request, snapshot_id: str) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="snapshot_detail.html",
        context={"snapshot_id": snapshot_id, "version": __version__},
    )


@app.get("/analyses", response_class=HTMLResponse)
async def analyses_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="analyses.html",
        context={"version": __version__},
    )


@app.get("/analysis/{analysis_id}", response_class=HTMLResponse)
async def analysis_view(request: Request, analysis_id: str) -> HTMLResponse:
    """Analysis detail view."""
    return templates.TemplateResponse(
        request=request,
        name="analysis.html",
        context={"analysis_id": analysis_id, "version": __version__},
    )


@app.get("/plans", response_class=HTMLResponse)
async def plans_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="plans_list.html",
        context={"version": __version__},
    )


@app.get("/plan/{plan_id}", response_class=HTMLResponse)
async def plan_view(request: Request, plan_id: str) -> HTMLResponse:
    """Plan detail view."""
    return templates.TemplateResponse(
        request=request,
        name="plan.html",
        context={"plan_id": plan_id, "version": __version__},
    )


@app.get("/executions", response_class=HTMLResponse)
async def executions_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="executions_list.html",
        context={"version": __version__},
    )


@app.get("/execution/{execution_id}", response_class=HTMLResponse)
async def execution_view(request: Request, execution_id: str) -> HTMLResponse:
    """Execution monitoring view."""
    return templates.TemplateResponse(
        request=request,
        name="execution.html",
        context={"execution_id": execution_id, "version": __version__},
    )


@app.get("/validations", response_class=HTMLResponse)
async def validations_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="validations.html",
        context={"version": __version__},
    )


@app.get("/validations/{validation_id}", response_class=HTMLResponse)
async def validation_detail_page(request: Request, validation_id: str) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="validation_detail.html",
        context={"validation_id": validation_id, "version": __version__},
    )


@app.get("/operations/{task_id}", response_class=HTMLResponse)
async def operation_progress_page(request: Request, task_id: str) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="operation_progress.html",
        context={"task_id": task_id, "version": __version__},
    )


@app.get("/js-migrate", response_class=HTMLResponse)
async def js_migrate_page(request: Request) -> HTMLResponse:
    """JS Migration tool page."""
    return templates.TemplateResponse(
        request=request,
        name="js_migrate.html",
        context={"version": __version__},
    )


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "version": __version__}
