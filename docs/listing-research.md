# Listing research: NOAA Weather Alerts Monitor with n8n, Slack, Google Sheets and a GitHub Action (github)

Date: 2026-12-19
Store: github

## Search terms

- `noaa weather alerts n8n`: rank before: not found of 0 (GitHub repository search 2026-12-19; n8n template search `noaa` returned 3 workflows and `weather alerts` returned 11)
- `nws alerts n8n`: rank before: not found of 0 (GitHub repository search 2026-12-19; n8n template search `nws` returned 1 workflow)
- `noaa alerts github action`: rank before: not found of 4 (GitHub repository search 2026-12-19)
- `noaa weather alerts workflow`: rank before: not found of 0 (GitHub repository search 2026-12-19)
- `noaa weather alerts`: rank before: not found of 160 (GitHub repository search 2026-12-19)
- Apify Store search for `noaa weather alerts`: our Actor `benthepythondev/noaa-weather-alerts-intelligence` rank before: #89 of 100 (Apify Store API search 2026-12-19); `severe weather alerts`: #79 of 100; `weather alerts`, `nws alerts`, `noaa` and `weather risk`: not found of 100
- `noaa weather alerts n8n workflow`: target repository `benthepythondev00/noaa-weather-alerts-n8n-workflow` was free on 2026-12-19 (`gh api repos/benthepythondev00/noaa-weather-alerts-n8n-workflow` answered 404)

## Rivals

