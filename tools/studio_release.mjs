/**
 * Supported YouTube Studio release adapter. No browser connection is opened here.
 * Inject a freshly claimed tab from Nathan's browser through the documented
 * BrowserTab API (browser plugin docs/api.json). It uses DOM text, ordinary
 * locators, tab.goto/reload and read-only evaluate; never private Studio APIs,
 * CDP, profile/cookie access, hidden application state or a native time setter.
 *
 * Runtime: const studio = new StudioReleaseAdapter({tab, onCheckpoint});
 * await studio.scheduleExisting(intent); await studio.setRelatedVideo(intent);
 * Pass the dispatcher's durable intent unchanged. The checkpoint callback must
 * return persisted:true, approvalRevalidated:true, exact intentDigest and phase,
 * and a fresh checkedAt timestamp after journaling/rechecking current authority.
 * Short scheduling is deliberately blocked until unattended dependency checks
 * are deployed. No intent/packet flag enables it; link and verify remain usable.
 * Missing/changed UI returns a blocked receipt with current DOM, not a pass.
 * No upload, immediate Publish, deletion, authentication or browser bootstrap.
 *
 * Known UI: edit visibility -> "Select video privacy", #datepicker-trigger,
 * visible time list option, Done, edit-page Save. Date entry/picker result roles
 * are verified from fresh DOM. Related selection supports a visible role=option
 * containing the exact target link; any other picker needs a reviewed adapter.
 * Its persisted exact target link must remain exposed after reload. Title-only
 * picker entries or title-only saved relationships deliberately remain pending.
 */
import {createHash} from 'node:crypto';

export const RECEIPT_SCHEMA = 'ttt.studio-receipt.v1';
export const TIME_ZONE = 'America/Chicago';
const VIDEO_ID = /^[A-Za-z0-9_-]{11}$/;
const CHANNEL_ID = /^UC[A-Za-z0-9_-]{22}$/;
const HELD_IDS = new Set(['5uEuEMxDCrY']);
const TIMEOUT_MS = 2500;
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

class Stop extends Error {
  constructor(code, message, status = 'blocked') {
    super(message); this.code = code; this.status = status;
  }
}
const sha256 = value => createHash('sha256').update(value).digest('hex');
const sorted = value => value && typeof value === 'object' && !Array.isArray(value)
  ? Object.fromEntries(Object.keys(value).sort().map(key => [key, sorted(value[key])]))
  : Array.isArray(value) ? value.map(sorted) : value;
export const canonicalJson = value => JSON.stringify(sorted(value));

/** Python consumers can compute SHA256(json.dumps(binding,sort_keys=True,separators=(',',':'))). */
export function createIntentBinding(intent) {
  const binding = Object.fromEntries([
    'requestId', 'entryId', 'operation', 'videoId', 'channelId', 'caseKey', 'kind',
    'slotUtc', 'longFormVideoId', 'artifactSha256', 'releaseHash',
  ].map(key => [key, intent[key] ?? null]));
  return {intent: structuredClone(intent), binding, intentDigest: sha256(canonicalJson(binding))};
}

/** Normalize a trusted, explicit timing-only request; this grants no content approval.
 * The prior observation is a precondition, never evidence of current Studio state.
 * scheduleExisting still requires a fresh read and two durable authorization checks.
 * This helper does not persist authority; for the production bridge, pass the
 * intent returned by ReleaseDispatcher.prepare_timing() unchanged instead.
 */
export function timingRequestToIntent(request, {entryId} = {}) {
  if (request?.schema_version !== 1 || request.operation !== 'schedule_existing'
      || request.scope !== 'timing_only_existing_scheduled_video' || request.kind !== 'longform'
      || !request.request_id || !VIDEO_ID.test(request.video_id ?? '') || !CHANNEL_ID.test(request.channel_id ?? '')
      || !request.case_key || !request.approval_evidence?.trim() || request.timezone !== TIME_ZONE)
    throw new Stop('invalid_timing_request', 'Explicit timing-only request, exact long-form/channel identity and authorization evidence are required.');
  const prior = request.prior_observation;
  if (prior?.visibility !== 'scheduled' || !/^\d{4}-\d\d-\d\d$/.test(prior.local_date ?? '')
      || !/^\d\d:\d\d$/.test(prior.local_time ?? '') || !/^[+-]\d\d:\d\d$/.test(prior.offset ?? ''))
    throw new Stop('missing_schedule_precondition', 'A specific observed prior scheduled date/time/offset is required.');
  const previous = new Date(`${prior.local_date}T${prior.local_time}:00${prior.offset}`);
  const desired = new Date(request.slot_utc);
  const local = new Date(request.requested_local);
  if (!Number.isFinite(+previous) || !Number.isFinite(+desired) || +local !== +desired)
    throw new Stop('invalid_timing_request', 'Prior and requested timestamps must be complete, consistent instants.');
  return {
    requestId: request.request_id, entryId: entryId ?? `existing:${request.video_id}:timing`, operation: 'schedule',
    videoId: request.video_id, channelId: request.channel_id, caseKey: request.case_key, kind: 'longform',
    slotUtc: desired.toISOString(), longFormVideoId: null, artifactSha256: null, releaseHash: null,
    scope: request.scope, expectedBefore: {visibility: 'scheduled', scheduledUtc: previous.toISOString()},
    approval: {approved: true, held: false, mode: 'existing_video_schedule', videoId: request.video_id,
      channelId: request.channel_id, slotUtc: desired.toISOString(), scope: request.scope,
      evidenceRef: request.request_id, evidence: request.approval_evidence},
  };
}

