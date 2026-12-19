import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const workflow = JSON.parse(
  fs.readFileSync(path.join(root, 'workflows', 'noaa-weather-alerts-monitor.json'), 'utf8')
);
const node = workflow.nodes.find((item) => item.name === 'Filter new alerts and build digest');
assert.ok(node, 'workflow must contain the Code node');
const code = node.parameters.jsCode;

const settings = {
  severity: 'Extreme,Severe',
  urgency: '',
  certainty: '',
  eventType: '',
  state: '',
  point: '',
  zone: '',
  region: '',
  activeOnly: true,
  status: 'actual',
  messageType: 'alert',
  maxResults: 25,
  includeRiskScore: true,
  minRiskScore: 50,
  dedupeHours: 24,
  slackWebhookUrl: 'https://hooks.slack.com/services/REPLACE/WITH/YOUR/WEBHOOK',
};

function runCode(input, staticData, config = settings) {
  const $input = { all: () => input.map((json) => ({ json })) };
  const $getWorkflowStaticData = (scope) => {
    assert.equal(scope, 'global');
    return staticData;
  };
  const $ = (name) => {
    assert.equal(name, 'Set watch settings');
    return { first: () => ({ json: config }) };
  };
  const fn = new Function('$input', '$getWorkflowStaticData', '$', code);
  return fn($input, $getWorkflowStaticData, $);
}

const baseAlert = {
  alert_id: 'urn:oid:test-1',
  event: 'High Wind Warning',
  headline: 'High Wind Warning issued December 19 at 12:47AM MST until December 21 at 11:00AM MST',
  description: 'Strong winds expected.',
  instruction: 'Secure loose objects.',
  response: 'Prepare',
  severity: 'Severe',
  urgency: 'Expected',
  certainty: 'Likely',
  status: 'Actual',
  message_type: 'Alert',
  category: 'Met',
  area_description: 'Madison River Valley',
  affected_zones: ['https://api.weather.gov/zones/forecast/MTZ008'],
  same_codes: ['030057'],
  ugc_codes: ['MTZ008'],
  sent: '2026-12-19T00:47:00-07:00',
  effective: '2026-12-19T00:47:00-07:00',
  onset: '2026-12-19T00:47:00-07:00',
  expires: '2026-12-19T16:15:00-07:00',
  ends: '2026-12-21T18:00:00-07:00',
  sender: 'NWS Great Falls MT',
  web: 'http://www.weather.gov',
  geometry_type: null,
  coordinates: null,
  risk_score: 84,
};
const secondAlert = {
  ...baseAlert,
  alert_id: 'urn:oid:test-2',
  event: 'Winter Storm Watch',
  headline: 'Winter Storm Watch issued December 18 at 11:53PM PST until December 21 at 4:00AM PST',
  instruction: 'Monitor the latest forecasts for updates on this situation.',
  urgency: 'Future',
  certainty: 'Possible',
  area_description: "Coeur d'Alene Area; Idaho Palouse",
  affected_zones: ['https://api.weather.gov/zones/forecast/IDZ002', 'https://api.weather.gov/zones/forecast/IDZ003'],
  same_codes: ['016055', '016009'],
  ugc_codes: ['IDZ002', 'IDZ003'],
  expires: '2026-12-19T13:00:00-08:00',
  risk_score: 66,
};

// First run: both alerts are new, sorted by risk score, flat fields and digest built.
const state = {};
let out = runCode([secondAlert, baseAlert], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 2);
assert.equal(out[0].json.subject, 'NOAA weather alert: 2 new alerts');
assert.equal(out[0].json.slackWebhookUrl, settings.slackWebhookUrl);
assert.equal(out[0].json.alerts[0].alert_id, 'urn:oid:test-1');
assert.equal(out[0].json.alerts[0].risk_score, 84);
assert.equal(out[0].json.alerts[0].risk_level, 'High');
assert.equal(out[0].json.alerts[0].source, 'noaa-weather-alerts-intelligence');
assert.equal(out[0].json.alerts[0].affected_zones, 'https://api.weather.gov/zones/forecast/MTZ008');
assert.equal(out[0].json.alerts[1].alert_id, 'urn:oid:test-2');
assert.equal(out[0].json.alerts[1].risk_level, 'Elevated');
assert.equal(out[0].json.alerts[1].ugc_codes, 'IDZ002; IDZ003');
assert.equal(out[0].json.alerts[0].geometry_type, '');
assert.equal(out[0].json.alerts[0].coordinates, '');
assert.ok(out[0].json.digest.includes('NOAA weather alerts: 2 new alerts'));
assert.ok(out[0].json.digest.includes('1. [High | risk 84] High Wind Warning | Madison River Valley'));
assert.ok(out[0].json.digest.includes('2. [Elevated | risk 66] Winter Storm Watch | Coeur d\'Alene Area; Idaho Palouse'));
assert.ok(out[0].json.digest.includes('Action: Secure loose objects.'));
assert.ok(out[0].json.digest.includes('Powered by https://apify.com/benthepythondev/noaa-weather-alerts-intelligence'));
assert.ok(state.noaaAlertsSeen['urn:oid:test-1'].seenAt > Date.now() - 60000);
assert.equal(state.noaaAlertsSeen['urn:oid:test-1'].riskScore, 84);

// Second run with the same rows returns no items, so Slack and Sheets are skipped.
assert.deepEqual(runCode([baseAlert, secondAlert], state), []);

