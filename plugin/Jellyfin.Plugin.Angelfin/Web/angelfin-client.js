/*
 * Angelfin client - per-user content filtering for the Jellyfin web client.
 *
 * Sniffs the currently playing item, asks the server which ranges THIS user wants
 * enforced (GET /Angelfin/Active/{itemId}?userId=), then during playback mutes audio
 * over mute ranges and seeks past skip ranges. Adds a floating settings button so each
 * user sets their own preferences. Enforcement is client-side, so this is a soft filter.
 *
 * Load it by adding the following to the web client (via the File Transformation or
 * JellyfinEnhanced custom-JS feature, or index.html):
 *   <script defer src="/Angelfin/client.js"></script>
 */
(function () {
  if (window.__angelfinLoaded) return;
  window.__angelfinLoaded = true;
  var log = function () { try { console.log.apply(console, ['[Angelfin]'].concat([].slice.call(arguments))); } catch (e) {} };

  function ac() { return window.ApiClient; }
  function token() { try { return ac().accessToken(); } catch (e) { return ''; } }
  function userId() { try { return ac().getCurrentUserId(); } catch (e) { return ''; } }
  function server() { try { return ac().serverAddress(); } catch (e) { return ''; } }

  // --- learn the currently playing item id by watching network requests ---
  var currentItemId = null;
  var reItem = /\/(?:Videos|Items)\/([0-9a-f]{32})\b/i;
  function note(url) { try { var m = url && url.match(reItem); if (m) { if (currentItemId !== m[1]) { currentItemId = m[1]; loadedFor = null; } } } catch (e) {} }

  var origFetch = window.fetch;
  if (origFetch) {
    window.fetch = function (input) {
      try { note(typeof input === 'string' ? input : (input && input.url)); } catch (e) {}
      return origFetch.apply(this, arguments);
    };
  }
  var origOpen = XMLHttpRequest.prototype.open;
  XMLHttpRequest.prototype.open = function (method, url) {
    note(url);
    return origOpen.apply(this, arguments);
  };

  // --- active ranges for the current item ---
  var ranges = [];
  var loadedFor = null;
  var savedMuted = null;

  function loadFor(itemId) {
    if (!itemId || itemId === loadedFor) return;
    loadedFor = itemId;
    ranges = [];
    var url = server() + '/Angelfin/Active/' + itemId + '?userId=' + encodeURIComponent(userId()) + '&api_key=' + encodeURIComponent(token());
    origFetch(url).then(function (r) { return r.ok ? r.json() : []; })
      .then(function (data) { ranges = data || []; log('loaded', ranges.length, 'range(s) for', itemId); })
      .catch(function (e) { log('load failed', e); });
  }

  function enforce(video) {
    if (!ranges.length) return;
    var tMs = video.currentTime * 1000;
    // skips first
    for (var i = 0; i < ranges.length; i++) {
      var s = ranges[i];
      if (s.action === 'skip' && tMs >= s.startMs && tMs < s.endMs - 60) {
        video.currentTime = (s.endMs / 1000) + 0.05;
        return;
      }
    }
    // mutes
    var inMute = false;
    for (var j = 0; j < ranges.length; j++) {
      var m = ranges[j];
      if (m.action === 'mute' && tMs >= m.startMs && tMs < m.endMs) { inMute = true; break; }
    }
    if (inMute) {
      if (savedMuted === null) savedMuted = video.muted;
      video.muted = true;
    } else if (savedMuted !== null) {
      video.muted = savedMuted;
      savedMuted = null;
    }
  }

  function loop() {
    var v = document.querySelector('video');
    if (v) {
      if (currentItemId) loadFor(currentItemId);
      if (!v.paused) enforce(v);
    }
    requestAnimationFrame(loop);
  }
  requestAnimationFrame(loop);

  // ----------------------------- settings UI -----------------------------
  var CATS = [
    ['filterLanguage', 'Language / profanity'],
    ['filterSexNudity', 'Sex / nudity'],
    ['filterViolence', 'Violence / gore'],
    ['filterSubstances', 'Alcohol / drugs'],
    ['filterMisc', 'Miscellaneous']
  ];

  function api(method, path, body) {
    var opts = { method: method, headers: { 'X-Emby-Token': token() } };
    if (body) { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body); }
    return origFetch(server() + path, opts);
  }

  function openSettings() {
    api('GET', '/Angelfin/Preferences?userId=' + encodeURIComponent(userId()))
      .then(function (r) { return r.json(); })
      .then(showModal)
      .catch(function () { showModal({ userId: userId(), mute: true, skip: true, severityThreshold: 1, filterLanguage: true, filterSexNudity: true, filterViolence: true, filterSubstances: false, filterMisc: false }); });
  }

  function showModal(p) {
    var back = document.createElement('div');
    back.style.cssText = 'position:fixed;inset:0;background:rgba(0,0,0,.6);z-index:100000;display:flex;align-items:center;justify-content:center;';
    var box = document.createElement('div');
    box.style.cssText = 'background:#101010;color:#fff;padding:24px 28px;border-radius:12px;min-width:300px;max-width:90vw;font-family:inherit;box-shadow:0 8px 40px rgba(0,0,0,.6);';
    var html = '<h2 style="margin:0 0 16px;font-size:20px;">🛡️ Angelfin filtering</h2>';
    html += row('mute', 'Mute filtered audio', p.mute);
    html += row('skip', 'Skip filtered scenes', p.skip);
    html += '<hr style="border-color:#333;margin:14px 0;">';
    for (var i = 0; i < CATS.length; i++) html += row(CATS[i][0], CATS[i][1], p[CATS[i][0]]);
    html += '<div style="margin-top:14px;">Minimum severity: <b id="af-sevval">' + p.severityThreshold + '</b><br>'
      + '<input id="af-sev" type="range" min="1" max="5" value="' + p.severityThreshold + '" style="width:100%;"></div>';
    html += '<div style="margin-top:20px;text-align:right;">'
      + '<button id="af-cancel" style="margin-right:8px;padding:8px 14px;border-radius:6px;border:1px solid #444;background:transparent;color:#fff;cursor:pointer;">Cancel</button>'
      + '<button id="af-save" style="padding:8px 16px;border-radius:6px;border:0;background:#00a4dc;color:#fff;cursor:pointer;">Save</button></div>';
    box.innerHTML = html;
    back.appendChild(box);
    document.body.appendChild(back);

    box.querySelector('#af-sev').addEventListener('input', function () { box.querySelector('#af-sevval').textContent = this.value; });
    box.querySelector('#af-cancel').addEventListener('click', function () { back.remove(); });
    back.addEventListener('click', function (e) { if (e.target === back) back.remove(); });
    box.querySelector('#af-save').addEventListener('click', function () {
      var out = { userId: userId(), severityThreshold: parseInt(box.querySelector('#af-sev').value, 10) };
      out.mute = box.querySelector('#af-mute').checked;
      out.skip = box.querySelector('#af-skip').checked;
      for (var i = 0; i < CATS.length; i++) out[CATS[i][0]] = box.querySelector('#af-' + CATS[i][0]).checked;
      api('POST', '/Angelfin/Preferences', out).then(function () {
        loadedFor = null; // force reload with new prefs
        back.remove();
        log('preferences saved');
      });
    });
  }

  function row(id, label, checked) {
    return '<label style="display:flex;align-items:center;gap:10px;padding:5px 0;cursor:pointer;">'
      + '<input id="af-' + id + '" type="checkbox" ' + (checked ? 'checked' : '') + '>'
      + '<span>' + label + '</span></label>';
  }

  function addButton() {
    if (document.getElementById('af-btn')) return;
    var b = document.createElement('button');
    b.id = 'af-btn';
    b.title = 'Angelfin filtering';
    b.textContent = '🛡️';
    b.style.cssText = 'position:fixed;bottom:16px;right:16px;z-index:99999;width:44px;height:44px;border-radius:50%;border:0;background:#00a4dc;color:#fff;font-size:20px;cursor:pointer;box-shadow:0 2px 10px rgba(0,0,0,.5);';
    b.addEventListener('click', openSettings);
    document.body.appendChild(b);
  }
  setInterval(addButton, 1500);

  log('client ready');
})();
