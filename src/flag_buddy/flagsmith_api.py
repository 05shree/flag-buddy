"""Talks to the Flagsmith Admin API."""

import os

import requests


class FlagsmithAdmin:
    def __init__(self):
        self.api = os.environ.get("FLAGSMITH_API_URL", "http://localhost:8000/api/v1").rstrip("/")
        key = os.environ.get("FLAGSMITH_ADMIN_KEY")
        if not key:
            raise SystemExit("❌ Please set FLAGSMITH_ADMIN_KEY (Organisation Settings → API Keys).")
        self.headers = {"Authorization": f"Api-Key {key}"}

    def get(self, path, **params):
        """GET something from Flagsmith; return a list (handles paged and plain answers)."""
        response = requests.get(f"{self.api}{path}", headers=self.headers, params=params, timeout=10)
        response.raise_for_status()
        data = response.json()
        return data["results"] if isinstance(data, dict) and "results" in data else data

    # --- one small method per question ---
    def projects(self):
        return [p for org in self.get("/organisations/")
                for p in self.get(f"/organisations/{org['id']}/projects/")]

    def environments(self, project_id):
        return self.get(f"/projects/{project_id}/environments/")

    def flags(self, project_id, environment_id=None):
        params = {"environment": environment_id} if environment_id else {}
        return self.get(f"/projects/{project_id}/features/", page_size=999, **params)

    def segment_overrides(self, environment_id, flag_id):
        return self.get("/features/feature-segments/", environment=environment_id, feature=flag_id)