// A routine update with a small score change stays suppressed; a 5 point rise alerts again.
assert.deepEqual(runCode([{ ...baseAlert, risk_score: 88 }], state), []);
out = runCode([{ ...baseAlert, risk_score: 89, headline: 'High Wind Warning escalated' }], state);
assert.equal(out.length, 1);
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.subject, 'NOAA weather alert: 1 new alert');
assert.equal(out[0].json.alerts[0].risk_score, 89);
assert.ok(out[0].json.digest.includes('High Wind Warning escalated'));
assert.equal(state.noaaAlertsSeen['urn:oid:test-1'].riskScore, 89);

// Only the unseen alert is returned on a later run.
const thirdAlert = {
  ...baseAlert,
  alert_id: 'urn:oid:test-3',
  event: 'Tornado Warning',
  severity: 'Extreme',
  urgency: 'Immediate',
  certainty: 'Observed',
  risk_score: 100,
};
out = runCode([baseAlert, thirdAlert], state);
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.alerts[0].alert_id, 'urn:oid:test-3');
assert.equal(out[0].json.alerts[0].risk_level, 'Critical');

// Severity, urgency, certainty, event type and minimum risk filters run in the Code node.
assert.deepEqual(runCode([baseAlert, secondAlert], {}, { ...settings, severity: 'Moderate' }), []);
out = runCode([baseAlert, secondAlert], {}, { ...settings, urgency: 'Future' });
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.alerts[0].alert_id, 'urn:oid:test-2');
out = runCode([baseAlert, secondAlert], {}, { ...settings, certainty: 'Likely' });
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.alerts[0].alert_id, 'urn:oid:test-1');
out = runCode([baseAlert, secondAlert], {}, { ...settings, eventType: 'winter storm watch' });
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.alerts[0].alert_id, 'urn:oid:test-2');
out = runCode([baseAlert, secondAlert], {}, { ...settings, minRiskScore: 80 });
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.alerts[0].alert_id, 'urn:oid:test-1');
assert.deepEqual(runCode([baseAlert, secondAlert], {}, { ...settings, minRiskScore: 90 }), []);

// The Actor's empty-result marker, malformed rows and duplicates are ignored.
assert.deepEqual(runCode([{ status: 'no_results' }], {}), []);
assert.deepEqual(runCode([], {}), []);
assert.deepEqual(runCode([{ event: '' }, { alert_id: '' }], {}), []);
out = runCode([baseAlert, { ...baseAlert }], {});
assert.equal(out[0].json.count, 1);

// A single JSON array item from the HTTP Request node is unwrapped.
out = runCode([[{ ...baseAlert, alert_id: 'wrapped-id' }]], {});
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.alerts[0].alert_id, 'wrapped-id');

// Missing alert_id falls back to a stable key from event, area and timing.
out = runCode([{ ...baseAlert, alert_id: '' }], {});
assert.ok(out[0].json.alerts[0].alert_key.startsWith('High Wind Warning:Madison River Valley:'));
assert.ok(out[0].json.digest.includes('High Wind Warning | Madison River Valley'));

// Missing optional fields become empty values without crashing.
out = runCode([{ ...baseAlert, sender: null, instruction: null, affected_zones: null, coordinates: [[1, 2]] }], {});
assert.equal(out[0].json.alerts[0].sender, '');
assert.equal(out[0].json.alerts[0].instruction, '');
assert.equal(out[0].json.alerts[0].affected_zones, '');
assert.equal(out[0].json.alerts[0].coordinates, '[[1,2]]');

// Without a risk score the alert still flows when the minimum is 0, and uses severity as the label.
out = runCode([{ ...baseAlert, alert_id: 'no-score', risk_score: null }], {}, { ...settings, minRiskScore: 0 });
assert.equal(out[0].json.count, 1);
assert.equal(out[0].json.alerts[0].risk_level, 'Unknown');
assert.ok(out[0].json.digest.includes('1. [Severe] High Wind Warning | Madison River Valley'));
assert.deepEqual(runCode([{ ...baseAlert, alert_id: 'no-score', risk_score: null }], {}, { ...settings, minRiskScore: 50 }), []);
const unscored = runCode([{ ...baseAlert, alert_id: 'no-score-2', risk_score: null }], {}, { ...settings, includeRiskScore: false });
assert.equal(unscored[0].json.count, 1);
assert.equal(unscored[0].json.alerts[0].risk_level, 'Unknown');

// Seen entries older than dedupeHours are pruned and may alert again.
const oldState = {
  noaaAlertsSeen: {
    [baseAlert.alert_id]: { seenAt: Date.now() - 25 * 60 * 60 * 1000, riskScore: 84 },
    stale: { seenAt: Date.now() - 25 * 60 * 60 * 1000, riskScore: 10 },
  },
};
out = runCode([baseAlert], oldState);
assert.equal(out[0].json.count, 1);
assert.ok(!('stale' in oldState.noaaAlertsSeen));
assert.ok(oldState.noaaAlertsSeen[baseAlert.alert_id].seenAt > Date.now() - 60000);

// A seen entry at 79 escalates to 84 (exactly 5 points), while 80 to 84 does not.
assert.equal(runCode([baseAlert], { noaaAlertsSeen: { [baseAlert.alert_id]: { seenAt: Date.now(), riskScore: 79 } } }).length, 1);
assert.deepEqual(runCode([baseAlert], { noaaAlertsSeen: { [baseAlert.alert_id]: { seenAt: Date.now(), riskScore: 80 } } }), []);

// Legacy numeric seen entries are ignored safely.
assert.equal(runCode([baseAlert], { noaaAlertsSeen: { [baseAlert.alert_id]: Date.now() } }).length, 1);

console.log('workflow code harness: all checks passed');