export function videoIdFromUrl(value) {
  try {
    const url = new URL(value);
    if (url.protocol !== 'https:') return null;
    if (url.hostname === 'studio.youtube.com') return url.pathname.match(/^\/video\/([\w-]{11})\/(?:edit|analytics)(?:\/|$)/)?.[1] ?? null;
    if (['www.youtube.com', 'youtube.com', 'm.youtube.com'].includes(url.hostname)) {
      const id = url.pathname === '/watch' ? url.searchParams.get('v') : url.pathname.match(/^\/shorts\/([\w-]{11})(?:\/|$)/)?.[1];
      return VIDEO_ID.test(id ?? '') ? id : null;
    }
    if (url.hostname === 'youtu.be') return url.pathname.match(/^\/([\w-]{11})\/?$/)?.[1] ?? null;
  } catch { /* Text is not an observed URL. */ }
  return null;
}

function offsetMinutes(value) {
  const match = String(value).match(/(?:GMT|UTC)\s*([+\-\u2212])(\d{2}):?(\d{2})/i);
  return match ? (match[1] === '+' ? 1 : -1) * (Number(match[2]) * 60 + Number(match[3])) : null;
}

function dateFromText(value) {
  const match = String(value).match(/\b(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\s+(\d{1,2}),?\s+(\d{4})\b/i);
  if (!match) return null;
  const month = MONTHS.findIndex(m => m.toLowerCase() === match[1].slice(0, 3).toLowerCase());
  const year = Number(match[3]), day = Number(match[2]);
  const date = new Date(Date.UTC(year, month, day));
  return date.getUTCFullYear() === year && date.getUTCMonth() === month && date.getUTCDate() === day
    ? {year, month: month + 1, day} : null;
}

function timeFromText(value) {
  const match = String(value).match(/\b(1[0-2]|0?[1-9]):([0-5]\d)\s*([AP])\.?M\.?\b/i);
  if (!match) return null;
  return {hour: Number(match[1]) % 12 + (match[3].toUpperCase() === 'P' ? 12 : 0), minute: Number(match[2])};
}

export function parseScheduleText(value) {
  const date = dateFromText(value), time = timeFromText(value), offset = offsetMinutes(value);
  if (!date || !time || offset === null) return null;
  return new Date(Date.UTC(date.year, date.month - 1, date.day, time.hour, time.minute) - offset * 60000).toISOString();
}

export function chicagoSlot(slotUtc, now = new Date()) {
  if (!/\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,3})?(?:Z|[+-]\d\d:\d\d)$/.test(slotUtc ?? ''))
    throw new Stop('invalid_slot', 'A timezone-aware future ISO slot is required.');
  const date = new Date(slotUtc), current = new Date(now);
  if (!Number.isFinite(+date) || !Number.isFinite(+current) || +date <= +current)
    throw new Stop('past_slot', 'The slot must still be in the future; a past timestamp can publish immediately.');
  const formatter = new Intl.DateTimeFormat('en-US', {
    timeZone: TIME_ZONE, year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
  });
  const parts = Object.fromEntries(formatter.formatToParts(date).filter(p => p.type !== 'literal').map(p => [p.type, Number(p.value)]));
  if (parts.hour !== 10 || parts.minute !== 0 || parts.second !== 0 || date.getUTCMilliseconds() !== 0)
    throw new Stop('wrong_daily_slot', 'Only 10:00 AM America/Chicago slots are authorized.');
  const offset = (Date.UTC(parts.year, parts.month - 1, parts.day, parts.hour, parts.minute) - +date) / 60000;
  const sign = offset < 0 ? '-' : '+';
  const zoneLabel = `GMT${sign}${String(Math.floor(Math.abs(offset) / 60)).padStart(2, '0')}${String(Math.abs(offset) % 60).padStart(2, '0')}`;
  return {utc: date.toISOString(), localDate: `${parts.year}-${String(parts.month).padStart(2, '0')}-${String(parts.day).padStart(2, '0')}`,
    dateLabel: `${MONTHS[parts.month - 1]} ${parts.day}, ${parts.year}`, timeLabel: '10:00 AM', timeZone: TIME_ZONE, offsetMinutes: offset, zoneLabel};
}

function section(snapshot, heading) {
  const lines = snapshot.split('\n');
  const start = lines.findIndex(line => new RegExp(`(?:generic|text):?\\s*${heading}\\s*$`, 'i').test(line) || line.trim() === heading);
  return start >= 0 ? lines.slice(start, start + 7).join('\n') : '';
}

