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


def results(args):
    fs = FlagsmithAdmin()
    project = pick(fs.projects(), args.project, "project")
    env = pick(fs.environments(project["id"]), args.env, "env")
    flag = fs.find_flag(project["id"], env["id"], args.flag)
    exp = fs.experiment_for_flag(env["api_key"], flag["id"])
    if not exp:
        raise SystemExit(f"❌ No experiment found for '{args.flag}'.")
    res = fs.results(env["api_key"], exp["id"])
    console.print(f"📊 [bold]{exp['name']}[/] ({exp.get('status')})")
    payload = (res or {}).get("payload") or {}
    metrics = payload.get("metrics") or []
    if not metrics:
        console.print("⏳ No results computed yet. Wait a minute and run this again.")
        return
    metric = metrics[0]
    for name, s in (metric.get("variants") or {}).items():
        rate = s["sum"] / s["n"] * 100 if s.get("n") else 0
        console.print(f"   {name:8} {s.get('n', 0)} visitors, {int(s.get('sum', 0))} conversions ({rate:.1f}%)")
    enough = all(s.get("n", 0) >= 50 and s.get("sum", 0) >= 5 for s in (metric.get("variants") or {}).values())
    for name, inf in (metric.get("inference") or {}).items():
        if not inf or not enough:
            console.print("⏳ Not enough data yet: needs ≥50 visitors and ≥5 conversions per version.")
            continue
        chance, lift = inf["chance_to_win"], inf["lift"]
        console.print(f"   '{name}' vs control: {chance:.0%} chance it's better, {lift:+.0%} "
                      f"(likely between {inf['ci_low']:+.0%} and {inf['ci_high']:+.0%})")
        if chance >= 0.95:
            console.print(f"[bold green]🏆 '{name}' wins.[/] Next: flagbuddy cleanup <file> --flag {args.flag} --keep {name}")
        elif chance <= 0.05:
            console.print(f"[bold green]🏆 control wins.[/] Next: flagbuddy cleanup <file> --flag {args.flag} --keep control")
        else:
            console.print("🤔 No clear winner yet. Keep the experiment running.")


CLEANUP_INSTRUCTIONS = """Remove the Flagsmith A/B test for the flag "{flag}" from this file.
- Keep ONLY the behaviour for the version "{keep}" ("control" means the original behaviour before the test).
- Remove the get_experiment_flag("{flag}", ...) call, the if/else around it, and the code for the losing version.
- Remove track_event calls, visitor-id/cookie code, the Flagsmith client and its imports ONLY if nothing else in the
  file still needs them (for example other flags).
- Keep everything else exactly as it is.
- Finally, remove imports, variables and constants that are no longer used (including the losing version's code)."""


def cleanup(args):
    fs = FlagsmithAdmin()
    project = pick(fs.projects(), args.project, "project")
    env = pick(fs.environments(project["id"]), args.env, "env")
    flag = fs.find_flag(project["id"], env["id"], args.flag)

    console.print(f"🧹 Asking the AI to remove the '{args.flag}' test and keep '{args.keep}'...\n")
    new_code = rewrite_code(CLEANUP_INSTRUCTIONS.format(flag=args.flag, keep=args.keep), Path(args.file).read_text())
    apply_if_approved(args.file, new_code)

    # SAFETY: never delete a flag that the code still uses (that crashes the app)
    still_used = checks.flags_used_in_code(Path(args.file).parent).get(args.flag)
    if still_used:
        console.print(f"[bold red]🛑 '{args.flag}' is still used in the code, so I won't delete it:[/]")
        for place in still_used:
            console.print(f"   📍 {place}")
        return
    if not confirm(f"\n✅ '{args.flag}' is no longer used in the code. End the experiment and delete the flag?"):
        console.print("[yellow]Flag kept in Flagsmith.[/]")
        return
    exp = fs.experiment_for_flag(env["api_key"], flag["id"])
    if exp and exp.get("status") != "completed":
        fs.complete_experiment(env["api_key"], exp["id"])
        console.print("🏁 Experiment completed.")
    fs.delete_flag(project["id"], flag["id"])
    console.print(f"[bold green]🗑️  Flag '{args.flag}' deleted. All clean![/]")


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

    r = sub.add_parser("results", help="Explain an experiment's results in plain English")
    r.add_argument("--flag", required=True, help="the experiment's flag name")
    r.add_argument("--project", help="Flagsmith project name")
    r.add_argument("--env", default="Development", help="environment name (default: Development)")

    c = sub.add_parser("cleanup", help="Keep the winner, remove the test code, then delete the flag safely")
    c.add_argument("file", help="the Python file with the experiment")
    c.add_argument("--flag", required=True, help="the experiment's flag name")
    c.add_argument("--keep", required=True, help="the version to keep: e.g. new, or control")
    c.add_argument("--project", help="Flagsmith project name")
    c.add_argument("--env", default="Development", help="environment name (default: Development)")

    args = parser.parse_args()
    if args.command == "doctor":
        doctor(args)
    elif args.command == "experiment":
        experiment(args)
    elif args.command == "results":
        results(args)
    elif args.command == "cleanup":
        cleanup(args)
