import test from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {
  StudioReleaseAdapter, chicagoSlot, createIntentBinding, parseScheduleText,
  parseStudioSnapshot, timingRequestToIntent, videoIdFromUrl,
} from './studio_release.mjs';

// These are synthetic DOM fixtures for the documented BrowserTab interface.
// They prove guards/protocol behavior, not compatibility with live Studio.
const CHANNEL = 'UC1234567890123456789012';
const LONG = 'YlUpaM0uBbA', SHORT = '3LtvCXbpXOw', OTHER = 'abcdefghijk';
const NOW = '2026-10-14T12:00:00.000Z';
const SLOT = '2026-10-14T15:00:00.000Z';
const hash = 'a'.repeat(64), releaseHash = 'b'.repeat(64);
function timingRequest(overrides = {}) {
  return {schema_version: 1, request_id: 'target-timing-test', operation: 'schedule_existing', video_id: LONG,
    channel_id: CHANNEL, kind: 'longform', case_key: 'source:123', requested_local: '2026-10-14T10:00:00-05:00',
    timezone: 'America/Chicago', slot_utc: SLOT, scope: 'timing_only_existing_scheduled_video',
    approval_evidence: 'User explicitly authorized changing this exact existing scheduled video from 8 to 10 AM.',
    prior_observation: {visibility: 'scheduled', local_date: '2026-10-14', local_time: '08:00', offset: '-05:00'}, ...overrides};
}
function intent(overrides = {}) {
  return {requestId: 'nonce-one', entryId: 'entry-one', operation: 'schedule', videoId: LONG,
    channelId: CHANNEL, caseKey: 'source:123', kind: 'longform', slotUtc: SLOT,
    longFormVideoId: null, artifactSha256: hash, releaseHash,
    createdAt: NOW, approval: {approved: true, publicationApproved: true, held: false,
      artifactSha256: hash, releaseHash, revision: 'r2', currentRevision: 'r2'}, ...overrides};
}
function shortIntent(overrides = {}) {
  return intent({videoId: SHORT, kind: 'short', longFormVideoId: LONG, longFormCaseKey: 'source:123', ...overrides});
}