/** Parse only rendered DOM observations. It does not read Studio's internal state. */
export function parseStudioSnapshot({url, dom, visible = {}, observedAt}) {
  const studioUrl = new URL(url);
  if (studioUrl.origin !== 'https://studio.youtube.com' || !/^\/video\/[\w-]{11}\/edit\/?$/.test(studioUrl.pathname))
    throw new Stop('wrong_surface', 'An exact YouTube Studio video edit page is required.');
  const channels = [...new Set((visible.links ?? []).map(link => {
    try { const u = new URL(link.href, studioUrl); return u.origin === studioUrl.origin ? u.pathname.match(/^\/channel\/(UC[\w-]{22})(?:\/|$)/)?.[1] : null; }
    catch { return null; }
  }).filter(Boolean))];
  const visibilityText = visible.visibilityText || section(dom, 'Visibility');
  const states = [...new Set((visibilityText.match(/\b(?:Scheduled|Private|Public|Unlisted|Draft)\b/gi) ?? []).map(s => s.toLowerCase()))];
  // Scheduled videos can say "Private" in the same section. Public always wins
  // as a stop signal; no operation changes an already released video's privacy.
  const visibility = states.includes('public') ? 'public' : states.includes('scheduled') ? 'scheduled'
    : states.length === 1 ? states[0] : 'unknown';
  const related = [...new Set((visible.relatedLinks ?? []).map(link => videoIdFromUrl(link.href)).filter(Boolean))];
  const relatedText = visible.relatedText || section(dom, 'Related video');
  const relatedVideoId = related.length === 1 ? related[0] : null;
  return {observedAt, url, videoId: videoIdFromUrl(url), channelId: channels.length === 1 ? channels[0] : null,
    visibility, scheduledUtc: visibility === 'scheduled' ? parseScheduleText(visibilityText) : null,
    relatedVideoId, relatedKnown: related.length === 1 || /\bNone\b/.test(relatedText),
    visibilityText, relatedText, saveEnabled: visible.saveEnabled ?? null,
    dialogs: visible.dialogs ?? [], dom, domSha256: sha256(dom), visible};
}

function assertIdentity(intent, state) {
  if (state.videoId !== intent.videoId) throw new Stop('video_identity_mismatch', 'The observed edit page is for a different video.');
  if (state.channelId !== intent.channelId) throw new Stop('channel_identity_unverified', 'The exact channel ID was not verified from visible Studio links.');
}

function requireApproval(intent, operation) {
  const a = intent.approval;
  if (!a || a.approved !== true || a.held !== false || a.rejected === true || a.publicationApproved === false)
    throw new Stop('approval_required', 'Current publication approval and an explicit non-held state are required.');
  if (HELD_IDS.has(intent.videoId) || HELD_IDS.has(intent.longFormVideoId))
    throw new Stop('editorial_hold', 'This video is explicitly held for later review.');
  if (!['longform', 'short'].includes(intent.kind))
    throw new Stop('invalid_kind', 'The release kind must be longform or short.');
  if (a.mode === 'existing_video_schedule') {
    if (operation !== 'schedule' || intent.kind !== 'longform' || a.videoId !== intent.videoId || a.channelId !== intent.channelId
        || a.scope !== 'timing_only_existing_scheduled_video' || intent.scope !== a.scope || a.slotUtc !== intent.slotUtc
        || !a.evidenceRef || !a.evidence?.trim()
        || intent.expectedBefore?.visibility !== 'scheduled' || !Number.isFinite(+new Date(intent.expectedBefore.scheduledUtc)))
      throw new Stop('approval_binding_mismatch', 'Timing-only approval must name this exact scheduled long-form/channel, scope, prior slot and user evidence.');
    return;
  }
  if (!/^[a-f0-9]{64}$/i.test(intent.artifactSha256 ?? '') || a.artifactSha256 !== intent.artifactSha256
      || !intent.releaseHash || a.releaseHash !== intent.releaseHash
      || !a.revision || a.revision !== a.currentRevision)
    throw new Stop('approval_binding_mismatch', 'Approval must bind the current artifact, release packet and revision.');
}

function validateIntent(intent, operation, mutate = false) {
  if (!intent || !intent.requestId || !intent.entryId || !VIDEO_ID.test(intent.videoId ?? '') || !CHANNEL_ID.test(intent.channelId ?? '') || !intent.caseKey)
    throw new Stop('invalid_intent', 'Request, entry, exact video/channel IDs and case identity are required.');
  if (HELD_IDS.has(intent.videoId) || HELD_IDS.has(intent.longFormVideoId))
    throw new Stop('editorial_hold', 'This video is explicitly held for later review.');
  if (mutate) requireApproval(intent, operation);
  if (intent.kind === 'short' && ['schedule', 'link_related', 'verify_public'].includes(operation)) {
    if (!VIDEO_ID.test(intent.longFormVideoId ?? '') || intent.videoId === intent.longFormVideoId)
      throw new Stop('invalid_pair', 'The Short requires a different exact long-form video ID.');
    const sameCase = intent.caseKey === intent.longFormCaseKey;
    const relationship = intent.pairVerification;
    if (!sameCase && !(relationship?.verified === true && relationship.shortCaseKey === intent.caseKey
        && relationship.longFormCaseKey === intent.longFormCaseKey && relationship.reason && relationship.evidenceRef))
      throw new Stop('pair_identity_unverified', 'Pairing must name the same case or carry explicit verified relationship evidence.');
  }
}

