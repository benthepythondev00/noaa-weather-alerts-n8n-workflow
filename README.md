# NOAA Weather Alerts Monitor: n8n Workflow and GitHub Action

An importable **n8n workflow** and matching **GitHub Action** that run the [NOAA Weather Alerts Intelligence](https://apify.com/benthepythondev/noaa-weather-alerts-intelligence) Apify Actor on a schedule, keep unseen National Weather Service alerts for 24 hours, filter by severity, urgency, certainty, event type, state, point, zone, region and minimum risk score, send a digest to Slack and append flat rows to Google Sheets. It is built for emergency management and safety teams, insurers, logistics and construction coordinators, agriculture and event operators, and analysts watching tornado, hurricane, flood, winter storm, high wind and heat alerts.

The workflow calls the Apify Actor with one API token. It needs no NOAA API key, no login, no cookie, no LLM provider key and no database. If no alert is new, the Code node returns no items and the Slack and Sheets nodes are skipped.

## What is in this repository

- `workflows/noaa-weather-alerts-monitor.json`: importable n8n workflow with sticky notes, a Set node for every watch setting, an HTTP Request to the Actor run-sync endpoint, a Code node with severity, urgency, certainty, event type and minimum risk score filters, 24-hour alert-key dedupe with escalation re-alerts, flat alert rows, a digest builder, a Slack digest node and a Google Sheets append node.
- `action.yml` and `scripts/run_noaa_alerts.py`: composite GitHub Action and standard-library Python CLI that run the same Actor, filter and dedupe rows, write a JSON array, a flat CSV and a plain-text digest.
- `examples/raw-run.json`: five raw rows returned by the Actor logic against NOAA on 19 December 2026 for Extreme and Severe alerts, maxResults 5.
- `examples/real-run.json`: the five normalized alert rows written from that run, led by `High Wind Warning` in Madison River Valley with risk score 84.
- `examples/input-real-run.json`: the input used for that run.
- `data/actor.json`: snapshot of the public Apify Store metadata and current pricing, checked by `scripts/generate_snapshot.py --check`.
- `tests/`: offline tests for the workflow JSON, the Code node logic, the runner CLI, the mock Apify endpoint, the real-run fixtures and the published bundle.
- `docs/listing-research.md` and `docs/launch-plan.md`: listing research and launch notes.

## Quick start in n8n

1. Create an n8n **HTTP Request** credential of type **Header Auth**. Set the header name to `Authorization` and the value to `Bearer YOUR_APIFY_TOKEN` (the full header looks like `Authorization: Bearer YOUR_APIFY_TOKEN`). Never paste a token into the workflow JSON.
2. In n8n, create a new workflow, choose **Import from File** and select `workflows/noaa-weather-alerts-monitor.json`.
3. Open **Set watch settings** and edit the values. The defaults watch Extreme and Severe alerts, request up to 25 alerts, keep risk scores at or above 50 and leave a Slack webhook placeholder.
4. Select your Header Auth credential on **Run NOAA Weather Alerts Intelligence**.
5. Replace the Slack webhook URL in **Set watch settings** and the Google Sheet ID on **Append to Google Sheets**. Disable either destination node if you only need one.
6. Click **Execute workflow** once to confirm rows, then activate the **Every 30 minutes** schedule.

If no alerts are returned, or every alert key was seen in the last 24 hours without a risk score rise of 5 points or more, the Code node returns no items and the Slack and Sheets nodes are skipped.

## Watch settings

| Setting | Default | What it does |
|---|---|---|
| `severity` | `Extreme,Severe` | Comma-separated severities sent to the Actor and checked in the Code node: `Extreme`, `Severe`, `Moderate`, `Minor`. Empty keeps all. |
| `urgency` | empty | Comma-separated urgencies: `Immediate`, `Expected`, `Future`. Empty keeps all. |
| `certainty` | empty | Comma-separated certainties: `Observed`, `Likely`, `Possible`, `Unlikely`. Empty keeps all. |
| `eventType` | empty | Comma-separated exact NWS events, for example `Tornado Warning, Flood Warning`. Empty keeps all events. |
| `state` | empty | Comma-separated two-letter US state codes, for example `TX, OK, KS`. Empty keeps all states. |
| `point` | empty | Optional `latitude,longitude` point, for example `39.7456,-97.0892`. |
| `zone` | empty | Optional NOAA zone ID, for example `CAZ006`. |
| `region` | empty | Optional NOAA region code: `AL`, `AT`, `GL`, `GM`, `PA` or `PI`. Empty keeps all regions. |
| `activeOnly` | `true` | Send only currently active alerts to the Actor. |
| `status` | `actual` | Comma-separated CAP status values: `actual`, `exercise`, `test`. Empty keeps all. |
| `messageType` | `alert` | Comma-separated CAP message types: `alert`, `update`, `cancel`. Empty keeps all. |
| `maxResults` | `25` | Maximum alert rows the Actor returns, 1 to 1000. This is also the per-run result cap for billing. |
| `includeRiskScore` | `true` | Keep the 0 to 100 risk score field. Disable only if you do not sort or filter on score. |
| `minRiskScore` | `50` | Keep only alerts at or above this score. `0` keeps all. `70` keeps High and Critical alerts. |
| `dedupeHours` | `24` | Hours a seen alert key stays in n8n workflow static data before it may alert again. |
| `slackWebhookUrl` | placeholder | Slack incoming webhook used by **Send Slack digest**. |

The workflow sends `severity`, `urgency`, `certainty`, `eventType`, `state`, `activeOnly`, `status`, `messageType`, `maxResults`, `includeRiskScore` and, when set, `point`, `zone` and `region` to the Actor input schema. The Code node repeats the severity, urgency, certainty, event type and minimum risk score filters after the Actor saves rows, so an empty or stale Actor response cannot produce an old alert.

## Output fields

The workflow and CLI turn each Actor alert row into one flat record with 29 fields for JSON and Google Sheets. The CSV keeps 26 of them (it omits the long `description`, `geometry_type` and `coordinates` values).

| Field | Example from `examples/real-run.json` |
|---|---|
| `alert_key` | `urn:oid:2.49.0.1.840.0.c8836fbeb943832bb424cdd4c2736c8b8079730a.001.1` |
| `alert_id` | `urn:oid:2.49.0.1.840.0.c8836fbeb943832bb424cdd4c2736c8b8079730a.001.1` |
| `event` | `High Wind Warning` |
| `headline` | `High Wind Warning issued December 19 at 12:47AM MST until December 21 at 11:00AM MST by NWS Great Falls MT` |
| `severity` | `Severe` |
| `urgency` | `Expected` |
| `certainty` | `Likely` |
| `risk_score` | `84` |
| `risk_level` | `High` |
| `status` | `Actual` |
| `message_type` | `Alert` |
| `category` | `Met` |
| `area_description` | `Madison River Valley` |
| `affected_zones` | `https://api.weather.gov/zones/forecast/MTZ325` |
| `same_codes` | `030057` |
| `ugc_codes` | `MTZ325` |
| `sender` | `NWS Great Falls MT` |
| `web` | `http://www.weather.gov` |
| `sent` | `2026-12-19T00:47:00-07:00` |
| `effective` | `2026-12-19T00:47:00-07:00` |
| `onset` | `2026-12-19T11:00:00-07:00` |
| `expires` | `2026-12-19T16:15:00-07:00` |
| `ends` | `2026-12-21T11:00:00-07:00` |
| `instruction` | `People are urged to secure loose objects that could be blown around or damaged by the wind.` |
| `response` | `Prepare` |
| `source` | `noaa-weather-alerts-intelligence` |

Additional JSON fields are `description`, `geometry_type` and `coordinates`. `risk_level` maps the 0 to 100 score to `Critical` (85 and up), `High` (70 to 84), `Elevated` (50 to 69), `Low` (below 50) or `Unknown` when the Actor was asked to skip scoring.

## Deduplication and escalation

Each row gets an `alert_key` from `alert_id`, with an `event:area_description:effective:expires` fallback when the ID is missing. The n8n Code node keeps seen keys in workflow static data for `dedupeHours` (24 by default). The GitHub Action and CLI keep seen keys in `state_path` and prune entries older than `dedupe_hours`.

The same alert repeating on the next poll is suppressed. An alert that was seen before alerts again only when its `risk_score` rises by at least 5 points, which catches a severity jump or a shorter time to onset without paging twice for a routine NWS text update. This comes from a real complaint on the Home Assistant NWS Alerts integration, where repeated announcements were traced to NWS updates and failed polls (issues 149 and 150 in `finity69x2/nws_alerts`). A failed Apify request leaves the state file untouched, and the n8n workflow stops at the failed HTTP node instead of sending an empty digest.

## GitHub Action

```yaml
name: NOAA alerts
on:
  schedule:
    - cron: "*/30 * * * *"
  workflow_dispatch:

jobs:
  alerts:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/cache@v4
        with:
          path: noaa-alerts-seen.json
          key: noaa-alerts-seen
      - uses: benthepythondev00/noaa-weather-alerts-n8n-workflow@v1.0.0
        id: alerts
        with:
          apify_token: ${{ secrets.APIFY_TOKEN }}
          severity: Extreme,Severe
          min_risk_score: "50"
          only_new: "true"
      - run: echo "${{ steps.alerts.outputs.digest }}"
```

The Action inputs match the n8n settings, using snake_case names: `severity`, `urgency`, `certainty`, `event_type`, `state`, `point`, `zone`, `region`, `active_only`, `status`, `message_type`, `max_results`, `include_risk_score`, `min_risk_score`, `only_new`, `state_path`, `dedupe_hours`, `output_path` and `csv_path`. It exposes `count`, `digest`, `output_path` and `csv_path` outputs. The runner needs only Python 3.11 or newer with the standard library.

Run the CLI directly:

```bash
APIFY_TOKEN=YOUR_APIFY_TOKEN python3 scripts/run_noaa_alerts.py \
  --severity "Extreme,Severe" --state TX --min-risk-score 50 \
  --max-results 25 --only-new --output noaa-alerts.json --csv-output noaa-alerts.csv
```

## Cost and data source

The workflow reads alerts from NOAA's National Weather Service through the [NOAA Weather Alerts Intelligence Actor](https://apify.com/benthepythondev/noaa-weather-alerts-intelligence). The NWS API documentation says the data is "intended to be open data, free to use for any purpose" and that the service charges no fees, with reasonable rate limits in place; it asks clients to send a User-Agent with contact information. The Actor sends its own User-Agent, and the workflow needs only your Apify API token.

On 19 December 2026 the Actor used Apify pay-per-event pricing: `$0.00005` per run start and `$0.02` per saved alert on the Free plan (`$20` per 1,000), with lower plan tiers at `$0.018` (Bronze), `$0.017` (Silver) and `$0.016` (Gold). The Store page listed from `$16.00` per 1,000 results. An empty run charges only the start event. Check the [Actor page](https://apify.com/benthepythondev/noaa-weather-alerts-intelligence) for current rates and keep `maxResults` small. Weather alerts can change quickly; treat this output as a supplement to official emergency guidance from the National Weather Service.

## How it compares

Prices, users and ratings were read from each linked page on 19 December 2026.

| Option | Price | What it is | Workflow fit |
|---|---|---|---|
| This workflow and Action | MIT code; Actor `$0.00005` per start plus `$0.02` per alert row on Free | Importable n8n workflow and GitHub Action around the NOAA Weather Alerts Intelligence Actor with risk score sorting, 24-hour alert-key dedupe, escalation re-alerts, Slack digest, Google Sheets, JSON and CSV | Import one file or use one Action; no LLM or NOAA key |
| [lulzasaur/nws-weather-scraper](https://apify.com/lulzasaur/nws-weather-scraper) | from `$10.00` per 1,000 results (`$0.005` per result per its README); 25 total users, 2 monthly users; no ratings | NWS forecasts, alerts and observations by mode, with a single `state` string | No risk score, n8n workflow, GitHub Action, digest or dedupe |
| [martc03/noaa-weather-alerts](https://apify.com/martc03/noaa-weather-alerts) | from `$0.01` per 1,000 results; 5 total users, 2 monthly users; no ratings | Active NWS alerts filtered by states, a single severity, urgency and certainty, event types and a 500 default maxRecords | No risk score, n8n workflow or GitHub Action |
| [parseforge/noaa-weather-scraper](https://apify.com/parseforge/noaa-weather-scraper) | from `$6.00` per 1,000 results (`$0.0065` per result per its README); 4 total users, 0 monthly users; no ratings | Alerts, forecasts, observations and station metadata; Free plan preview returns up to 10 results | No risk score, n8n workflow or GitHub Action |
| [bennyj121/nws-alerts-action](https://github.com/bennyj121/nws-alerts-action) | Free MIT GitHub Action; 0 stars; last push 2026-09-02 | Fetches `api.weather.gov/alerts/active` with area, status, event and `since` change-detect; caps at 500 alerts | JSON report only; no risk score, n8n workflow, Slack or Sheets delivery, or alert-key dedupe with escalation |
| [n8n template 20237](https://n8n.io/workflows/20237-notify-you-of-hail-wind-and-weather-alerts-matched-to-past-customers-via-noaa-and-twilio/) | Free template; 7 views; created 2026-09-30 | Matches NOAA hail and wind reports plus NWS alerts to past customer addresses with the US Census geocoder and texts a summary via Twilio | Needs a Twilio number able to send US SMS; not a general NWS alert monitor; no risk score, Sheets, JSON or CSV |
| [finity69x2/nws_alerts](https://github.com/finity69x2/nws_alerts) | Free Home Assistant custom integration; 183 stars | NWS alert sensors for Home Assistant | Issues 149 and 150 report sensors going unavailable and repeated announcements during NWS 500 errors; Home Assistant only |
| [n8n template 6188](https://n8n.io/workflows/6188-ai-generated-weather-analysis-with-nws-alerts-radar-imagery-and-home-assistant/) | Free template; 5,084 views; created 2025-07-19 | AI weather analysis of NWS alerts and radar imagery with Home Assistant and OpenAI | Needs Home Assistant and an OpenAI account; does not send Sheets rows or a Slack digest |

## FAQ

**Is there an n8n workflow for NOAA weather alerts?**
Yes. This repository ships an importable n8n workflow and a GitHub Action that call the NOAA Weather Alerts Intelligence Apify Actor, filter alerts and deliver a digest to Slack and rows to Google Sheets. It needs no LLM or NOAA API key.

**How do I monitor new NWS weather alerts in n8n?**
Import `workflows/noaa-weather-alerts-monitor.json`, attach an Apify Header Auth credential, set your state or point in **Set watch settings**, and activate the **Every 30 minutes** schedule. The Code node keeps seen alert IDs for 24 hours and returns no items when nothing is new.

**Does the NOAA Weather Alerts Intelligence Actor need an API key?**
No. The Actor reads the public National Weather Service API at `api.weather.gov` with no key, login or cookie. The workflow needs only your Apify API token, which Apify bills for the Actor runs.

**How do I get Slack alerts for Extreme or Severe weather warnings?**
Set `severity` to `Extreme,Severe` in **Set watch settings** (the default). Add your Slack incoming webhook URL and disable the Google Sheets node if you only need Slack. The Code node checks the severity list again before sending.

**How much does a run cost?**
On 19 December 2026 the Free plan price was `$0.00005` per run start and `$0.02` per saved alert (`$20` per 1,000), with lower plan tiers at `$0.018` (Bronze), `$0.017` (Silver) and `$0.016` (Gold). The Store page listed from `$16.00` per 1,000 results. The `maxResults` setting caps how many rows the Actor saves. Check the [Actor page](https://apify.com/benthepythondev/noaa-weather-alerts-intelligence) for current pricing.

**How does the workflow avoid duplicate alerts and still catch escalations?**
Each row gets an `alert_key` from `alert_id`, with an `event:area_description:effective:expires` fallback. Seen keys stay in n8n workflow static data for `dedupeHours` (24 by default). A seen key alerts again only when its `risk_score` rises by at least 5 points. The GitHub Action and CLI do the same with `state_path` and `dedupe_hours`.

**Can I watch one state, a latitude and longitude point, or a NOAA zone?**
Yes. Set `state` to one or more two-letter codes such as `TX, OK, KS`, or set `point` to `latitude,longitude` such as `39.7456,-97.0892`, or set `zone` to a NOAA zone ID such as `CAZ006`, or set `region` to `AL`, `AT`, `GL`, `GM`, `PA` or `PI`.

**What does a risk score of 84 mean?**
The Actor builds a 0 to 100 score from severity, event type, urgency and time to onset. The workflow groups scores into `Critical` (85 and up), `High` (70 to 84), `Elevated` (50 to 69) and `Low` (below 50). `minRiskScore` filters the rows and the digest sorts the highest score first.

**Can I run NOAA weather alert monitoring from GitHub Actions without n8n?**
Yes. Use `benthepythondev00/noaa-weather-alerts-n8n-workflow@v1.0.0` with your `APIFY_TOKEN` secret. The Action writes JSON and CSV files and exposes `count`, `digest`, `output_path` and `csv_path` outputs.

**What happens when NOAA returns no alerts or every alert was already seen?**
The n8n Code node returns no items, so Slack and Google Sheets are skipped. The GitHub Action and CLI write an empty JSON array, a CSV header row and a digest saying `NOAA weather alerts: 0 new alerts`, with exit code 0. A failed Actor request exits with code 1 and leaves the state file unchanged.

**How is this different from calling the Actor API or MCP directly?**
The [NOAA Weather Alerts Intelligence Actor](https://apify.com/benthepythondev/noaa-weather-alerts-intelligence) runs the extraction and can be called via API or [Apify MCP](https://mcp.apify.com/?tools=benthepythondev/noaa-weather-alerts-intelligence). This repository packages that Actor for scheduled automation in n8n and GitHub Actions with risk score sorting, alert-key dedupe with escalation re-alerts, Slack and Google Sheets delivery, and JSON and CSV files.

## Attribution

Powered by NOAA Weather Alerts Intelligence on Apify: https://apify.com/benthepythondev/noaa-weather-alerts-intelligence

NOAA Weather Alerts Intelligence API and MCP: https://mcp.apify.com/?tools=benthepythondev/noaa-weather-alerts-intelligence

This project is not affiliated with or endorsed by NOAA or the National Weather Service.