class FakeTab {
  constructor(options = {}) {
    this.options = options; this.currentId = options.currentId ?? LONG;
    this.channel = options.channel ?? CHANNEL; this.calls = []; this.modal = false;
    this.timeList = false; this.datePicker = false; this.relatedPicker = false;
    this.dirty = false; this.selectedTime = '8:00 AM'; this.selectedDate = 'Oct 14, 2026';
    this.states = {
      [LONG]: {visibility: 'scheduled', scheduledUtc: '2026-10-14T13:00:00.000Z', relatedVideoId: null},
      [SHORT]: {visibility: 'private', scheduledUtc: null, relatedVideoId: null},
      ...options.states,
    };
    this.playwright = {
      domSnapshot: async () => this.snapshot(),
      evaluate: async callback => {
        this.calls.push('evaluate_readonly');
        return String(callback).includes('role="option"') ? this.candidates() : this.visible();
      },
      getByRole: (role, attrs = {}) => new FakeLocator(this, {role, name: attrs.name}),
      locator: selector => new FakeLocator(this, {selector}),
    };
  }
  state() { return this.states[this.currentId]; }
  async url() { return `https://studio.youtube.com/video/${this.currentId}/edit`; }
  async goto(url) { this.calls.push(`goto:${url}`); this.currentId = videoIdFromUrl(url); }
  async reload() {
    this.calls.push('reload');
    if (this.options.reloadFailure) throw Error('connection lost during reload');
    if (this.options.wrongReadback) this.state().scheduledUtc = '2026-10-14T05:00:00.000Z';
    if (this.options.hideRelatedAfterReload && this.currentId === SHORT) this.options.hideRelated = true;
  }
  formattedSchedule() {
    const utc = this.state()?.scheduledUtc;
    if (!utc) return '';
    const date = new Date(utc);
    const hour = (date.getUTCHours() + 19) % 24;
    return `Oct 14, 2026 ${hour % 12 || 12}:00 ${hour >= 12 ? 'PM' : 'AM'} GMT-0500`;
  }
  visible() {
    const related = this.state()?.relatedVideoId;
    const stateText = this.state()?.visibility ?? 'private';
    return {
      links: [{href: `https://studio.youtube.com/channel/${this.channel}/videos`, text: 'Channel content'}],
      visibilityText: `Visibility\n${stateText}\n${this.options.hideScheduleFromEdit ? '' : this.formattedSchedule()}`,
      relatedText: `Related video\n${related ? 'Exact matching full video' : 'None'}`,
      relatedLinks: related && !this.options.hideRelated ? [{href: `https://www.youtube.com/watch?v=${related}`, text: 'Full video'}] : [],
      saveEnabled: this.options.saveUnknown ? null : this.dirty || Boolean(this.options.initialDirty),
      dialogs: this.modal ? ['Select video privacy'] : this.relatedPicker ? ['Related video'] : [],
    };
  }
  snapshot() {
    this.calls.push('snapshot');
    return `- link "Channel content":\n  - /url: https://studio.youtube.com/channel/${this.channel}/videos\n- generic: Visibility\n- generic: ${this.state()?.visibility}\n- text: ${this.formattedSchedule()}\n- button "Edit video visibility status"\n- button "Related video Guide your audience to a piece of your content related to this video. ${this.state()?.relatedVideoId ?? 'None'}"\n- button "Save"${this.dirty ? '' : ' [disabled]'}${this.modal ? '\n- dialog "Select video privacy"\n- button "Oct 14, 2026"\n- textbox: 8:00 AM\n- text: GMT-0500\n- button "Done"' : ''}`;
  }
  candidates() {
    return this.options.noExactRelatedOption ? [{name: 'Similar title', links: [`https://www.youtube.com/watch?v=${OTHER}`]}]
      : [{name: 'Exact full video', links: [`https://www.youtube.com/watch?v=${LONG}`]}];
  }
}
class FakeLocator {
  constructor(tab, spec, scope = null) { this.tab = tab; this.spec = spec; this.scope = scope; }
  matches(text) { return this.spec.name instanceof RegExp ? this.spec.name.test(text) : this.spec.name === text; }
  type() {
    const {role, selector, name} = this.spec, t = this.tab;
    if (selector === '#datepicker-trigger') return t.modal && !t.options.missingDate ? 'date' : null;
    if (role === 'dialog') return t.modal && name === 'Select video privacy' ? 'dialog' : null;
    if (role === 'radio') return t.modal && name === 'Schedule' ? 'schedule_radio' : null;
    if (role === 'textbox') return t.modal ? t.datePicker && name instanceof RegExp ? 'date_field' : name == null ? 'time' : null : null;
    if (role === 'option') return t.timeList && name === '10:00 AM' && !t.options.missingTimeOption ? 'time_option'
      : t.relatedPicker && name === 'Exact full video' ? 'related_option' : null;
    if (role === 'button') {
      if (name === 'Save') return 'save';
      if (name === 'Done' && t.modal) return 'done';
      if (name === 'Edit video visibility status' && !t.options.unknownVisibilityControl) return 'visibility';
      if (this.matches('Related video Guide your audience to a piece of your content related to this video. None')) return 'related';
    }
    return null;
  }
  async count() { return this.type() ? 1 : 0; }
  async isVisible() { return Boolean(this.type()); }
  async isEnabled() { return this.type() !== 'save' || this.tab.dirty; }
  getByRole(role, attrs = {}) { return new FakeLocator(this.tab, {role, name: attrs.name}, this); }
  locator(selector) { return new FakeLocator(this.tab, {selector}, this); }
  async innerText() {
    if (this.type() === 'date') return this.tab.selectedDate;
    if (this.type() === 'dialog') return `Schedule ${this.tab.selectedDate} ${this.tab.selectedTime} ${this.tab.options.zone ?? 'GMT-0500'}`;
    return '';
  }
  async getAttribute(attribute) { return this.type() === 'time' && attribute === 'value' ? this.tab.selectedTime : null; }
  async evaluate() { return this.tab.selectedTime; }
  async fill(value) {
    this.tab.calls.push(`fill:${this.type()}:${value}`);
    if (this.type() === 'date_field') this.tab.selectedDate = value;
    else throw Error('Time must be picked, never filled.');
  }
  async press(value) { this.tab.calls.push(`press:${value}`); this.tab.datePicker = false; }
  async click() {
    const type = this.type(), t = this.tab;
    if (!type) throw Error('unknown locator');
    t.calls.push(`click:${type}`);
    if (type === 'visibility') { t.modal = true; t.panelChanged = false;
      if (t.state()?.scheduledUtc === SLOT) t.selectedTime = '10:00 AM'; }
    if (type === 'date') t.datePicker = true;
    if (type === 'time') t.timeList = true;
    if (type === 'time_option') { t.selectedTime = '10:00 AM'; t.timeList = false; t.panelChanged = true; }
    if (type === 'done') { t.modal = false; t.dirty ||= t.panelChanged; }
    if (type === 'related') t.relatedPicker = true;
    if (type === 'related_option') { t.relatedPicker = false; t.state().relatedVideoId = LONG; t.dirty = true; }
    if (type === 'save') {
      if (t.options.saveFailure) throw Error('connection lost at Save');
      if (!t.options.saveNeverCompletes) {
        t.dirty = false;
        if (t.panelChanged) { t.state().visibility = 'scheduled'; t.state().scheduledUtc = SLOT; }
      }
    }
  }
}
const acknowledge = value => ({persisted: true, approvalRevalidated: true, intentDigest: value.intentDigest,
  phase: value.phase, checkedAt: value.observedAt});