- [lulzasaur/nws-weather-scraper](https://apify.com/lulzasaur/nws-weather-scraper): "NWS Weather Forecast Scraper"; from $10.00 per 1,000 results on Free ($0.005 per result per its README); 25 total users, 2 monthly users, no ratings; leads with forecast, alerts and observations modes by latitude and longitude plus a single state code. No risk score, n8n workflow, GitHub Action or cross-run dedupe.
- [martc03/noaa-weather-alerts](https://apify.com/martc03/noaa-weather-alerts): "NOAA Weather Alerts Scraper"; from $0.01 per 1,000 results; 5 total users, 2 monthly users, no ratings; leads with active alerts by states, single severity, urgency and certainty strings, event types and a 500 default maxRecords. No risk score, n8n workflow or GitHub Action.
- [parseforge/noaa-weather-scraper](https://apify.com/parseforge/noaa-weather-scraper): "NOAA Weather Scraper"; from $6.00 per 1,000 results on Free ($0.0065 per result per its README); 4 total users, 0 monthly users, no ratings; leads with four modes (alerts, forecast, observations, stations) and up to 1,000,000 records. Free plan preview is capped at 10 results; no risk score, n8n workflow or GitHub Action.
- [bennyj121/nws-alerts-action](https://github.com/bennyj121/nws-alerts-action): "NWS Active Alerts"; free MIT GitHub Action, 0 stars, last push 2026-09-02; leads with a GitHub Action that fetches `api.weather.gov/alerts/active` with area, status, event and `since` change-detect, capped at 500 alerts. JSON report only; no risk score, n8n workflow, Slack or Sheets delivery, or alert-key dedupe with escalation.
- [n8n template 20237](https://n8n.io/workflows/20237-notify-you-of-hail-wind-and-weather-alerts-matched-to-past-customers-via-noaa-and-twilio/): "Notify you of hail, wind, and weather alerts matched to past customers via NOAA and Twilio"; free template, 7 views, created 2026-09-30; leads with matched NOAA hail and wind reports plus NWS alerts for past customer addresses using the US Census geocoder and Twilio. Needs a Twilio number able to send US SMS; not a general NWS alert monitor; no risk score, Sheets, JSON or CSV.
- [finity69x2/nws_alerts](https://github.com/finity69x2/nws_alerts): NWS Alerts Home Assistant custom integration; 183 stars; leads with NWS alert sensors for Home Assistant dashboards and automations. Issues 149 and 150 report sensors going unavailable and repeated TTS announcements during NWS 500 errors and updates; Home Assistant only, not n8n or GitHub Actions.
- [n8n template 6188](https://n8n.io/workflows/6188-ai-generated-weather-analysis-with-nws-alerts-radar-imagery-and-home-assistant/): "AI-generated weather analysis with NWS alerts, radar imagery, and Home Assistant"; free template, 5,084 views, created 2025-07-19; leads with NWS alert and radar analysis through Home Assistant and OpenAI. Needs Home Assistant and an OpenAI account; no Slack digest or Google Sheets rows.

## Applied

- Title: `NOAA Weather Alerts Monitor: n8n Workflow and GitHub Action`
- Repository: `benthepythondev00/noaa-weather-alerts-n8n-workflow` with tag `v1.0.0` so the GitHub Action is usable as `uses: benthepythondev00/noaa-weather-alerts-n8n-workflow@v1.0.0`
- Headline: Importable n8n workflow and GitHub Action that run the NOAA Weather Alerts Intelligence Apify Actor on a schedule, keep unseen National Weather Service alerts for 24 hours, filter by severity, urgency, certainty, event type, state, point, zone, region and minimum risk score, send a digest to Slack and append flat rows to Google Sheets.
- Description: Leads with the concrete output (29 flat fields per alert including event, headline, severity, urgency, certainty, risk score, risk level, area, affected zones, timing, instruction, sender and source), both delivery paths (n8n and GitHub Action), 24-hour alert-key dedupe with escalation re-alerts, severity and minimum risk score filters, Slack digest, Google Sheets rows, JSON and CSV output, and dated Apify cost facts. The FAQ answers cost, dedupe, filters, credentials, empty runs, point and zone watches, and how the package differs from the Actor API and MCP.
- Why: The three NOAA Actors return alert rows but ship no n8n workflow, GitHub Action, risk score filter, cross-run alert-key dedupe with escalation or Slack plus Sheets delivery. The nearest n8n NOAA template (20237) matches hail and wind reports to past customers through Twilio and the US Census geocoder, needs an SMS-capable US number, and covers one business use case. The GitHub Action rival writes a JSON report only. The Home Assistant integration has open user complaints about repeated announcements and unavailable sensors during NWS errors. The target repository name was free on 2026-12-19.

## Feature baseline

- Active NWS alert fields (event, severity, urgency, certainty, headline, description, instruction, area, timing, sender): baseline (4 of 4 rival pages that list alert fields, the three Actors, bennyj121 and template 20237); ours: yes, tested by `test_runner_parse_filters_and_sorting` and `test_committed_real_run_and_snapshot`
- State, point or zone filtering: baseline (the three Actors accept a state and two accept coordinates; bennyj121 accepts a two-letter area); ours: yes, tested by `test_runner_build_input` and `test_http_node_maps_inputs_to_actor`
- Event type filtering: baseline (martc03 eventTypes, bennyj121 event input, template 6188 NWS alerts); ours: yes, tested by `test_runner_build_input` and `test_code_node_harness`
- Severity, urgency or certainty filtering: baseline (martc03 and lulzasaur expose severity, urgency or status filters; parseforge and template 20237 filter severity); ours: yes, tested by `test_runner_parse_filters_and_sorting` and `test_code_node_harness`
- Runs without a NOAA API key: baseline (all three Actors and bennyj121 state no key); ours: yes, the Actor reads public `api.weather.gov`, checked by `test_docs_and_metadata` and `test_http_node_maps_inputs_to_actor`
- Scheduled execution: baseline (template 20237 runs every 30 minutes; bennyj121 runs from a GitHub Actions workflow; the Actors can be scheduled); ours: yes, tested by `test_workflow_shape` and the Action cron example in the README
- JSON output for automation: baseline (all three Actors return dataset rows; bennyj121 writes a JSON report); ours: yes, tested by `test_cli_against_mock_apify_endpoint_with_state` and `test_committed_real_run_and_snapshot`
- Alert-key dedupe with 5-point risk escalation re-alerts: differentiator (0 of 7 rivals; template 20237 suppresses repeat notifications with static data but has no risk score or escalation, bennyj121 has a time-window `since` filter, and nws_alerts issue 150 reports repeated announcements); ours: yes, tested by `test_code_node_harness` and `test_runner_apply_seen`
- Minimum risk score filter and descending risk sort: differentiator (0 of 7 rivals show a 0 to 100 risk score on their page; the Actor computes it); ours: yes, tested by `test_code_node_harness` and `test_runner_parse_filters_and_sorting`
- Slack digest and Google Sheets rows in one package: differentiator (0 of 7 rivals ship both; template 20237 uses Twilio SMS, template 6188 uses OpenAI summaries, Actors return datasets only); ours: yes, tested by `test_workflow_shape` and `test_runner_format_digest`
- GitHub Action with JSON, CSV and digest in the same package: differentiator (bennyj121 ships a JSON-only Action; 0 of 7 ship CSV and digest); ours: yes, tested by `test_cli_against_mock_apify_endpoint_with_state` and `test_docs_and_metadata`
- Forecast, observation and station modes: differentiator (lulzasaur and parseforge); ours: missing (alerts only)

## AI search (GEO/AEO)

- "Is there an n8n workflow for NOAA weather alerts?": answered by the README title, intro and FAQ "Is there an n8n workflow for NOAA weather alerts?"
- "How do I monitor new NWS weather alerts in n8n?": answered by the README "Quick start in n8n" steps and the workflow sticky note "Start here"
- "How do I get Slack alerts for Extreme or Severe weather warnings?": answered by the README "Watch settings" severity row and FAQ "How do I get Slack alerts for Extreme or Severe weather warnings?"
- "Does the NOAA Weather Alerts Intelligence Actor need an API key?": answered by the README FAQ and "Cost and data source" section
- "How much does the NOAA Weather Alerts Intelligence Actor cost per run?": answered by the README "Cost and data source" section with dated Free plan event prices and the Actor page link
- "Can I run NOAA weather alert monitoring from GitHub Actions without n8n?": answered by the README "GitHub Action" section, `action.yml` and FAQ
- "How does the workflow avoid duplicate NOAA weather alerts?": answered by the README "Deduplication and escalation" section and FAQ

## Rank after live

(day 7 and day 30 reads are appended here by the engine)
