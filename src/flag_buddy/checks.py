"""Doctor checks: each one finds a common Flagsmith mistake."""

import difflib
import re
from pathlib import Path

SKIP_DIRS = {".venv", "venv", ".git", "node_modules", "site-packages", "__pycache__"}

# Finds the flag name inside SDK calls, e.g. get_feature_value("button_color") -> button_color
FLAG_CALL = re.compile(
    r"""(?:get_experiment_flag|is_feature_enabled|get_feature_value|get_flag|track_exposure_event)"""
    r"""\(\s*["']([^"']+)["']"""
)


def python_files(folder):
    for path in Path(folder).rglob("*.py"):
        if not SKIP_DIRS & set(path.parts):
            yield path


def flags_used_in_code(folder):
    """Return {flag_name: ["file.py:12", ...]} for every flag the code asks Flagsmith about."""
    found = {}
    for path in python_files(folder):
        for line_no, line in enumerate(path.read_text(errors="ignore").splitlines(), start=1):
            for name in FLAG_CALL.findall(line):
                found.setdefault(name, []).append(f"{path}:{line_no}")
    return found


def check_flag_names(code_flags, flagsmith_names):
    """Check #1: flags used in code that don't exist in Flagsmith (typos!)."""
    problems = []
    for name, places in code_flags.items():
        if name in flagsmith_names:
            continue
        close = difflib.get_close_matches(name, flagsmith_names, n=1)
        problems.append({
            "title": f"Flag '{name}' is used in your code but doesn't exist in Flagsmith",
            "where": places,
            "fix": f"Did you mean '{close[0]}'?" if close else "Create the flag in Flagsmith, or fix the name.",
        })
    return problems


def check_hidden_overrides(fs, env, flags):
    """Check #2: overrides Flagsmith created by itself (e.g. left behind by an ended experiment)."""
    problems = []
    for flag in flags:
        if not flag.get("num_segment_overrides"):
            continue
        for o in fs.segment_overrides(env["id"], flag["id"]):
            if o.get("is_system_segment"):
                problems.append({
                    "title": f"Hidden override on '{flag['name']}' in {env['name']}",
                    "where": [f"segment '{o.get('segment_name')}' (managed by {o.get('segment_managed_by')})"],
                    "fix": "This override isn't shown in the dashboard and beats the flag's main value. "
                           "If its experiment has ended, users may still be getting the old value.",
                })
    return problems


def check_event_settings(folder):
    """Check #3: event settings that silently lose A/B test data."""
    problems = []
    for path in python_files(folder):
        text = path.read_text(errors="ignore")
        if re.search(r"max_buffer_items\s*=\s*1\b", text):
            problems.append({
                "title": "Event buffer size is 1: exposures get dropped",
                "where": [str(path)],
                "fix": "Remove max_buffer_items=1 and call flagsmith.close() before your program exits.",
            })
        if "get_experiment_flag(" in text and "enable_events" not in text:
            problems.append({
                "title": "Experiment flag used, but events are not enabled",
                "where": [str(path)],
                "fix": "Pass enable_events=True to Flagsmith(...), or no exposures are recorded.",
            })
        if "enable_events=True" in text and ".close(" not in text and "flush_events(" not in text:
            problems.append({
                "title": "Events are enabled but never flushed",
                "where": [str(path)],
                "fix": "Call flagsmith.close() when your program exits, or the last events are lost.",
            })
    return problems