/** All evaluate callbacks below are read-only DOM inspection. */
async function visibleDom(tab) {
  return tab.playwright.evaluate(() => {
    const visible = el => Boolean(el.getClientRects().length) && getComputedStyle(el).visibility !== 'hidden';
    const text = el => (el?.innerText ?? '').trim();
    const controls = [...document.querySelectorAll('button,[role="button"],[aria-label]')].filter(visible);
    const name = el => el.getAttribute('aria-label') || text(el);
    const find = prefix => controls.filter(el => name(el).startsWith(prefix));
    const region = (control, required) => {
      for (let el = control; el && el !== document.body; el = el.parentElement) {
        if (text(el).length < 800 && required.test(text(el))) return el;
      }
      return null;
    };
    const visControl = find('Edit video visibility status');
    const vis = visControl.length === 1 ? region(visControl[0], /\b(?:Scheduled|Private|Public|Unlisted|Draft)\b/i) : null;
    const relControl = find('Related video');
    const rel = relControl.length === 1 ? region(relControl[0], /Related video/i) : null;
    const links = root => [...(root ?? document).querySelectorAll('a[href]')].filter(visible).map(a => ({href: a.href, text: text(a)}));
    const saves = controls.filter(el => name(el) === 'Save');
    return {links: links(document), visibilityText: text(vis), relatedText: text(rel), relatedLinks: rel ? links(rel) : [],
      saveEnabled: saves.length === 1 ? !(saves[0].disabled || saves[0].getAttribute('aria-disabled') === 'true') : null,
      dialogs: [...document.querySelectorAll('[role="dialog"]')].filter(visible).map(el => el.getAttribute('aria-label') || text(el).slice(0, 120))};
  });
}

export class StudioReleaseAdapter {
  constructor({tab, clock = () => new Date(), maxSaveChecks = 20, wait = ms => new Promise(resolve => setTimeout(resolve, ms)), onCheckpoint} = {}) {
    this.tab = tab; this.clock = clock;
    this.maxSaveChecks = Math.min(20, Math.max(1, maxSaveChecks));
    this.wait = wait;
    this.onCheckpoint = onCheckpoint;
  }

  _capable() {
    const tab = this.tab;
    return tab && ['url', 'goto', 'reload'].every(k => typeof tab[k] === 'function')
      && tab.playwright && ['domSnapshot', 'evaluate', 'getByRole', 'locator'].every(k => typeof tab.playwright[k] === 'function');
  }

  async _read(intent, {navigate = true, reload = false} = {}) {
    if (!this._capable()) throw new Stop('browser_runtime_unavailable', 'A supported freshly claimed tab from Nathan\'s browser is unavailable.', 'capability_blocked');
    let url = await this.tab.url();
    const target = `https://studio.youtube.com/video/${intent.videoId}/edit`;
    if (url !== target && url !== `${target}/`) {
      if (!navigate) throw new Stop('unexpected_navigation', 'The tab left the exact video edit page.');
      const current = await visibleDom(this.tab);
      if (current.saveEnabled !== false || current.dialogs.length)
        throw new Stop('unsafe_navigation', 'The claimed tab must be a clean Studio edit page before moving to another exact video ID.');
      await this.tab.goto(target); url = await this.tab.url();
    } else if (reload) {
      await this.tab.reload(); url = await this.tab.url();
    }
    const dom = await this.tab.playwright.domSnapshot();
    const observed = parseStudioSnapshot({url, dom, visible: await visibleDom(this.tab), observedAt: new Date(this.clock()).toISOString()});
    this.lastObservation = observed;
    assertIdentity(intent, observed);
    return observed;
  }

  async _readScheduledDetail(intent, state) {
    if (state.visibility !== 'scheduled' || state.scheduledUtc) return state;
    if (state.saveEnabled !== false || state.dialogs.length)
      throw new Stop('schedule_detail_unavailable', 'Read schedule details only from a clean persisted edit page.');
    await (await this._freshControl(intent, 'button', 'Edit video visibility status')).click({timeoutMs: TIMEOUT_MS});
    const panelState = await this._read(intent, {navigate: false});
    const panel = this.tab.playwright.getByRole('dialog', {name: 'Select video privacy', exact: true});
    const dateControl = panel.locator('#datepicker-trigger');
    const timeInput = panel.getByRole('textbox');
    if (await panel.count() !== 1 || !await panel.isVisible() || await dateControl.count() !== 1
        || !await dateControl.isVisible() || await timeInput.count() !== 1 || !await timeInput.isVisible())
      throw new Stop('unknown_schedule_readback', 'Persisted schedule needs the documented dialog date button and one time textbox.');
    const dateText = await dateControl.innerText({timeoutMs: TIMEOUT_MS});
    const timeText = await timeInput.evaluate(el => el.value);
    const zoneText = await panel.innerText({timeoutMs: TIMEOUT_MS});
    const scheduledUtc = parseScheduleText(`${dateText} ${timeText} ${zoneText}`);
    if (!scheduledUtc) throw new Stop('schedule_readback_incomplete', 'The persisted date, time and GMT offset could not all be read.');
    const done = panel.getByRole('button', {name: 'Done', exact: true});
    if (await done.count() !== 1 || !await done.isVisible()) throw new Stop('unknown_done_control', 'The schedule readback panel has no known Done control.');
    await this._read(intent, {navigate: false});
    await done.click({timeoutMs: TIMEOUT_MS});
    const closed = await this._read(intent, {navigate: false});
    if (closed.saveEnabled !== false || closed.dialogs.length || closed.visibility !== 'scheduled')
      throw new Stop('readback_changed_page', 'Reading the persisted schedule unexpectedly changed pending page state.');
    return {...closed, scheduledUtc, scheduleDetails: {dateText, timeText, zoneText,
      observedAt: panelState.observedAt, dom: panelState.dom, domSha256: panelState.domSha256}};
  }

