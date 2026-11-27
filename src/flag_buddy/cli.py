"""The flagbuddy command."""

import argparse

from rich.console import Console
from rich.panel import Panel

from flag_buddy import checks
from flag_buddy.flagsmith_api import FlagsmithAdmin

console = Console()


def pick(items, name, kind):
    """Choose a project/environment by name (or the only one, if there's just one)."""
    names = ", ".join(i["name"] for i in items)
    if name:
        for item in items:
            if item["name"] == name:
                return item
        raise SystemExit(f"❌ No {kind} called '{name}'. Found: {names}")
    if len(items) == 1:
        return items[0]
    raise SystemExit(f"❌ Several {kind}s found ({names}). Choose one with --{kind} NAME")


def doctor(args):
    fs = FlagsmithAdmin()
    project = pick(fs.projects(), args.project, "project")
    env = pick(fs.environments(project["id"]), args.env, "env")
    flags = fs.flags(project["id"], env["id"])
    console.print(f"🩺 Checking [bold]{args.folder}[/] against Flagsmith "
                  f"[bold]{project['name']} / {env['name']}[/]\n")

    problems = (
        checks.check_flag_names(checks.flags_used_in_code(args.folder), [f["name"] for f in flags])
        + checks.check_hidden_overrides(fs, env, flags)
        + checks.check_event_settings(args.folder)
    )
    for p in problems:
        body = "\n".join(f"📍 {w}" for w in p["where"]) + f"\n💡 {p['fix']}"
        console.print(Panel(body, title=f"⚠️  {p['title']}", title_align="left", border_style="yellow"))

    if problems:
        console.print(f"\n[bold yellow]Found {len(problems)} problem(s).[/]")
    else:
        console.print("[bold green]✅ No problems found. Your flags look healthy![/]")


def main():
    parser = argparse.ArgumentParser(prog="flagbuddy", description="Your helper for Flagsmith flags and A/B tests.")
    sub = parser.add_subparsers(dest="command", required=True)
    d = sub.add_parser("doctor", help="Find common Flagsmith mistakes in your code and setup")
    d.add_argument("folder", nargs="?", default=".", help="folder with your Python code")
    d.add_argument("--project", help="Flagsmith project name")
    d.add_argument("--env", default="Development", help="environment name (default: Development)")
    args = parser.parse_args()
    if args.command == "doctor":
        doctor(args)
