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

    # --- writing (formats from Flagsmith's "set up with a coding agent" guide) ---
    def post(self, path, body):
        response = requests.post(f"{self.api}{path}", headers=self.headers, json=body, timeout=10)
        if not response.ok:
            raise SystemExit(f"❌ Flagsmith said no ({response.status_code}) to {path}: {response.text[:300]}")
        return response.json()

    def create_ab_flag(self, project_id, name, variation):
        flag = self.post(f"/projects/{project_id}/features/", {
            "name": name, "type": "MULTIVARIATE", "initial_value": "control", "default_enabled": True})
        option = self.post(f"/projects/{project_id}/features/{flag['id']}/mv-options/", {
            "feature": flag["id"], "type": "unicode", "string_value": variation,
            "key": variation, "default_percentage_allocation": 0})      # every variation needs a key!
        return flag, option

    def find_or_create_metric(self, env_key, event):
        for metric in self.get(f"/environments/{env_key}/experiment-metrics/"):
            if (metric.get("definition") or {}).get("event") == event:
                return metric                                          # reuse an existing one
        return self.post(f"/environments/{env_key}/experiment-metrics/", {
            "name": event, "aggregation": "occurrence", "direction": "up",
            "definition": {"version": 1, "event": event}})

    def create_and_start_experiment(self, env_key, flag, option, metric, hypothesis):
        experiment = self.post(f"/environments/{env_key}/experiments/", {
            "feature": flag["id"], "name": f"{flag['name']} test", "hypothesis": hypothesis,
            "metrics": [{"metric": metric["id"], "expected_direction": "increase"}],
            "experiment_rollout": {
                "enabled": True, "rollout_percentage": 100,
                "feature_state_value": {"type": "string", "value": "control"},
                "multivariate_feature_state_values": [
                    {"multivariate_feature_option": option["id"], "percentage_allocation": 50}]}})
        self.post(f"/environments/{env_key}/experiments/{experiment['id']}/start/", {})
        return experiment

    # --- results & cleanup ---
    def experiment_for_flag(self, env_key, flag_id):
        for exp in self.get(f"/environments/{env_key}/experiments/"):
            feature = exp.get("feature")
            if (feature.get("id") if isinstance(feature, dict) else feature) == flag_id:
                return exp
        return None

    def results(self, env_key, exp_id):
        """Ask Flagsmith to recompute (allowed every 5 min), then read the latest results."""
        requests.post(f"{self.api}/environments/{env_key}/experiments/{exp_id}/results/refresh/",
                      headers=self.headers, timeout=10)            # may be refused if too soon: fine
        data = requests.get(f"{self.api}/environments/{env_key}/experiments/{exp_id}/results/",
                            headers=self.headers, timeout=10).json()
        return data.get("results")

    def complete_experiment(self, env_key, exp_id):
        return self.post(f"/environments/{env_key}/experiments/{exp_id}/complete/", {})

    def delete_flag(self, project_id, flag_id):
        response = requests.delete(f"{self.api}/projects/{project_id}/features/{flag_id}/",
                                   headers=self.headers, timeout=10)
        if not response.ok:
            raise SystemExit(f"❌ Flagsmith refused to delete the flag ({response.status_code}): {response.text[:300]}")

    def find_flag(self, project_id, env_id, name):
        for flag in self.flags(project_id, env_id):
            if flag["name"] == name:
                return flag
        raise SystemExit(f"❌ No flag called '{name}' in this project.")