  async readVideoState(intent, options) {
    if (this.busy) throw new Stop('adapter_busy', 'Finish the current tab operation before reading another video.');
    validateIntent(intent, 'reconcile');
    return this._readScheduledDetail(intent, await this._read(intent, options));
  }

  async _run(operation, input, action) {
    const intent = {...input, operation};
    const receipt = {schema: RECEIPT_SCHEMA, ...createIntentBinding(intent),
      requestId: intent.requestId ?? null, entryId: intent.entryId ?? null, operation,
      channelId: intent.channelId ?? null, videoId: intent.videoId ?? null, caseKey: intent.caseKey ?? null,
      kind: intent.kind ?? null, slotUtc: intent.slotUtc ?? null, longFormVideoId: intent.longFormVideoId ?? null,
      artifactSha256: intent.artifactSha256 ?? null, releaseHash: intent.releaseHash ?? null,
      browserSurface: 'user_browser_supported_tab', status: 'blocked', code: null, message: null,
      changed: false, verified: false, persistedReadback: false, before: null, after: null,
      startedAt: new Date(this.clock()).toISOString()};
    const context = {intent, receipt, saveAttempted: false, phase: 'validation'};
    let ownsLock = false;
    try {
      if (operation === 'schedule' && intent.kind === 'short')
        throw new Stop('short_scheduling_not_deployed', 'Short scheduling is held until unattended public-full and Related-video dependency checks are deployed.', 'dependency_pending');
      if (input.operation && input.operation !== operation) throw new Stop('operation_mismatch', 'The adapter method must match the durable requested operation.');
      validateIntent(intent, operation, ['schedule', 'link_related'].includes(operation));
      if (!this._capable()) throw new Stop('browser_runtime_unavailable', 'A supported freshly claimed tab from Nathan\'s browser is unavailable.', 'capability_blocked');
      if (['schedule', 'link_related'].includes(operation) && typeof this.onCheckpoint !== 'function')
        throw new Stop('durable_checkpoint_required', 'Mutation requires a durable checkpoint callback that revalidates current approval and holds.');
      if (this.busy) throw new Stop('adapter_busy', 'This tab already has an in-flight operation; reconcile after it completes.');
      this.busy = true; ownsLock = true; this.lastObservation = null;
      await action(context);
    } catch (error) {
      receipt.status = context.saveAttempted ? 'attempted_outcome_unknown' : error.status ?? 'blocked';
      receipt.code = error.code ?? 'browser_operation_failed';
      receipt.message = String(error.message ?? error).slice(0, 1000);
      receipt.phase = context.phase;
      if (ownsLock && this.lastObservation) receipt.lastObservation = this.lastObservation;
      // Never save a second time after a transport error. The dispatcher must
      // reconcile this exact existing ID before deciding whether any retry is due.
      receipt.retry = context.saveAttempted ? 'reconcile_exact_video_before_retry' : 'inspect_evidence_before_retry';
    } finally {
      if (ownsLock) this.busy = false;
    }
    receipt.completedAt = new Date(this.clock()).toISOString();
    return receipt;
  }

  async _freshControl(intent, role, name) {
    const state = await this._read(intent, {navigate: false});
    const control = this.tab.playwright.getByRole(role, {name, exact: true});
    if (await control.count() !== 1 || !await control.isVisible())
      throw new Stop('unknown_studio_ui', `Expected one visible ${role} named ${JSON.stringify(name)}. Fresh DOM: ${state.domSha256}`);
    return control;
  }

  async _cleanBefore(context, {allowPublic = false} = {}) {
    const state = await this._readScheduledDetail(context.intent, await this._read(context.intent));
    context.receipt.before = state;
    if (state.dialogs.length || state.saveEnabled !== false)
      throw new Stop('unsaved_or_unknown_page', 'Start from a clean edit page with Save disabled and no open dialogs.');
    if (state.visibility === 'public' && !allowPublic) throw new Stop('already_public', 'This video is already public. Its release will not be moved or undone.');
    if (!(allowPublic ? ['private', 'scheduled', 'public'] : ['private', 'scheduled']).includes(state.visibility))
      throw new Stop('ineligible_visibility', `Observed visibility ${state.visibility} is not an existing private/scheduled upload.`);
    if (context.intent.approval?.mode === 'existing_video_schedule' && state.visibility !== 'scheduled')
      throw new Stop('timing_requires_existing_schedule', 'Timing-only authorization cannot schedule a merely private or draft video.');
    const expected = context.intent.expectedBefore;
    const expectedUtc = expected?.scheduledUtc == null ? null : new Date(expected.scheduledUtc).toISOString();
    const timingNoOp = context.intent.approval?.mode === 'existing_video_schedule'
      && state.visibility === 'scheduled' && state.scheduledUtc === new Date(context.intent.slotUtc).toISOString();
    if (!timingNoOp && expected && (expected.visibility !== state.visibility || expectedUtc !== state.scheduledUtc))
      throw new Stop('stale_precondition', 'Live visibility/schedule differs from the prepared intent; reconcile first.');
    return state;
  }

