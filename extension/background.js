// PIXORA extension - made by div0ah
const MEDIA_EXT = /\.(m3u8|mpd|mp4|webm|mkv|flv|m4v|mov|mp3|m4a)(\?|#|$)/i;
const MEDIA_TYPE = /^(video\/|audio\/|application\/(vnd\.apple\.mpegurl|x-mpegurl|dash\+xml))/i;
const SKIP = /(googlevideo\.com\/videoplayback|\.m4s(\?|$)|\/(seg|segment|chunk|frag)[-_]?\d)/i;
const MIN_SIZE = 150000; // ignore tiny clips/ads/thumbnails (playlists are exempt)

// Referer/Origin of each media request (in memory, keyed by requestId)
const reqHeaders = new Map();

async function getAll() {
  const { media = {} } = await chrome.storage.session.get("media");
  return media;
}

async function addMedia(tabId, url, type, size, referer) {
  if (tabId < 0 || SKIP.test(url)) return;
  const media = await getAll();
  const list = media[tabId] || [];
  const existing = list.find((m) => m.url === url);
  if (existing) {
    existing.ts = Date.now();
    existing.referer = referer || existing.referer || "";
    if (size) existing.size = size;
    media[tabId] = list;
    await chrome.storage.session.set({ media });
    return;
  }
  const isPlaylist = /m3u8|mpd|mpegurl|dash/i.test(url + type);
  if (!isPlaylist && size && size < MIN_SIZE) return;
  list.unshift({ url, type, size, referer: referer || "", ts: Date.now() });
  // playlists first, then biggest files
  list.sort((a, b) => rank(b) - rank(a));
  media[tabId] = list.slice(0, 20);
  await chrome.storage.session.set({ media });
  const { showBadge = true } = await chrome.storage.local.get("showBadge");
  chrome.action.setBadgeBackgroundColor({ tabId, color: "#7c5cff" });
  chrome.action.setBadgeText({ tabId, text: showBadge ? String(media[tabId].length) : "" });
}

function rank(m) {
  if (/m3u8|mpegurl/i.test(m.url + m.type)) return 3e12;
  if (/mpd|dash/i.test(m.url + m.type)) return 2e12;
  return m.size || 0;
}

chrome.webRequest.onSendHeaders.addListener(
  (d) => {
    if (!MEDIA_EXT.test(d.url)) return;
    const h = {};
    for (const x of d.requestHeaders || []) h[x.name.toLowerCase()] = x.value || "";
    reqHeaders.set(d.requestId, h["referer"] || h["origin"] || "");
    if (reqHeaders.size > 300) reqHeaders.delete(reqHeaders.keys().next().value);
  },
  { urls: ["<all_urls>"] },
  ["requestHeaders", "extraHeaders"]
);

chrome.webRequest.onHeadersReceived.addListener(
  (d) => {
    if (d.statusCode >= 400) return;
    const h = {};
    for (const x of d.responseHeaders || []) h[x.name.toLowerCase()] = x.value || "";
    const type = h["content-type"] || "";
    const size = parseInt(h["content-length"] || "0", 10);
    if (MEDIA_TYPE.test(type) || (MEDIA_EXT.test(d.url) && !/text\/html/i.test(type))) {
      addMedia(d.tabId, d.url, type, size, reqHeaders.get(d.requestId));
    }
  },
  { urls: ["<all_urls>"], types: ["media", "xmlhttprequest", "other"] },
  ["responseHeaders"]
);

// reset the list when a tab navigates to a new page
chrome.tabs.onUpdated.addListener(async (tabId, info) => {
  if (info.status === "loading") {
    const media = await getAll();
    delete media[tabId];
    await chrome.storage.session.set({ media });
    chrome.action.setBadgeText({ tabId, text: "" });
  }
});
chrome.tabs.onRemoved.addListener(async (tabId) => {
  const media = await getAll();
  delete media[tabId];
  await chrome.storage.session.set({ media });
});

// ---- talk to the desktop app ----
async function findAppPort() {
  const { port = 8765 } = await chrome.storage.local.get("port");
  const ports = [port, ...Array.from({ length: 21 }, (_, i) => 8765 + i).filter((p) => p !== port)];
  for (const candidate of ports) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 220);
    try {
      const r = await fetch(`http://127.0.0.1:${candidate}/api/ping`, { signal: controller.signal, cache: "no-store" });
      const j = await r.json();
      if (r.ok && j.app === "PIXORA" && Number.isInteger(j.pid)) {
        await chrome.storage.local.set({ port: candidate });
        return candidate;
      }
    } catch (_) {
    } finally {
      clearTimeout(timeout);
    }
  }
  throw new Error("PIXORA is not running");
}

async function send(action, payload) {
  const port = await findAppPort();
  const { bridgeToken = "" } = await chrome.storage.local.get("bridgeToken");
  if (!bridgeToken) throw new Error("Open Settings → Security and pair this extension with the PIN shown in PIXORA.");
  const r = await fetch(`http://127.0.0.1:${port}/api/add`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-PIXORA-Extension": bridgeToken },
    body: JSON.stringify({ ...payload, action }),
  });
  const result = await r.json();
  if (!r.ok || !result.ok) throw new Error(result.error || "PIXORA rejected this request");
  return result;
}

async function candidatesFor(tab) {
  if (!tab) return [];
  const media = await getAll();
  return (media[tab.id] || []).slice(0, 8).map((m) => ({
    url: m.url, type: m.type, referer: m.referer || tab.url,
  }));
}

// ---- right-click menu ----
chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.removeAll(() => {
    const ctx = ["page", "link", "video", "audio"];
    chrome.contextMenus.create({ id: "pixora", title: "PIXORA", contexts: ctx });
    chrome.contextMenus.create({ id: "quick_play", parentId: "pixora", title: "Play Internally", contexts: ctx });
    chrome.contextMenus.create({ id: "play", parentId: "pixora", title: "Play in VLC", contexts: ctx });
    chrome.contextMenus.create({ id: "download", parentId: "pixora", title: "Download", contexts: ctx });
    chrome.contextMenus.create({ id: "none", parentId: "pixora", title: "Share", contexts: ctx });
  });
});

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  const pageUrl = info.pageUrl || (tab && tab.url) || "";
  const target = info.srcUrl || info.linkUrl || pageUrl;
  if (!target) return;
  const isMedia = !!info.srcUrl && /^https?:/i.test(info.srcUrl);
  const isLink = !!info.linkUrl && !isMedia;
  send(info.menuItemId, {
    title: (tab && tab.title) || info.linkText || target,
    page: isMedia ? pageUrl : target,
    media: isMedia ? info.srcUrl : "",
    referer: pageUrl,
    ua: self.navigator?.userAgent || "",
    candidates: isLink ? [] : await candidatesFor(tab),
  }).catch(() => {});
});
