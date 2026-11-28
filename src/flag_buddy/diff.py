"""Shows a coloured before/after of a file, and only saves it if the human says yes."""

import difflib
from pathlib import Path

from rich.console import Console

console = Console()


def show_diff(old, new, filename):
    lines = difflib.unified_diff(old.splitlines(), new.splitlines(),
                                 fromfile=f"{filename} (before)", tofile=f"{filename} (after)", lineterm="")
    for line in lines:
        if line.startswith("+") and not line.startswith("+++"):
            console.print(line, style="green", markup=False, highlight=False)
        elif line.startswith("-") and not line.startswith("---"):
            console.print(line, style="red", markup=False, highlight=False)
        else:
            console.print(line, markup=False, highlight=False)


def confirm(question):
    """Ask y/n. Anything except 'y' means NO (safe by default)."""
    return input(f"{question} (y/n) ").strip().lower() == "y"


def apply_if_approved(path, new_code):
    """Show the change; write the file only if the human approves. Returns True if saved."""
    path = Path(path)
    old_code = path.read_text()
    if old_code == new_code:
        console.print("Nothing to change ✅")
        return False
    show_diff(old_code, new_code, path.name)
    if confirm(f"\nApply this change to {path.name}?"):
        path.write_text(new_code)
        console.print(f"[green]✅ Saved {path.name}[/]")
        return True
    console.print("[yellow]Skipped, nothing changed.[/]")
    return False