  async _saveAndRead(context, verify) {
    const {intent, receipt} = context;
    context.phase = 'save';
    const save = await this._freshControl(intent, 'button', 'Save');
    if (!await save.isEnabled()) throw new Stop('save_not_enabled', 'Studio did not expose a pending change to Save.');
    if (intent.operation === 'schedule') chicagoSlot(intent.slotUtc, this.clock());
    if (intent.kind === 'short' && +new Date(this.clock()) - +new Date(receipt.longFormObservation?.observedAt) > 300000)
      throw new Stop('stale_long_form_observation', 'Reconcile the full-video public dependency before saving; its observation is stale.');
    await this._checkpoint(context, 'before_save');
    const confirmedSave = await this._freshControl(intent, 'button', 'Save');
    if (!await confirmedSave.isEnabled()) throw new Stop('save_not_enabled', 'Pending page state changed during authorization revalidation.');
    // The checkpoint is awaited and can take time. Validate again immediately
    // before the only platform mutation, never just before that await.
    if (intent.operation === 'schedule') chicagoSlot(intent.slotUtc, this.clock());
    if (intent.kind === 'short' && +new Date(this.clock()) - +new Date(receipt.longFormObservation?.observedAt) > 300000)
      throw new Stop('stale_long_form_observation', 'The matching full-video public observation expired during authorization revalidation.');
    context.saveAttempted = true;
    await confirmedSave.click({timeoutMs: TIMEOUT_MS});
    let saved = false;
    for (let check = 0; check < this.maxSaveChecks; check++) {
      const state = await this._read(intent, {navigate: false});
      receipt.after = state;
      if (state.saveEnabled === false && !state.dialogs.length) { saved = true; break; }
      if (check + 1 < this.maxSaveChecks) await this.wait(1000);
    }
    if (!saved) throw new Stop('save_completion_unverified', 'Save completion was not observed within the bounded readback attempts.');
    context.phase = 'persisted_readback';
    receipt.after = await this._readScheduledDetail(intent, await this._read(intent, {navigate: false, reload: true}));
    if (receipt.after.saveEnabled !== false || receipt.after.dialogs.length || !verify(receipt.after))
      throw new Stop('persisted_readback_mismatch', 'The requested exact setting was not verified after reloading the edit page.');
    receipt.status = 'verified_success'; receipt.code = 'saved_and_reloaded';
    receipt.message = 'The exact requested setting persisted after Save and page reload.';
    receipt.changed = true; receipt.verified = true; receipt.persistedReadback = true;
  }

  async _checkpoint(context, phase) {
    const checkpoint = {schema: 'ttt.studio-checkpoint.v1', ...createIntentBinding(context.intent), phase,
      observedAt: new Date(this.clock()).toISOString(), before: context.receipt.before};
    const ack = await this.onCheckpoint(checkpoint);
    const checkedAt = +new Date(ack?.checkedAt), now = +new Date(this.clock());
    if (ack?.persisted !== true || ack?.approvalRevalidated !== true || ack?.intentDigest !== checkpoint.intentDigest
        || ack?.phase !== phase || !Number.isFinite(checkedAt) || checkedAt < +new Date(checkpoint.observedAt) - 1000
        || checkedAt > now + 30000 || now - checkedAt > 30000)
      throw new Stop('durable_checkpoint_unverified', 'Mutation needs a persisted exact-intent checkpoint and freshly revalidated approval/holds.');
  }

  async reconcile(intent) {
    return this._run('reconcile', intent, async context => {
      context.receipt.before = await this._read(context.intent);
      if (context.receipt.before.saveEnabled !== false || context.receipt.before.dialogs.length)
        throw new Stop('unsaved_or_unknown_page', 'Reconciliation requires a clean edit page.');
      context.receipt.after = await this._readScheduledDetail(context.intent, await this._read(context.intent, {navigate: false, reload: true}));
      context.receipt.status = 'verified_no_op'; context.receipt.code = 'observed_existing_video';
      context.receipt.verified = true; context.receipt.persistedReadback = true;
    });
  }

  async verifyPublic(intent) {
    return this._run('verify_public', intent, async context => {
      if (context.intent.kind === 'short') await this._publicLongForm(context);
      context.receipt.before = await this._read(context.intent);
      if (context.receipt.before.saveEnabled !== false || context.receipt.before.dialogs.length)
        throw new Stop('unsaved_or_unknown_page', 'Public verification requires a clean edit page.');
      context.receipt.after = await this._read(context.intent, {navigate: false, reload: true});
      if (context.receipt.after.visibility !== 'public')
        throw new Stop('long_form_not_public', 'The matching full video is not observed public yet.', 'dependency_pending');
      if (context.intent.kind === 'short' && context.receipt.after.relatedVideoId !== context.intent.longFormVideoId)
        throw new Stop('related_video_not_saved', 'The released Short does not expose the exact matching saved Related video.', 'dependency_pending');
      context.receipt.status = 'verified_no_op'; context.receipt.code = 'public_verified';
      context.receipt.verified = true; context.receipt.persistedReadback = true;
    });
  }

