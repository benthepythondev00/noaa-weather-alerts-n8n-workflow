#!/usr/bin/env python3
"""Offline tests for the n8n workflow, GitHub Action runner and published bundle."""
from __future__ import annotations

import csv
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORKFLOW_PATH = ROOT / "workflows" / "noaa-weather-alerts-monitor.json"
ACTOR_URL = "https://apify.com/benthepythondev/noaa-weather-alerts-intelligence"
RUNNER_PATH = ROOT / "scripts" / "run_noaa_alerts.py"
PROHIBITED = (
    "github.io", "stripe.com", "gumroad.com", "rapidapi.com",
    "paypal.com", "lemonsqueezy", "apify_api_", "listingrail",
)


def load_runner():
    spec = importlib.util.spec_from_file_location("run_noaa_alerts", RUNNER_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module


class WorkflowBundleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = json.loads(WORKFLOW_PATH.read_text(encoding="utf-8"))
        cls.nodes = {node["name"]: node for node in cls.workflow["nodes"]}
        cls.runner = load_runner()

    def test_workflow_shape(self):
        self.assertEqual(self.workflow["name"], "Send NOAA severe weather alerts to Slack and Sheets")
        self.assertFalse(self.workflow["active"])
        self.assertEqual(self.workflow["settings"]["executionOrder"], "v1")
        expected = {
            "Every 30 minutes",
            "Set watch settings",
            "Run NOAA Weather Alerts Intelligence",
            "Filter new alerts and build digest",
            "Send Slack digest",
            "Split alert rows",
            "Append to Google Sheets",
        }
        self.assertTrue(expected.issubset(self.nodes))
        self.assertEqual(self.workflow["connections"]["Every 30 minutes"]["main"][0][0]["node"], "Set watch settings")
        self.assertEqual(self.workflow["connections"]["Set watch settings"]["main"][0][0]["node"], "Run NOAA Weather Alerts Intelligence")
        self.assertEqual(
            self.workflow["connections"]["Run NOAA Weather Alerts Intelligence"]["main"][0][0]["node"],
            "Filter new alerts and build digest",
        )
        targets = [row["node"] for row in self.workflow["connections"]["Filter new alerts and build digest"]["main"][0]]
        self.assertEqual(targets, ["Send Slack digest", "Split alert rows"])
        self.assertEqual(
            self.workflow["connections"]["Split alert rows"]["main"][0][0]["node"],
            "Append to Google Sheets",
        )
        schedule = self.nodes["Every 30 minutes"]["parameters"]["rule"]["interval"][0]
        self.assertEqual(schedule["field"], "minutes")
        self.assertEqual(schedule["minutesInterval"], 30)

    def test_notes_and_no_embedded_credentials(self):
        notes = [node for node in self.workflow["nodes"] if node["type"] == "n8n-nodes-base.stickyNote"]
        self.assertGreaterEqual(len(notes), 4)
        all_text = json.dumps(self.workflow)
        self.assertIn(ACTOR_URL, all_text)
        self.assertNotIn('"credentials"', all_text)
        self.assertNotIn("apify_api_", all_text)
        self.assertIn("Authorization: Bearer YOUR_APIFY_TOKEN", all_text)
        for node in self.workflow["nodes"]:
            self.assertIn("position", node)
            self.assertIn("typeVersion", node)

    def test_set_node_matches_actor_inputs(self):
        assignments = {
            row["name"]: row
            for row in self.nodes["Set watch settings"]["parameters"]["assignments"]["assignments"]
        }
        expected = {
            "severity": "string",
            "urgency": "string",
            "certainty": "string",
            "eventType": "string",
            "state": "string",
            "point": "string",
            "zone": "string",
            "region": "string",
            "activeOnly": "boolean",
            "status": "string",
            "messageType": "string",
            "maxResults": "number",
            "includeRiskScore": "boolean",
            "minRiskScore": "number",
            "dedupeHours": "number",
            "slackWebhookUrl": "string",
        }
        for name, value_type in expected.items():
            self.assertIn(name, assignments)
            self.assertEqual(assignments[name]["type"], value_type)
        self.assertEqual(assignments["severity"]["value"], "Extreme,Severe")
        self.assertEqual(assignments["minRiskScore"]["value"], 50)
        self.assertEqual(assignments["dedupeHours"]["value"], 24)

    def test_http_node_maps_inputs_to_actor(self):
        params = self.nodes["Run NOAA Weather Alerts Intelligence"]["parameters"]
        self.assertEqual(
            params["url"],
            "https://api.apify.com/v2/acts/benthepythondev~noaa-weather-alerts-intelligence/run-sync-get-dataset-items",
        )
        self.assertEqual(params["method"], "POST")
        self.assertEqual(params["authentication"], "genericCredentialType")
        self.assertEqual(params["genericAuthType"], "httpHeaderAuth")
        body = params["body"]
        self.assertTrue(body.startswith("={{ JSON.stringify("))
        for field in (
            "severity", "urgency", "certainty", "eventType", "state",
            "activeOnly", "status", "messageType", "maxResults",
            "includeRiskScore", "point", "zone", "region",
        ):
            self.assertIn(field, body)

    def test_code_node_harness(self):
        proc = subprocess.run(
            ["node", str(ROOT / "tests" / "workflow_code_harness.mjs")],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr or proc.stdout)
        self.assertIn("all checks passed", proc.stdout)

    def test_runner_build_input(self):
        payload = self.runner.build_input(
            severity="severe, extreme",
            urgency="immediate, expected",
            certainty="likely, observed",
            event_type="Tornado Warning, Flash Flood Warning",
            state="tx, ok",
            point="39.7456,-97.0892",
            zone="caz006",
            region="gl",
            active_only=True,
            status="actual",
            message_type="alert, update",
            max_results=15,
            include_risk_score=True,
        )
        self.assertEqual(
            payload,
            {
                "severity": ["Severe", "Extreme"],
                "urgency": ["Immediate", "Expected"],
                "certainty": ["Likely", "Observed"],
                "eventType": ["Tornado Warning", "Flash Flood Warning"],
                "state": ["TX", "OK"],
                "activeOnly": True,
                "status": ["actual"],
                "messageType": ["alert", "update"],
                "maxResults": 15,
                "includeRiskScore": True,
                "point": "39.7456,-97.0892",
                "zone": "CAZ006",
                "region": "GL",
            },
        )
        defaults = self.runner.build_input()
        self.assertEqual(
            defaults,
            {
                "severity": ["Extreme", "Severe"],
                "urgency": [],
                "certainty": [],
                "eventType": [],
                "state": [],
                "activeOnly": True,
                "status": ["actual"],
                "messageType": ["alert"],
                "maxResults": 25,
                "includeRiskScore": True,
            },
        )
        self.assertNotIn("point", defaults)
        self.assertNotIn("zone", defaults)
        self.assertNotIn("region", defaults)
        inactive = self.runner.build_input(active_only=False, include_risk_score=False)
        self.assertFalse(inactive["activeOnly"])
        self.assertFalse(inactive["includeRiskScore"])
        for bad in (
            {"severity": "Catastrophic"},
            {"event_type": ",".join(f"Event {i}" for i in range(11))},
            {"urgency": "Now"},
            {"certainty": "Sure"},
            {"event_type": "x" * 101},
            {"state": "TEX"},
            {"state": "T1"},
            {"point": "-97.0892,39.7456"},
            {"point": "39.7456,-97"},
            {"point": "91.0,0.0"},
            {"zone": "CA Z006"},
            {"region": "XX"},
            {"max_results": 0},
            {"max_results": 1001},
            {"max_results": "abc"},
        ):
            with self.assertRaises(ValueError):
                self.runner.build_input(**bad)
        for bad_hours in (0, 721, "abc"):
            with self.assertRaises(ValueError):
                self.runner.parse_dedupe_hours(bad_hours)

    def test_runner_parse_filters_and_sorting(self):
        raw = json.loads((ROOT / "examples" / "raw-run.json").read_text(encoding="utf-8"))
        rows = self.runner.parse_rows(raw, severity="Extreme,Severe", min_risk_score=50)
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[0]["event"], "High Wind Warning")
        self.assertEqual(rows[0]["risk_score"], 84)
        self.assertEqual(rows[0]["risk_level"], "High")
        self.assertEqual(rows[0]["area_description"], "Madison River Valley")
        self.assertEqual(rows[0]["source"], "noaa-weather-alerts-intelligence")
        self.assertEqual(rows[0]["alert_key"], rows[0]["alert_id"])
        self.assertEqual(rows[0]["affected_zones"], "https://api.weather.gov/zones/forecast/MTZ325")
        self.assertEqual(rows[0]["risk_level"], "High")
        self.assertEqual(len(self.runner.parse_rows(raw, min_risk_score=80)), 1)
        self.assertEqual(self.runner.parse_rows(raw, min_risk_score=90), [])
        self.assertEqual(self.runner.parse_rows(raw, severity="Minor"), [])
        future = self.runner.parse_rows(raw, urgency="Future")
        self.assertEqual(len(future), 4)
        self.assertTrue(all(row["urgency"] == "Future" for row in future))
        self.assertEqual(len(self.runner.parse_rows(raw, event_type="High Wind Warning")), 1)
        likely = self.runner.parse_rows(raw, certainty="Likely")
        self.assertEqual(len(likely), 1)
        self.assertEqual(likely[0]["event"], "High Wind Warning")
        wrapped = self.runner.parse_rows({"data": [raw[0], {"status": "no_results"}, {"alert_id": ""}]})
        self.assertEqual(len(wrapped), 1)
        fallback = self.runner.parse_rows([{**raw[0], "alert_id": ""}])
        expected_prefix = f"{raw[0]['event']}:{raw[0]['area_description']}:"
        self.assertTrue(fallback[0]["alert_key"].startswith(expected_prefix))
        duplicate = self.runner.parse_rows([
            {**raw[0], "risk_score": 60},
            {**raw[0], "risk_score": 84},
        ])
        self.assertEqual(len(duplicate), 1)
        self.assertEqual(duplicate[0]["risk_score"], 84)
        self.assertEqual(self.runner.parse_rows([]), [])
        self.assertEqual(self.runner.parse_rows(None), [])

    def test_runner_apply_seen(self):
        alerts = [
            {"alert_key": "A", "risk_score": 84},
            {"alert_key": "B", "risk_score": 66},
        ]
        fresh, state = self.runner.apply_seen(alerts, {}, dedupe_hours=24, only_new=True, now=1000.0)
        self.assertEqual([row["alert_key"] for row in fresh], ["A", "B"])
        self.assertEqual(state["A"], {"seen_at": 1000.0, "risk_score": 84})
        fresh2, state2 = self.runner.apply_seen(alerts, state, dedupe_hours=24, only_new=True, now=2000.0)
        self.assertEqual(fresh2, [])
        escalated, state3 = self.runner.apply_seen(
            [{"alert_key": "A", "risk_score": 89}], state, dedupe_hours=24, only_new=True, now=2000.0
        )
        self.assertEqual([row["alert_key"] for row in escalated], ["A"])
        self.assertEqual(state3["A"]["risk_score"], 89)
        small_rise, _ = self.runner.apply_seen(
            [{"alert_key": "A", "risk_score": 88}], state, dedupe_hours=24, only_new=True, now=2000.0
        )
        self.assertEqual(small_rise, [])
        old_state = {"A": {"seen_at": 1000.0 - 25 * 3600, "risk_score": 84}}
        refreshed, pruned = self.runner.apply_seen(alerts, old_state, dedupe_hours=24, only_new=True, now=1000.0)
        self.assertEqual(len(refreshed), 2)
        self.assertEqual(pruned["A"]["seen_at"], 1000.0)
        legacy, _ = self.runner.apply_seen(
            [{"alert_key": "A", "risk_score": 84}], {"A": 1000.0}, dedupe_hours=24, only_new=True, now=1000.0
        )
        self.assertEqual(len(legacy), 1)
        same, unchanged = self.runner.apply_seen(alerts, {}, dedupe_hours=24, only_new=False, now=1000.0)
        self.assertEqual(len(same), 2)
        self.assertEqual(unchanged, {})

    def test_runner_format_digest(self):
        rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        alerts = self.runner.parse_rows(rows, severity="Extreme,Severe", min_risk_score=50)
        self.assertEqual(len(alerts), 5)
        digest = self.runner.format_digest(alerts)
        self.assertIn("NOAA weather alerts: 5 new alerts", digest)
        self.assertIn("[High | risk 84] High Wind Warning | Madison River Valley", digest)
        self.assertIn("Headline: High Wind Warning issued December 19", digest)
        self.assertIn("Severity: Severe | Urgency: Expected | Certainty: Likely", digest)
        self.assertIn("Action: People are urged to secure loose objects", digest)
        self.assertIn(ACTOR_URL, digest)
        self.assertIn("NOAA weather alerts: 1 new alert", self.runner.format_digest([alerts[0]]))
        self.assertIn("NOAA weather alerts: 0 new alerts", self.runner.format_digest([]))
        unscored = self.runner.parse_rows([{**rows[0], "risk_score": None}], min_risk_score=0)
        self.assertIn("[Severe] High Wind Warning", self.runner.format_digest(unscored))

    def test_cli_dry_run(self):
        proc = subprocess.run(
            [
                sys.executable, str(RUNNER_PATH), "--dry-run",
                "--severity", "Extreme, Severe",
                "--urgency", "Immediate, Expected",
                "--event-type", "Tornado Warning, High Wind Warning",
                "--state", "TX, OK",
                "--point", "39.7456,-97.0892",
                "--zone", "caz006",
                "--region", "GL",
                "--max-results", "10",
                "--min-risk-score", "60",
                "--dedupe-hours", "12",
            ],
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertEqual(data["input"]["severity"], ["Extreme", "Severe"])
        self.assertEqual(data["input"]["urgency"], ["Immediate", "Expected"])
        self.assertEqual(data["input"]["eventType"], ["Tornado Warning", "High Wind Warning"])
        self.assertEqual(data["input"]["state"], ["TX", "OK"])
        self.assertEqual(data["input"]["point"], "39.7456,-97.0892")
        self.assertEqual(data["input"]["zone"], "CAZ006")
        self.assertEqual(data["input"]["region"], "GL")
        self.assertEqual(data["input"]["maxResults"], 10)
        self.assertEqual(data["filters"]["minRiskScore"], 60)
        self.assertEqual(data["filters"]["dedupeHours"], 12)
        bad = subprocess.run(
            [sys.executable, str(RUNNER_PATH), "--dry-run", "--exclude-risk-score", "--min-risk-score", "50"],
            cwd=ROOT, text=True, capture_output=True, timeout=60,
        )
        self.assertEqual(bad.returncode, 2)
        self.assertIn("min_risk_score requires risk scores", bad.stderr)
        bad_state = subprocess.run(
            [sys.executable, str(RUNNER_PATH), "--dry-run", "--state", "TEXAS"],
            cwd=ROOT, text=True, capture_output=True, timeout=60,
        )
        self.assertEqual(bad_state.returncode, 2)

    def _serve(self, handler_cls):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server

    def test_cli_against_mock_apify_endpoint_with_state(self):
        captured = {}
        rows = json.loads((ROOT / "examples" / "raw-run.json").read_text(encoding="utf-8"))
        current = {"rows": rows}

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0"))
                captured["path"] = self.path
                captured["auth"] = self.headers.get("Authorization")
                captured["probe"] = self.headers.get("X-IE-Probe")
                captured["body"] = json.loads(self.rfile.read(length).decode("utf-8"))
                payload = json.dumps(current["rows"]).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                out_path = pathlib.Path(tmp) / "noaa-alerts.json"
                csv_path = pathlib.Path(tmp) / "noaa-alerts.csv"
                state_path = pathlib.Path(tmp) / "noaa-alerts-seen.json"
                gh_path = pathlib.Path(tmp) / "github-output.txt"
                env = {k: v for k, v in os.environ.items() if not k.startswith("NOAA_ALERTS_") and k != "APIFY_TOKEN"}
                args = [
                    sys.executable, str(RUNNER_PATH),
                    "--token", "test-token",
                    "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                    "--severity", "Extreme,Severe",
                    "--max-results", "5",
                    "--min-risk-score", "50",
                    "--only-new",
                    "--state-path", str(state_path),
                    "--output", str(out_path),
                    "--csv-output", str(csv_path),
                    "--github-output", str(gh_path),
                    "--probe",
                ]
                proc = subprocess.run(args, cwd=ROOT, text=True, capture_output=True, timeout=60, env=env)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(captured["auth"], "Bearer test-token")
                self.assertEqual(captured["probe"], "1")
                self.assertIn("timeout=300", captured["path"])
                self.assertIn("format=json", captured["path"])
                self.assertEqual(captured["body"]["severity"], ["Extreme", "Severe"])
                self.assertEqual(captured["body"]["maxResults"], 5)
                self.assertEqual(captured["body"]["status"], ["actual"])
                self.assertEqual(captured["body"]["messageType"], ["alert"])
                self.assertFalse(captured["body"]["activeOnly"] is False)
                written = json.loads(out_path.read_text(encoding="utf-8"))
                self.assertEqual(len(written), 5)
                self.assertEqual(written[0]["event"], "High Wind Warning")
                self.assertEqual(written[0]["risk_score"], 84)
                with csv_path.open(encoding="utf-8", newline="") as handle:
                    reader = csv.DictReader(handle)
                    csv_rows = list(reader)
                self.assertEqual(len(csv_rows), 5)
                self.assertEqual(reader.fieldnames, list(self.runner.CSV_FIELDS))
                self.assertEqual(csv_rows[0]["event"], "High Wind Warning")
                self.assertEqual(csv_rows[0]["risk_level"], "High")
                self.assertEqual(csv_rows[0]["alert_key"], written[0]["alert_key"])
                gh_text = gh_path.read_text(encoding="utf-8")
                self.assertIn("count=5", gh_text)
                self.assertIn("output_path=", gh_text)
                self.assertIn("csv_path=", gh_text)
                self.assertIn("NOAA_ALERTS_EOF", gh_text)
                state = json.loads(state_path.read_text(encoding="utf-8"))
                self.assertEqual(len(state), 5)
                self.assertEqual(state[written[0]["alert_key"]]["risk_score"], 84)
                # Second run with the same state file returns no new alerts.
                second = subprocess.run(args, cwd=ROOT, text=True, capture_output=True, timeout=60, env=env)
                self.assertEqual(second.returncode, 0, second.stderr)
                self.assertEqual(json.loads(out_path.read_text(encoding="utf-8")), [])
                self.assertIn("NOAA weather alerts: 0 new alerts", second.stdout)
                # A risk score rise of at least 5 alerts again for that alert only.
                escalated = [dict(row) for row in rows]
                escalated[0]["risk_score"] = 92
                current["rows"] = escalated
                third = subprocess.run(args, cwd=ROOT, text=True, capture_output=True, timeout=60, env=env)
                self.assertEqual(third.returncode, 0, third.stderr)
                third_rows = json.loads(out_path.read_text(encoding="utf-8"))
                self.assertEqual(len(third_rows), 1)
                self.assertEqual(third_rows[0]["risk_score"], 92)
                self.assertEqual(third_rows[0]["risk_level"], "Critical")
        finally:
            server.shutdown()
            server.server_close()

    def test_cli_reports_http_failure_and_preserves_state(self):
        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                payload = b'{"error":{"message":"actor failed"}}'
                self.send_response(500)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                pass

        server = self._serve(Handler)
        try:
            with tempfile.TemporaryDirectory() as tmp:
                state_path = pathlib.Path(tmp) / "noaa-alerts-seen.json"
                original = '{"keep": {"seen_at": 1, "risk_score": 84}}\n'
                state_path.write_text(original, encoding="utf-8")
                proc = subprocess.run(
                    [
                        sys.executable, str(RUNNER_PATH),
                        "--token", "test-token",
                        "--endpoint", f"http://127.0.0.1:{server.server_port}/run-sync-get-dataset-items",
                        "--only-new",
                        "--state-path", str(state_path),
                        "--output", str(pathlib.Path(tmp) / "out.json"),
                        "--csv-output", str(pathlib.Path(tmp) / "out.csv"),
                    ],
                    cwd=ROOT, text=True, capture_output=True, timeout=60,
                )
                self.assertEqual(proc.returncode, 1)
                self.assertIn("HTTP 500", proc.stderr)
                self.assertEqual(state_path.read_text(encoding="utf-8"), original)
                self.assertFalse((pathlib.Path(tmp) / "out.json").exists())
        finally:
            server.shutdown()
            server.server_close()

    def test_committed_real_run_and_snapshot(self):
        raw = json.loads((ROOT / "examples" / "raw-run.json").read_text(encoding="utf-8"))
        self.assertEqual(len(raw), 5)
        required_raw = {
            "alert_id", "event", "headline", "severity", "urgency", "certainty",
            "area_description", "sent", "effective", "onset", "expires", "sender",
            "web", "affected_zones", "ugc_codes", "risk_score", "instruction",
        }
        for row in raw:
            self.assertTrue(required_raw.issubset(row), required_raw - set(row))
            self.assertIn(row["severity"], ("Extreme", "Severe"))
            self.assertNotEqual(row.get("status"), "no_results")
        rows = json.loads((ROOT / "examples" / "real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 5)
        required = set(self.runner.CSV_FIELDS)
        for row in rows:
            self.assertTrue(required.issubset(row), required - set(row))
            self.assertEqual(row["source"], "noaa-weather-alerts-intelligence")
            self.assertNotEqual(row.get("status"), "no_results")
        self.assertEqual(rows[0]["event"], "High Wind Warning")
        self.assertEqual(rows[0]["risk_score"], 84)
        self.assertEqual(rows[0]["risk_level"], "High")
        self.assertEqual({row["risk_score"] for row in rows[1:]}, {66})
        input_data = json.loads((ROOT / "examples" / "input-real-run.json").read_text(encoding="utf-8"))
        self.assertEqual(
            input_data,
            {
                "severity": ["Extreme", "Severe"],
                "urgency": [],
                "certainty": [],
                "eventType": [],
                "state": [],
                "activeOnly": True,
                "status": ["actual"],
                "messageType": ["alert"],
                "maxResults": 5,
                "includeRiskScore": True,
            },
        )
        snapshot = json.loads((ROOT / "data" / "actor.json").read_text(encoding="utf-8"))
        self.assertEqual(snapshot["actor"], "benthepythondev/noaa-weather-alerts-intelligence")
        self.assertEqual(snapshot["actor_id"], "uB0D9QP2buob9KIaV")
        self.assertEqual(snapshot["store_url"], ACTOR_URL)
        self.assertEqual(snapshot["pricing_model"], "PAY_PER_EVENT")
        prices = {event["event"]: event["price_usd"] for event in snapshot["pricing_events"]}
        self.assertEqual(prices["apify-actor-start"], 0.00005)
        self.assertEqual(prices["apify-default-dataset-item"], 0.02)
        tiers = {event["event"]: event["tiers_usd"] for event in snapshot["pricing_events"]}
        self.assertEqual(tiers["apify-default-dataset-item"]["FREE"], 0.02)
        self.assertEqual(tiers["apify-default-dataset-item"]["BRONZE"], 0.018)
        self.assertEqual(tiers["apify-default-dataset-item"]["SILVER"], 0.017)
        self.assertEqual(tiers["apify-default-dataset-item"]["GOLD"], 0.016)

    def test_docs_and_metadata(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("n8n", readme)
        self.assertIn(ACTOR_URL, readme)
        self.assertIn("Import from File", readme)
        self.assertIn("Authorization: Bearer", readme)
        self.assertIn("GitHub Action", readme)
        self.assertIn("FAQ", readme)
        self.assertIn("not affiliated with or endorsed by NOAA", readme)
        self.assertNotIn("OPENAI_API_KEY", readme)
        self.assertNotIn("ANTHROPIC_API_KEY", readme)
        llms = (ROOT / "llms.txt").read_text(encoding="utf-8")
        self.assertIn("n8n", llms)
        self.assertIn(ACTOR_URL, llms)
        action = (ROOT / "action.yml").read_text(encoding="utf-8")
        for needle in (
            "using: composite", "apify_token", "github.action_path",
            "output_path", "csv_path", "min_risk_score", "cloud-lightning",
        ):
            self.assertIn(needle, action)
        listing = (ROOT / "docs" / "listing-research.md").read_text(encoding="utf-8")
        for heading in (
            "# Listing research:", "## Search terms", "## Rivals", "## Applied",
            "## Feature baseline", "## AI search", "## Rank after live",
        ):
            self.assertIn(heading, listing)
        launch = (ROOT / "docs" / "launch-plan.md").read_text(encoding="utf-8")
        for heading in ("# Launch week:", "## Day 1", "## Day 2-3", "## Day 4-7", "## Measure"):
            self.assertIn(heading, launch)
        for path in ROOT.rglob("*"):
            if not path.is_file() or ".git" in path.parts or "tests" in path.parts:
                continue
            if "__pycache__" in path.parts:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for bad in PROHIBITED:
                self.assertNotIn(bad, text.lower(), f"{bad} in {path.relative_to(ROOT)}")
            if path.suffix != ".json":
                self.assertNotIn("\u2014", text, f"em dash in {path.relative_to(ROOT)}")
                self.assertNotIn("\u2013", text, f"en dash in {path.relative_to(ROOT)}")


if __name__ == "__main__":
    unittest.main()
