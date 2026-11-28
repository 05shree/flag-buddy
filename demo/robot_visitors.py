"""SIMULATED TRAFFIC for the demo: robot visitors using the real demo site (demo/app.py must be running).
Never present these numbers as real users."""

import random

import requests

CLICK_CHANCE = {"control": 0.20, "new": 0.35}
counts = {}
for i in range(200):
    browser = requests.Session()
    page = browser.get("http://localhost:5001/").text
    group = "new" if "Sign up free" in page else "control"
    counts.setdefault(group, [0, 0])[0] += 1
    if random.random() < CLICK_CHANCE[group]:
        browser.post("http://localhost:5001/signup")
        counts[group][1] += 1
for group, (visitors, clicks) in counts.items():
    print(f"{group}: {visitors} visitors, {clicks} clicks (simulated)")