  async _publicLongForm(context) {
    const {intent, receipt} = context;
    const fullIntent = {...intent, videoId: intent.longFormVideoId};
    let full = await this._read(fullIntent);
    if (full.saveEnabled !== false || full.dialogs.length)
      throw new Stop('unsaved_long_form_page', 'The matching full video has unsaved or unknown UI state.');
    full = await this._read(fullIntent, {navigate: false, reload: true});
    receipt.longFormObservation = full;
    if (full.visibility !== 'public')
      throw new Stop('long_form_not_public', 'The exact matching full video must be public before this Short is scheduled or linked.', 'dependency_pending');
    return full;
  }

  async scheduleExisting(input) {
    return this._run('schedule', input, async context => {
      const {intent, receipt} = context;
      const slot = chicagoSlot(intent.slotUtc, this.clock()); receipt.requested = slot;
      if (intent.kind === 'short') await this._publicLongForm(context);
      const before = await this._cleanBefore(context);
      const timingOnly = intent.approval.mode === 'existing_video_schedule';
      if (timingOnly && before.visibility !== 'scheduled')
        throw new Stop('timing_requires_existing_schedule', 'Timing-only authorization cannot schedule a merely private or draft video.');
      if (intent.kind === 'short' && before.relatedVideoId !== intent.longFormVideoId)
        throw new Stop('related_video_not_saved', 'Persist the exact matching Related video before scheduling this Short.', 'dependency_pending');
      if (before.visibility === 'scheduled' && before.scheduledUtc === slot.utc) {
        receipt.after = await this._readScheduledDetail(intent, await this._read(intent, {navigate: false, reload: true}));
        if (receipt.after.scheduledUtc !== slot.utc || receipt.after.visibility !== 'scheduled'
            || receipt.after.saveEnabled !== false || receipt.after.dialogs.length
            || (intent.kind === 'short' && receipt.after.relatedVideoId !== intent.longFormVideoId))
          throw new Stop('reconciliation_changed', 'Schedule changed during no-op verification.');
        receipt.status = 'verified_no_op'; receipt.code = 'schedule_already_matches';
        receipt.verified = true; receipt.persistedReadback = true; return;
      }
      if (timingOnly) await this._checkpoint(context, 'before_timing_edit');
      context.phase = 'visibility_panel';
      await (await this._freshControl(intent, 'button', 'Edit video visibility status')).click({timeoutMs: TIMEOUT_MS});
      const panel = this.tab.playwright.getByRole('dialog', {name: 'Select video privacy', exact: true});
      await this._read(intent, {navigate: false});
      if (await panel.count() !== 1 || !await panel.isVisible()) throw new Stop('unknown_visibility_panel', 'The observed Select video privacy dialog is unavailable.');
      const scheduled = panel.getByRole('radio', {name: 'Schedule', exact: true});
      // Existing Scheduled panels can already expose their date and time. Other
      // visibility modes require the observed Schedule radio, never Public.
      const dateControl = panel.locator('#datepicker-trigger');
      if (await dateControl.count() !== 1 || !await dateControl.isVisible()) {
        if (await scheduled.count() !== 1 || !await scheduled.isVisible()) throw new Stop('unknown_schedule_control', 'A visible Schedule radio/date control is required.');
        await scheduled.click({timeoutMs: TIMEOUT_MS});
        await this._read(intent, {navigate: false});
      }
      if (await dateControl.count() !== 1 || !await dateControl.isVisible()) throw new Stop('unknown_date_control', 'Studio did not expose its documented #datepicker-trigger.');
      const currentDate = await dateControl.innerText({timeoutMs: TIMEOUT_MS});
      if (dateFromText(currentDate) && currentDate.trim() !== slot.dateLabel) {
        await dateControl.click({timeoutMs: TIMEOUT_MS});
        const fresh = await this._read(intent, {navigate: false});
        const dateField = this.tab.playwright.getByRole('textbox', {name: /date/i});
        if (await dateField.count() !== 1 || !await dateField.isVisible())
          throw new Stop('unknown_date_picker', `Inspect the open date picker for a uniquely labelled date textbox. Fresh DOM: ${fresh.domSha256}`);
        await dateField.fill(slot.dateLabel, {timeoutMs: TIMEOUT_MS});
        await this._read(intent, {navigate: false});
        await dateField.press('Enter', {timeoutMs: TIMEOUT_MS});
        await this._read(intent, {navigate: false});
      } else if (!dateFromText(currentDate)) throw new Stop('unreadable_current_date', 'The existing date cannot be verified.');
      context.phase = 'time_option';
      const timeInput = panel.getByRole('textbox');
      if (await timeInput.count() !== 1 || !await timeInput.isVisible()) throw new Stop('unknown_time_control', 'Expected one visible schedule time textbox after the date picker closed.');
      await timeInput.click({timeoutMs: TIMEOUT_MS});
      const timeState = await this._read(intent, {navigate: false});
      const option = this.tab.playwright.getByRole('option', {name: slot.timeLabel, exact: true});
      if (await option.count() !== 1 || !await option.isVisible()) throw new Stop('unknown_time_option', `Select the visible ${slot.timeLabel} list option. Fresh DOM: ${timeState.domSha256}`);
      await option.click({timeoutMs: TIMEOUT_MS});
      const selected = await this._read(intent, {navigate: false});
      const panelText = await panel.innerText({timeoutMs: TIMEOUT_MS});
      const selectedTime = await timeInput.evaluate(el => el.value);
      const selectedDate = await dateControl.innerText({timeoutMs: TIMEOUT_MS});
      if (parseScheduleText(`${selectedDate} ${selectedTime} ${panelText}`) !== slot.utc || offsetMinutes(panelText) !== slot.offsetMinutes)
        throw new Stop('schedule_preview_mismatch', `Date, selected time and displayed timezone do not match the authorized instant. Fresh DOM: ${selected.domSha256}`);
      // Recheck the instant immediately before the save sequence.
      chicagoSlot(intent.slotUtc, this.clock());
      const done = panel.getByRole('button', {name: 'Done', exact: true});
      if (await done.count() !== 1 || !await done.isVisible()) throw new Stop('unknown_done_control', 'Expected a visible Done button in the privacy dialog.');
      await done.click({timeoutMs: TIMEOUT_MS});
      await this._read(intent, {navigate: false});
      await this._saveAndRead(context, state => state.visibility === 'scheduled' && state.scheduledUtc === slot.utc
        && (intent.kind !== 'short' || state.relatedVideoId === intent.longFormVideoId));
    });
  }

