"""The flagbuddy command."""

import argparse
from pathlib import Path

from rich.console import Console
from rich.panel import Panel

from flag_buddy import checks
from flag_buddy.ai import rewrite_code
from flag_buddy.diff import apply_if_approved, confirm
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


EXPERIMENT_INSTRUCTIONS = """Add a Flagsmith A/B test to this file.
- Use the Flagsmith Python SDK: `from flagsmith import EventProcessorConfig, Flagsmith`. Create ONE client:
  Flagsmith(environment_key=os.environ["FLAGSMITH_KEY"],
            api_url=os.environ.get("FLAGSMITH_API_URL", "http://localhost:8000/api/v1/"),
            enable_events=True,
            event_processor_config=EventProcessorConfig(
                events_api_url=os.environ.get("FLAGSMITH_EVENTS_URL", "http://localhost:8000/api/")))
  Never use max_buffer_items=1.
- Give every visitor a stable id: reuse the app's existing user id if it has one, otherwise a random id kept in a cookie.
- Where the visitor sees the feature: flag = flagsmith.get_experiment_flag("{flag}", identifier=<visitor id>).
  If flag.value == "{variation}", show the NEW version: {idea}. Otherwise keep today's behaviour exactly as it is.
- Where success happens, call flagsmith.track_event("{event}", identifier=<visitor id>)."""


def experiment(args):
    fs = FlagsmithAdmin()
    project = pick(fs.projects(), args.project, "project")
    env = pick(fs.environments(project["id"]), args.env, "env")

    console.print(f"🧠 Asking the AI to add an A/B test for [bold]{args.flag}[/] to {args.file}...\n")
    old_code = Path(args.file).read_text()
    new_code = rewrite_code(EXPERIMENT_INSTRUCTIONS.format(
        flag=args.flag, variation=args.variation, idea=args.idea, event=args.event), old_code)
    if not apply_if_approved(args.file, new_code):
        return                                                    # human said no → create nothing

    if not confirm(f"\nCreate flag '{args.flag}', metric '{args.event}' and start the experiment "
                   f"in {project['name']} / {env['name']}?"):
        console.print("[yellow]Code changed, but nothing created in Flagsmith.[/]")
        return
    flag, option = fs.create_ab_flag(project["id"], args.flag, args.variation)
    metric = fs.find_or_create_metric(env["api_key"], args.event)
    exp = fs.create_and_start_experiment(env["api_key"], flag, option, metric,
                                         f"{args.idea} will increase '{args.event}'.")
    console.print(f"\n[bold green]🚀 Experiment started![/] "
                  f"http://localhost:8000/project/{project['id']}/environment/{env['api_key']}/experiments/{exp['id']}")


def main():
    parser = argparse.ArgumentParser(prog="flagbuddy", description="Your helper for Flagsmith flags and A/B tests.")
    sub = parser.add_subparsers(dest="command", required=True)
    d = sub.add_parser("doctor", help="Find common Flagsmith mistakes in your code and setup")
    d.add_argument("folder", nargs="?", default=".", help="folder with your Python code")
    d.add_argument("--project", help="Flagsmith project name")
    d.add_argument("--env", default="Development", help="environment name (default: Development)")

    e = sub.add_parser("experiment", help="Add an A/B test to a file and start it in Flagsmith")
    e.add_argument("file", help="the Python file to change")
    e.add_argument("--flag", required=True, help="name of the new flag, e.g. signup_button")
    e.add_argument("--variation", default="new", help="name of the new version (default: new)")
    e.add_argument("--idea", required=True, help="what the new version does, in plain words")
    e.add_argument("--event", required=True, help="success event to count, e.g. signup_clicked")
    e.add_argument("--project", help="Flagsmith project name")
    e.add_argument("--env", default="Development", help="environment name (default: Development)")

    args = parser.parse_args()
    if args.command == "doctor":
        doctor(args)
    elif args.command == "experiment":
        experiment(args)