function adapter(tab, options = {}) { return new StudioReleaseAdapter({tab, clock: () => NOW, wait: async () => {}, onCheckpoint: async value => acknowledge(value), ...options}); }
const noSave = tab => assert.ok(!tab.calls.includes('click:save'));

test('exact URLs preserve case-sensitive IDs and reject lookalike origins', () => {
  assert.equal(videoIdFromUrl(`https://studio.youtube.com/video/${LONG}/edit`), LONG);
  assert.equal(videoIdFromUrl(`https://www.youtube.com/watch?v=${SHORT}`), SHORT);
  assert.equal(videoIdFromUrl(`https://studio.youtube.com.evil.test/video/${LONG}/edit`), null);
  assert.equal(videoIdFromUrl(`http://www.youtube.com/watch?v=${SHORT}`), null);
});
test('10 AM Chicago DST slots use the correct instant and never accept a past slot', () => {
  assert.equal(chicagoSlot(SLOT, NOW).zoneLabel, 'GMT-0500');
  assert.equal(chicagoSlot('2026-11-10T16:00:00Z', NOW).zoneLabel, 'GMT-0600');
  assert.throws(() => chicagoSlot('2026-11-10T15:00:00Z', NOW), /10:00 AM/);
  assert.throws(() => chicagoSlot(SLOT, SLOT), /future/);
  assert.throws(() => chicagoSlot('2026-10-14T15:00:00', NOW), /timezone-aware/);
});
test('parse displayed schedule requires date, time and explicit displayed offset', () => {
  assert.equal(parseScheduleText('Oct 14, 2026 10:00 AM GMT-0500'), SLOT);
  assert.equal(parseScheduleText('Oct 14, 2026 10:00 AM'), null);
  assert.equal(parseScheduleText('Oct 32, 2026 10:00 AM GMT-0500'), null);
  assert.equal(parseScheduleText('Nov 10, 2026 10:00 AM GMT-0600'), '2026-11-10T16:00:00.000Z');
});
test('binding hashes named fields in canonical compact sorted order and echoes whole intent', () => {
  const input = intent({intentDigest: 'prior-request-digest'});
  const output = createIntentBinding(input);
  assert.deepEqual(output.intent, input);
  assert.equal(output.intentDigest, createHash('sha256').update(JSON.stringify(output.binding, Object.keys(output.binding).sort())).digest('hex'));
  assert.notEqual(output.intentDigest, createIntentBinding({...input, videoId: OTHER}).intentDigest);
});
test('parser isolates current visibility and requires unique visible channel identity', () => {
  const tab = new FakeTab();
  const state = parseStudioSnapshot({url: `https://studio.youtube.com/video/${LONG}/edit`, dom: 'Public elsewhere', visible: tab.visible(), observedAt: NOW});
  assert.equal(state.visibility, 'scheduled'); assert.equal(state.scheduledUtc, '2026-10-14T13:00:00.000Z');
  assert.equal(state.channelId, CHANNEL); assert.match(state.domSha256, /^[a-f0-9]{64}$/);
  const absent = parseStudioSnapshot({url: state.url, dom: 'Nothing authoritative', observedAt: NOW});
  assert.equal(absent.visibility, 'unknown'); assert.equal(absent.channelId, null);
});
test('missing supported runtime returns capability-blocked, no success claim', async () => {
  const result = await adapter().scheduleExisting(intent());
  assert.equal(result.status, 'capability_blocked'); assert.equal(result.verified, false); assert.equal(result.persistedReadback, false);
  assert.deepEqual(result.intent, intent());
});
test('known held video is refused before any browser read', async () => {
  const tab = new FakeTab();
  const result = await adapter(tab).scheduleExisting(intent({videoId: '5uEuEMxDCrY'}));
  assert.equal(result.code, 'editorial_hold'); assert.deepEqual(tab.calls, []);
});
test('rejected or stale artifact/release approvals cannot reach Studio', async () => {
  for (const change of [{held: true}, {approved: false}, {rejected: true}, {currentRevision: 'r3'}, {releaseHash: 'wrong'}, {artifactSha256: 'wrong'}]) {
    const tab = new FakeTab(), request = intent(); request.approval = {...request.approval, ...change};
    const result = await adapter(tab).scheduleExisting(request);
    assert.equal(result.status, 'blocked'); assert.deepEqual(tab.calls, []);
  }
});
test('explicit historical exact-video timing approval does not invent remote file hashes', async () => {
  const request = timingRequestToIntent(timingRequest());
  const tab = new FakeTab(), result = await adapter(tab).scheduleExisting(request);
  assert.equal(result.status, 'verified_success'); assert.equal(result.artifactSha256, null);
  assert.equal(result.releaseHash, null); assert.equal(result.intent.approval.mode, 'existing_video_schedule');
});
test('timing-only request cannot be converted without exact scope, prior schedule and explicit authorization', () => {
  for (const override of [{scope: 'content_release'}, {approval_evidence: ''}, {kind: 'short'},
    {prior_observation: {visibility: 'private'}}, {timezone: 'Etc/UTC'}, {requested_local: '2026-10-14T11:00:00-05:00'}])
    assert.throws(() => timingRequestToIntent(timingRequest(override)));
});
test('timing-only authorization refuses a private video and a changed original schedule', async () => {
  for (const state of [{visibility: 'private'}, {visibility: 'scheduled', scheduledUtc: '2026-10-14T14:00:00.000Z'}]) {
    const tab = new FakeTab({states: {[LONG]: state}});
    const result = await adapter(tab).scheduleExisting(timingRequestToIntent(timingRequest()));
    assert.equal(result.status, 'blocked'); noSave(tab); assert.ok(!tab.calls.includes('click:visibility'));
  }
});
test('timing-only identity, channel and desired slot must remain bound to the authorization', async () => {
  for (const change of [{videoId: OTHER}, {channelId: 'UCabcdefghijklmnopqrstuv'}, {slotUtc: '2026-10-15T15:00:00.000Z'}]) {
    const request = timingRequestToIntent(timingRequest()); Object.assign(request, change);
    const tab = new FakeTab(), result = await adapter(tab).scheduleExisting(request);
    assert.equal(result.code, 'approval_binding_mismatch'); assert.deepEqual(tab.calls, []);
  }
});
test('timing-only already desired schedule is a verified no-op despite original prior slot', async () => {
  const tab = new FakeTab({states: {[LONG]: {visibility: 'scheduled', scheduledUtc: SLOT}}});
  const result = await adapter(tab).scheduleExisting(timingRequestToIntent(timingRequest()));
  assert.equal(result.status, 'verified_no_op'); assert.equal(result.after.scheduledUtc, SLOT); noSave(tab);
});
test('timing-only checkpoints current authorization before editing and immediately before Save', async () => {
  const phases = [], tab = new FakeTab();
  const result = await adapter(tab, {onCheckpoint: async checkpoint => {
    phases.push(checkpoint.phase); tab.calls.push(`checkpoint:${checkpoint.phase}`); return acknowledge(checkpoint);
  }}).scheduleExisting(timingRequestToIntent(timingRequest()));
  assert.equal(result.status, 'verified_success'); assert.deepEqual(phases, ['before_timing_edit', 'before_save']);
  assert.ok(tab.calls.indexOf('checkpoint:before_timing_edit') < tab.calls.indexOf('click:visibility'));
  assert.ok(tab.calls.indexOf('checkpoint:before_save') < tab.calls.indexOf('click:save'));
});
test('timing-only prior UTC timestamp compares instants across Python and JavaScript formatting', async () => {
  const request = timingRequestToIntent(timingRequest()); request.expectedBefore.scheduledUtc = '2026-10-14T13:00:00Z';
  const tab = new FakeTab(), result = await adapter(tab).scheduleExisting(request);
  assert.equal(result.status, 'verified_success');
});
test('timing-only Save is refused if checkpoint delay crosses the authorized slot', async () => {
  let now = NOW;
  const tab = new FakeTab();
  const result = await adapter(tab, {clock: () => now, onCheckpoint: async checkpoint => {
    if (checkpoint.phase === 'before_save') now = '2026-10-14T15:00:01.000Z';
    return {...acknowledge(checkpoint), checkedAt: now};
  }}).scheduleExisting(timingRequestToIntent(timingRequest()));
  assert.equal(result.status, 'blocked'); assert.equal(result.code, 'past_slot'); noSave(tab);
});
test('before-edit checkpoint acknowledgment cannot be reused as before-save approval', async () => {
  let first;
  const tab = new FakeTab();
  const result = await adapter(tab, {onCheckpoint: async checkpoint => {
    first ??= acknowledge(checkpoint); return first;
  }}).scheduleExisting(timingRequestToIntent(timingRequest()));
  assert.equal(result.code, 'durable_checkpoint_unverified'); noSave(tab);
});
test('stale checkpoint acknowledgment cannot authorize Save', async () => {
  const tab = new FakeTab();
  const result = await adapter(tab, {onCheckpoint: async checkpoint => ({...acknowledge(checkpoint), checkedAt: '2026-10-14T11:55:00.000Z'})}).scheduleExisting(intent());
  assert.equal(result.code, 'durable_checkpoint_unverified'); noSave(tab);
});
test('an already public release is never moved or undone', async () => {
  const tab = new FakeTab({states: {[LONG]: {visibility: 'public'}}});
  const result = await adapter(tab).scheduleExisting(intent());
  assert.equal(result.code, 'already_public'); noSave(tab);
  assert.ok(!tab.calls.includes('click:visibility'));
});
test('wrong channel, stale schedule and unsaved edits all block mutation', async () => {
  const cases = [
    [new FakeTab({channel: 'UCabcdefghijklmnopqrstuv'}), intent(), 'channel_identity_unverified'],
    [new FakeTab(), intent({expectedBefore: {visibility: 'private'}}), 'stale_precondition'],
    [new FakeTab({initialDirty: true}), intent(), 'unsaved_or_unknown_page'],
  ];
  for (const [tab, request, code] of cases) { const result = await adapter(tab).scheduleExisting(request); assert.equal(result.code, code); noSave(tab); }
});
test('known schedule panel picks the visible time option then saves and reloads once', async () => {
  const checkpoints = [], tab = new FakeTab();
  const result = await adapter(tab, {onCheckpoint: async value => { checkpoints.push(value); return acknowledge(value); }}).scheduleExisting(intent());
  assert.equal(result.status, 'verified_success'); assert.equal(result.after.scheduledUtc, SLOT);
  assert.equal(result.after.visibility, 'scheduled'); assert.equal(result.persistedReadback, true);
  assert.equal(tab.calls.filter(call => call === 'click:save').length, 1);
  assert.equal(tab.calls.filter(call => call === 'reload').length, 1);
  assert.ok(tab.calls.includes('click:time_option')); assert.ok(!tab.calls.some(call => call.startsWith('fill:time')));
  assert.equal(checkpoints.length, 1); assert.equal(checkpoints[0].phase, 'before_save');
});
test('durable checkpoint failure prevents Save', async () => {
  const tab = new FakeTab();
  const result = await adapter(tab, {onCheckpoint: async () => { throw Error('journal unavailable'); }}).scheduleExisting(intent());
  assert.equal(result.status, 'blocked'); noSave(tab);
});
test('mutation requires durable exact-intent and current-approval checkpoint acknowledgment', async () => {
  for (const callback of [undefined, async () => ({}), async () => ({persisted: true, approvalRevalidated: true, intentDigest: 'wrong'})]) {
    const tab = new FakeTab(), result = await adapter(tab, {onCheckpoint: callback}).scheduleExisting(intent());
    assert.equal(result.status, 'blocked'); assert.match(result.code, /^durable_checkpoint_/); noSave(tab);
  }
});
test('an already matching schedule is a reloaded verified no-op', async () => {
  const tab = new FakeTab({states: {[LONG]: {visibility: 'scheduled', scheduledUtc: SLOT}}});
  const result = await adapter(tab).scheduleExisting(intent());
  assert.equal(result.status, 'verified_no_op'); assert.equal(result.changed, false); assert.equal(result.persistedReadback, true);
  assert.ok(tab.calls.includes('reload')); noSave(tab);
});
test('when edit summary omits time, persisted dialog readback verifies date/time/GMT without Save', async () => {
  const tab = new FakeTab({hideScheduleFromEdit: true, states: {[LONG]: {visibility: 'scheduled', scheduledUtc: SLOT}}});
  const result = await adapter(tab).scheduleExisting(intent());
  assert.equal(result.status, 'verified_no_op'); assert.equal(result.after.scheduledUtc, SLOT);
  assert.equal(result.after.scheduleDetails.timeText, '10:00 AM');
  assert.equal(result.after.scheduleDetails.zoneText.includes('GMT-0500'), true); noSave(tab);
});
test('unknown controls and timezone mismatches cannot produce a Save', async () => {
  for (const options of [{unknownVisibilityControl: true}, {missingTimeOption: true}, {zone: 'GMT-0600'}]) {
    const tab = new FakeTab(options), result = await adapter(tab).scheduleExisting(intent());
    assert.equal(result.status, 'blocked'); noSave(tab); assert.equal(result.verified, false);
    assert.ok(result.lastObservation?.dom);
  }
});
test('date changes use visible labelled date field and Enter, never native mutation', async () => {
  const tab = new FakeTab(); tab.selectedDate = 'Oct 13, 2026';
  const result = await adapter(tab).scheduleExisting(intent());
  assert.equal(result.status, 'verified_success'); assert.ok(tab.calls.includes('fill:date_field:Oct 14, 2026'));
  assert.ok(tab.calls.includes('press:Enter'));
});
test('transport failure at Save is outcome-unknown and never retries automatically', async () => {
  const tab = new FakeTab({saveFailure: true});
  const result = await adapter(tab).scheduleExisting(intent());
  assert.equal(result.status, 'attempted_outcome_unknown'); assert.equal(result.retry, 'reconcile_exact_video_before_retry');
  assert.equal(tab.calls.filter(call => call === 'click:save').length, 1); assert.equal(result.persistedReadback, false);
});
test('wrong persisted time and broken reload cannot be claimed as success', async () => {
  for (const options of [{wrongReadback: true}, {reloadFailure: true}, {saveNeverCompletes: true}]) {
    const tab = new FakeTab(options), result = await adapter(tab, {maxSaveChecks: 2}).scheduleExisting(intent());
    assert.equal(result.status, 'attempted_outcome_unknown'); assert.equal(result.verified, false); assert.equal(result.persistedReadback, false);
    assert.equal(tab.calls.filter(call => call === 'click:save').length, 1);
  }
});
test('Short cannot use a different case without verified relationship evidence', async () => {
  const tab = new FakeTab(), result = await adapter(tab).setRelatedVideo(shortIntent({operation: 'link_related', longFormCaseKey: 'other:456'}));
  assert.equal(result.code, 'pair_identity_unverified'); assert.deepEqual(tab.calls, []);
});
test('a scheduled/private full video leaves Short dependency pending without mutations', async () => {
  const tab = new FakeTab({currentId: SHORT});
  const result = await adapter(tab).setRelatedVideo(shortIntent({operation: 'link_related'}));
  assert.equal(result.status, 'dependency_pending'); assert.equal(result.code, 'long_form_not_public');
  noSave(tab); assert.ok(!tab.calls.includes('click:related'));
});
test('related picker must expose exact full-video ID, titles alone leave it pending', async () => {
  const tab = new FakeTab({currentId: SHORT, noExactRelatedOption: true, states: {[LONG]: {visibility: 'public'}}});
  const result = await adapter(tab).setRelatedVideo(shortIntent({operation: 'link_related'}));
  assert.equal(result.status, 'dependency_pending'); assert.equal(result.code, 'related_picker_identity_unavailable');
  assert.equal(result.longFormObservation.videoId, LONG); assert.equal(result.longFormObservation.visibility, 'public'); noSave(tab);
});
test('exact-ID related selection saves and verifies persisted target after reload', async () => {
  const tab = new FakeTab({currentId: SHORT, states: {[LONG]: {visibility: 'public'}}});
  const request = shortIntent({operation: 'link_related'}), result = await adapter(tab).setRelatedVideo(request);
  assert.equal(result.status, 'verified_success'); assert.equal(result.after.videoId, SHORT); assert.equal(result.after.relatedVideoId, LONG);
  assert.equal(result.longFormObservation.channelId, CHANNEL); assert.equal(result.longFormObservation.visibility, 'public');
  assert.equal(result.intent.requestId, request.requestId); assert.equal(result.persistedReadback, true);
});
test('title-only persisted related UI cannot pass even after successful selection', async () => {
  const tab = new FakeTab({currentId: SHORT, hideRelatedAfterReload: true, states: {[LONG]: {visibility: 'public'}}});
  const result = await adapter(tab).setRelatedVideo(shortIntent({operation: 'link_related'}));
  assert.equal(result.status, 'attempted_outcome_unknown'); assert.equal(result.code, 'persisted_readback_mismatch'); assert.equal(result.verified, false);
});
test('Short scheduling remains held before any browser interaction even with public full', async () => {
  const tab = new FakeTab({currentId: SHORT, states: {[LONG]: {visibility: 'public'}}});
  const result = await adapter(tab).scheduleExisting(shortIntent());
  assert.equal(result.code, 'short_scheduling_not_deployed'); assert.equal(result.status, 'dependency_pending'); assert.deepEqual(tab.calls, []);
});
test('an already scheduled Short no-op remains held before any browser interaction', async () => {
  const tab = new FakeTab({currentId: SHORT, hideRelatedAfterReload: true, states: {
    [LONG]: {visibility: 'public'}, [SHORT]: {visibility: 'scheduled', scheduledUtc: SLOT, relatedVideoId: LONG},
  }});
  const result = await adapter(tab).scheduleExisting(shortIntent());
  assert.equal(result.status, 'dependency_pending'); assert.equal(result.code, 'short_scheduling_not_deployed'); assert.equal(result.verified, false); assert.deepEqual(tab.calls, []);
});
test('a prepared Short with public full and saved Related video still cannot be scheduled', async () => {
  const tab = new FakeTab({currentId: SHORT, states: {
    [LONG]: {visibility: 'public'}, [SHORT]: {visibility: 'private', relatedVideoId: LONG},
  }});
  const result = await adapter(tab).scheduleExisting(shortIntent());
  assert.equal(result.status, 'dependency_pending'); assert.equal(result.code, 'short_scheduling_not_deployed');
  assert.equal(result.persistedReadback, false); assert.deepEqual(tab.calls, []);
});
test('packet and monitor flags cannot override the undeployed Short scheduling hold', async () => {
  const tab = new FakeTab({currentId: SHORT, states: {
    [LONG]: {visibility: 'public'}, [SHORT]: {visibility: 'private', relatedVideoId: LONG},
  }});
  const result = await adapter(tab).scheduleExisting(shortIntent({
    shortSchedulingDeployed: true, monitorDeployed: true, dependencyChecksDeployed: true,
    allowShortScheduling: true, override: true,
  }));
  assert.equal(result.code, 'short_scheduling_not_deployed'); assert.equal(result.status, 'dependency_pending');
  assert.deepEqual(tab.calls, []);
});
test('changing video IDs cannot navigate away from dirty current page', async () => {
  const tab = new FakeTab({currentId: SHORT, initialDirty: true});
  const result = await adapter(tab).scheduleExisting(intent());
  assert.equal(result.code, 'unsafe_navigation'); assert.ok(!tab.calls.some(call => call.startsWith('goto:')));
});
test('public verification is exact-ID, channel-bound and freshly reloaded', async () => {
  const tab = new FakeTab({states: {[LONG]: {visibility: 'public'}}});
  const result = await adapter(tab).verifyPublic(intent({operation: 'verify_public'}));
  assert.equal(result.status, 'verified_no_op'); assert.equal(result.code, 'public_verified'); assert.ok(tab.calls.includes('reload')); noSave(tab);
});
test('Short public receipt independently verifies matching public full and saved relationship', async () => {
  const tab = new FakeTab({currentId: SHORT, states: {[LONG]: {visibility: 'public'}, [SHORT]: {visibility: 'public', relatedVideoId: LONG}}});
  const result = await adapter(tab).verifyPublic(shortIntent({operation: 'verify_public'}));
  assert.equal(result.status, 'verified_no_op'); assert.equal(result.after.relatedVideoId, LONG);
  assert.equal(result.longFormObservation.videoId, LONG); assert.equal(result.longFormObservation.visibility, 'public'); noSave(tab);
});
test('Short public verification refuses wrong-pair evidence before browser work', async () => {
  const tab = new FakeTab();
  const result = await adapter(tab).verifyPublic(shortIntent({operation: 'verify_public', longFormCaseKey: 'other:456'}));
  assert.equal(result.code, 'pair_identity_unverified'); assert.deepEqual(tab.calls, []);
});