  async setRelatedVideo(input) {
    return this._run('link_related', input, async context => {
      const {intent, receipt} = context;
      if (intent.kind !== 'short') throw new Stop('short_required', 'Only a Short can receive the paired Related video.');
      receipt.requested = {relatedVideoId: intent.longFormVideoId};
      await this._publicLongForm(context);
      const before = await this._cleanBefore(context, {allowPublic: true});
      if (before.relatedVideoId === intent.longFormVideoId) {
        receipt.after = await this._read(intent, {navigate: false, reload: true});
        if (receipt.after.relatedVideoId !== intent.longFormVideoId || receipt.after.saveEnabled !== false || receipt.after.dialogs.length)
          throw new Stop('reconciliation_changed', 'Related video changed during verification.');
        receipt.status = 'verified_no_op'; receipt.code = 'related_video_already_matches'; receipt.verified = true; receipt.persistedReadback = true; return;
      }
      if (!before.relatedKnown) throw new Stop('related_state_unverified', 'Current Related video is not exposed as an exact ID or explicit None.');
      const related = this.tab.playwright.getByRole('button', {name: /^Related video(?:\s|$)/});
      await this._read(intent, {navigate: false});
      if (await related.count() !== 1 || !await related.isVisible()) throw new Stop('unknown_related_control', 'Expected one visible Related video button.');
      context.phase = 'related_picker';
      await related.click({timeoutMs: TIMEOUT_MS});
      const picker = await this._read(intent, {navigate: false});
      // Inspect visible result links and their semantic option container. No
      // title matching, hidden data, arbitrary CSS guessing or private requests.
      const candidates = await this.tab.playwright.evaluate(() => [...document.querySelectorAll('[role="option"]')]
        .filter(el => el.getClientRects().length && getComputedStyle(el).visibility !== 'hidden')
        .map(el => ({name: el.getAttribute('aria-label') || el.innerText.trim(), links: [...el.querySelectorAll('a[href]')]
          .filter(a => a.getClientRects().length).map(a => a.href)})));
      const exact = candidates.filter(c => c.links.some(url => videoIdFromUrl(url) === intent.longFormVideoId));
      if (exact.length !== 1 || !exact[0].name)
        throw new Stop('related_picker_identity_unavailable', `The picker needs one visible semantic option exposing the exact full-video ID; title-only results cannot establish identity. Fresh DOM: ${picker.domSha256}`, 'dependency_pending');
      const target = this.tab.playwright.getByRole('option', {name: exact[0].name, exact: true});
      if (await target.count() !== 1 || !await target.isVisible()) throw new Stop('ambiguous_related_option', 'The exact-ID related option does not have a unique visible locator.');
      await this._read(intent, {navigate: false});
      await target.click({timeoutMs: TIMEOUT_MS});
      const selected = await this._read(intent, {navigate: false});
      if (selected.dialogs.length) throw new Stop('unknown_picker_confirmation', 'Picker confirmation controls differ from the supported immediate-selection UI; inspect before saving.');
      if (selected.relatedVideoId !== intent.longFormVideoId) throw new Stop('related_preview_mismatch', 'The chosen exact full-video ID is not exposed in the pending edit.');
      await this._saveAndRead(context, state => state.relatedVideoId === intent.longFormVideoId);
    });
  }
}
