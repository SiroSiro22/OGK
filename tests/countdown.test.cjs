const {test} = require('node:test');
const assert = require('node:assert/strict');
const {countdownState, reconcileCountdown} = require('../server/app/static/interactions.js');
const snapshot = {remaining_seconds: 600, quota_seconds: 1200, active_devices: 1, allowed_now: true, online: true, estimate_valid_seconds: 15};
test('seconds, formatting and progress use exact server balance', () => {
  const state = countdownState(snapshot, 5);
  assert.equal(state.seconds, 595); assert.equal(state.text, '09:55');
  assert.equal(state.running, true); assert.equal(state.percent, 595 / 1200 * 100);
  assert.equal(countdownState({...snapshot, remaining_seconds: 3661}, 0).text, '1:01:01');
});
test('offline, idle and outside schedule never spend time', () => {
  for (const change of [{online: false}, {active_devices: 0}, {allowed_now: false}]) {
    const state = countdownState({...snapshot, ...change}, 10);
    assert.equal(state.seconds, 600); assert.equal(state.running, false);
  }
});
test('stale snapshots freeze after the validity window including suspended tabs', () => {
  for (const age of [15, 60, 3600]) {
    const state = countdownState(snapshot, age);
    assert.equal(state.seconds, 585); assert.equal(state.stale, true); assert.equal(state.running, false);
  }
  assert.equal(countdownState(snapshot, 5, true).stale, true);
});
test('multiple active devices, zero quota and exhausted quota remain bounded', () => {
  assert.equal(countdownState({...snapshot, active_devices: 2}, 5).seconds, 590);
  const zero = countdownState({...snapshot, remaining_seconds: 2, quota_seconds: 0}, 10);
  assert.equal(zero.seconds, 0); assert.equal(zero.percent, 0); assert.equal(zero.running, false);
  assert.equal(countdownState({...snapshot, remaining_seconds: 2400}, 0).percent, 100);
});
test('polling before a usage batch keeps the countdown continuous; new day or policy resets it', () => {
  const previous = {...snapshot, child_id: 2, usage_date: '2026-11-27', policy_version: 3, used_seconds: 60};
  const next = reconcileCountdown(previous, {...previous}, 5);
  assert.equal(next.remaining_seconds, 595);
  assert.equal(reconcileCountdown(next, {...previous}, 5).remaining_seconds, 590);
  assert.equal(reconcileCountdown(previous, {...previous}, 5.25).remaining_seconds, 594.75);
  assert.equal(reconcileCountdown(previous, {...previous, remaining_seconds: 570, used_seconds: 90}, 5).remaining_seconds, 570);
  for (const change of [{usage_date:'2026-11-28'}, {policy_version:4}, {child_id:3}, {active_devices:0}, {used_seconds:0}]) {
    assert.equal(reconcileCountdown(previous, {...previous, ...change}, 5).remaining_seconds, 600);
  }
});
