// Fast Studio pull: every video's lifetime retention curve + headline numbers in ~10 s.
// Read-only. Runs inside a signed-in studio.youtube.com tab via javascript_tool.
// See tools/audience/fast_pull.md for the 4 steps. This file holds the two snippets.

// ---- SNIPPET 1 (run right after navigating to https://studio.youtube.com/) ----
// Keeps Studio's own request headers in page memory (never printed or saved) and
// clicks into Channel analytics, which makes Studio send yta_web/get_cards
// with its signed headers.
(async () => {
  Object.defineProperty(document, 'visibilityState', {get: () => 'visible', configurable: true});
  Object.defineProperty(document, 'hidden', {get: () => false, configurable: true});
  window.requestAnimationFrame = cb => setTimeout(() => cb(performance.now()), 16);
  document.dispatchEvent(new Event('visibilitychange'));
  if (!window.__fpHooked) {
    window.__fpHooked = 1;
    const P = XMLHttpRequest.prototype, oo = P.open, sh = P.setRequestHeader, os = P.send;
    P.open = function (m, u) { this.__u = u; this.__h = {}; return oo.apply(this, arguments); };
    P.setRequestHeader = function (k, v) { this.__h[k] = v; return sh.apply(this, arguments); };
    P.send = function (b) {
      if (/youtubei\/v1\/yta_web\/get_cards/.test(this.__u || '') && typeof b === 'string') {
        window.__fpHdr = this.__h; window.__fpBody = JSON.parse(b);
      }
      return os.apply(this, arguments);
    };
  }
  const S = ms => new Promise(r => setTimeout(r, ms));
  const nav = t => [...document.querySelectorAll('tp-yt-paper-icon-item, a')].find(e => e.innerText?.trim() === t)?.click();
  nav('Analytics');
  for (let i = 0; i < 15 && !window.__fpHdr; i++) await S(1000);
  if (location.pathname.startsWith('/channel/')) window.__fpChannel = location.pathname.split('/')[2];
  return window.__fpHdr ? 'headers captured' : 'NOT captured - click a video in Top content and rerun the wait';
})();

// ---- SNIPPET 2 (same tab, right after snippet 1) ----
// Lists every video on the channel, pulls 3 analytics cards per public video
// (6 in parallel), and writes one compact line per video into an <article>
// for get_page_text.
(async () => {
  const call = async (path, body) => {
    const r = await fetch(path, {method: 'POST', credentials: 'include', headers: window.__fpHdr, body: JSON.stringify(body)});
    return {status: r.status, j: await r.json().catch(() => null)};
  };
  const ctx = window.__fpBody.context;
  const base = window.__fpBody;
  const NEVER = {autoUpdateInterval: 'ANALYTICS_AUTO_UPDATE_INTERVAL_NEVER', failureMode: 'ANALYTICS_CARD_FAILURE_MODE_HIDE'};
  const CFG = [
    {...NEVER, audienceRetentionHighlightsCardConfig: {}},                                        // 100-point curve + avd/avp/views
    {...NEVER, stackedBarCardConfig: {metric: 'SHORTS_FEED_IMPRESSIONS_VTR', isDetailScreen: false}}, // Shorts "stayed to watch"
    {...NEVER, keyMetricCardConfig: {timePeriod: {}, metricTabConfigs: [
      {metric: 'VIDEO_THUMBNAIL_IMPRESSIONS'}, {metric: 'VIDEO_THUMBNAIL_IMPRESSIONS_VTR'},
      {metric: 'EXTERNAL_VIEWS'}, {metric: 'AVERAGE_WATCH_TIME'}]}},
  ];
  const mk = id => {
    const b = JSON.parse(JSON.stringify(base));
    b.screenConfig.entity = {videoId: id};
    b.screenConfig.timePeriod = {referencePoint: 'TIME_PERIOD_REFERENCE_POINT_SINCE_PUBLISH',
      timePeriodType: 'ANALYTICS_TIME_PERIOD_TYPE_SINCE_PUBLISH', entity: {videoId: id}}; // lifetime
    b.cardConfigs = CFG;
    return b;
  };
  const T0 = performance.now();
  const channelId = window.__fpChannel || base.screenConfig?.entity?.channelId;
  let vids = [], tok = null, pages = 0;
  do {
    const lb = {context: ctx, filter: {and: {operands: [{channelIdIs: {value: channelId}}]}},
      order: 'VIDEO_ORDER_DISPLAY_TIME_DESC', pageSize: 50,
      mask: {videoId: true, title: true, lengthSeconds: true, timePublishedSeconds: true, privacy: true, contentType: true}};
    if (tok) lb.pageToken = tok;
    const {status, j} = await call('/youtubei/v1/creator/list_creator_videos?alt=json', lb);
    if (status !== 200) return 'list failed ' + status;
    vids.push(...(j.videos || [])); tok = j.nextPageToken; pages++;
  } while (tok && pages < 40);
  const T1 = performance.now();
  const pub = vids.filter(v => v.privacy === 'VIDEO_PRIVACY_PUBLIC');
  const lines = [];
  const one = async v => {
    const {status, j} = await call('/youtubei/v1/yta_web/get_cards?alt=json', mk(v.videoId));
    if (status !== 200) { lines.push('#ERR ' + v.videoId + ' ' + status); return; }
    const cards = j.cards || [];
    const vd = cards.find(c => c.audienceRetentionHighlightsCardData)?.audienceRetentionHighlightsCardData?.videosData?.[0] || {};
    const stayed = cards.find(c => c.stackedBarCardData)?.stackedBarCardData?.overviewCardData?.values?.[0];
    const km = {};
    (cards.find(c => c.keyMetricCardData)?.keyMetricCardData?.keyMetricTabs || [])
      .forEach(t => { km[t.primaryContent?.metric] = t.primaryContent?.total; });
    const short = (v.contentType || '').includes('SHORTS');
    lines.push([v.videoId, short ? 'S' : 'L', v.lengthSeconds, v.timePublishedSeconds,
      vd.metricTotals?.views, vd.metricTotals?.avgViewDurationMillis,
      Math.round((vd.metricTotals?.avgPercentageWatched || 0) * 1000) / 10,
      short ? (stayed ?? '') : '', km.VIDEO_THUMBNAIL_IMPRESSIONS ?? '', km.VIDEO_THUMBNAIL_IMPRESSIONS_VTR ?? '',
      (vd.retentionValues || []).map(x => Math.round(x * 10) / 10).join(','),
      (v.title || '').replace(/\|/g, '/')].join('|'));
  };
  for (let i = 0; i < pub.length; i += 6) await Promise.all(pub.slice(i, i + 6).map(one));
  const T2 = performance.now();
  const head = '#' + JSON.stringify({listMs: Math.round(T1 - T0), cardsMs: Math.round(T2 - T1),
    nList: vids.length, nPub: pub.length, at: new Date().toISOString()});
  const text = head + '\n' + lines.join('\n');
  window.__fpText = text;
  while (document.body.firstChild) document.body.removeChild(document.body.firstChild);
  const art = document.createElement('article'), pre = document.createElement('pre');
  art.appendChild(pre); document.body.appendChild(art); pre.textContent = text;
  return head + ' chars=' + text.length;
})();
