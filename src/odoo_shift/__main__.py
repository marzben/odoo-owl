"""Entry point for `python -m odoo_shift` and the `oshift` CLI command."""

import sys

from rich.console import Console

from odoo_shift.cli.app import app
from odoo_shift.core.exceptions import ShiftError


def main() -> None:
    try:
        app()
    except ShiftError as exc:
        console = Console(stderr=True)
        console.print(f"[bold red]Error:[/bold red] {exc}")
        sys.exit(1)
    except FileNotFoundError as exc:
        console = Console(stderr=True)
        console.print(f"[bold red]Error:[/bold red] File not found: {exc.filename}")
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
