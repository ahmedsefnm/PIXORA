// PIXORA extension popup - made by div0ah
const $ = (selector) => document.querySelector(selector);
let tab = null;
let detected = [];
let appPort = 8765;
let sitePattern = "";
let siteGranted = false;
let connected = false;

const views = {
  Video: "Send this page to PIXORA.",
  General: "Manage the local app connection.",
  Appearance: "Set the PIXORA extension theme.",
  Notifications: "Choose which status appears on the extension icon.",
  Security: "Pair your browser privately and manage site access.",
};

function setPage(name) {
  document.querySelectorAll(".nav").forEach((button) => button.classList.toggle("active", button.dataset.page === name));
  document.querySelectorAll(".content").forEach((view) => { view.hidden = view.id !== `view-${name}`; });
  $("#heading").textContent = name;
  $("#subtitle").textContent = views[name];
}

function message(text, ok = true, shareLinks = []) {
  const box = $("#msg");
  box.replaceChildren(document.createTextNode(text));
  box.className = `msg ${ok ? "ok" : "error"}`;
  if (typeof shareLinks === "string") shareLinks = shareLinks ? [{ name: "Link", url: shareLinks }] : [];
  shareLinks.forEach((item) => {
    const button = document.createElement("button");
    button.className = "sharecopy";
    button.textContent = `Copy ${item.name}`;
    button.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(item.url); message(`${item.name} link copied`); }
      catch (_) { message("Clipboard access was blocked by the browser", false); }
    });
    box.append(button);
  });
}

function checkedPort(value) {
  const port = Number.parseInt(value, 10);
  return Number.isInteger(port) && port >= 1024 && port <= 65535 ? port : 8765;
}

async function ping() {
  const stored = await chrome.storage.local.get("port");
  const preferred = checkedPort(stored.port || appPort);
  const ports = [preferred, ...Array.from({ length: 21 }, (_, i) => 8765 + i).filter((port) => port !== preferred)];
  for (const port of ports) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 280);
    try {
      const response = await fetch(`http://127.0.0.1:${port}/api/ping`, {
        signal: controller.signal, cache: "no-store", redirect: "error",
      });
      const result = await response.json();
      if (response.ok && result.app === "PIXORA" && Number.isInteger(result.pid)) {
        appPort = port;
        connected = true;
        await chrome.storage.local.set({ port });
        $("#port").value = String(port);
        $("#conn").textContent = "PIXORA connected";
        $("#conn").className = "conn ok";
        return true;
      }
    } catch (_) {
      // Try the next local port; no remote host is queried.
    } finally {
      clearTimeout(timer);
    }
  }
  connected = false;
  $("#conn").textContent = "PIXORA unavailable";
  $("#conn").className = "conn error";
  return false;
}

async function localApi(path, options = {}, requirePair = true) {
  if (!connected && !(await ping())) throw new Error("PIXORA is not running. Open the desktop app and retry.");
  const stored = await chrome.storage.local.get("bridgeToken");
  const token = stored.bridgeToken || "";
  if (requirePair && !token) throw new Error("Pair this extension in Settings → Security first.");
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  if (requirePair) headers["X-PIXORA-Extension"] = token;
  const response = await fetch(`http://127.0.0.1:${appPort}${path}`, {
    ...options, headers, cache: "no-store", redirect: "error",
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || `PIXORA request failed (${response.status})`);
  return result;
}

function pagePayload() {
  return {
    title: tab?.title || "Current page", page: tab?.url || "", media: "",
    referer: tab?.url || "", ua: navigator.userAgent,
    candidates: detected.slice(0, 8).map((media) => ({
      url: media.url, type: media.type, referer: media.referer || tab?.url || "", ts: media.ts,
    })),
  };
}

function mediaPayload(media) {
  return {
    title: tab?.title || "Video", page: tab?.url || "", media: media.url,
    referer: media.referer || tab?.url || "", ua: navigator.userAgent, captured_at: media.ts,
  };
}

async function send(action, payload) {
  try {
    if (action === "download") payload = { ...payload, download_format: $("#downloadFormat").value };
    const result = await localApi("/api/add", {
      method: "POST", body: JSON.stringify({ ...payload, action }),
    });
    const labels = {
      play: "Opening the VLC desktop player…",
      quick_play: "Opening the PIXORA internal player…",
      download: "Download started. Progress is in PIXORA.",
      none: "Share link ready.",
    };
    message(action === "none" && !(result.share_links || []).length
      ? "Enable phone sharing in PIXORA Settings first."
      : (labels[action] || "Sent to PIXORA"), true,
    action === "none" ? (result.share_links || []) : []);
    if (action === "download") watchDownload(result.id);
    return result;
  } catch (error) {
    message(error.message || "Could not reach PIXORA", false);
    return null;
  }
}

async function watchDownload(id) {
  for (let attempt = 0; attempt < 120; attempt += 1) {
    await new Promise((resolve) => setTimeout(resolve, 2000));
    try {
      const result = await localApi(`/api/extension/status?id=${encodeURIComponent(id)}`);
      if (result.status === "downloaded") { message("Download complete. Open Downloads in PIXORA."); return; }
      if (result.failed || String(result.status).startsWith("error:")) { message("Download failed. Open Activity in PIXORA for details.", false); return; }
    } catch (error) {
      if (/pair this extension/i.test(error.message)) { message(error.message, false); return; }
    }
  }
}

function shortUrl(value) {
  try { const url = new URL(value); return `${url.hostname}${url.pathname.slice(-42)}`; }
  catch (_) { return "Detected video"; }
}

function renderStreams() {
  const box = $("#list");
  box.replaceChildren();
  $("#dh").textContent = detected.length
    ? `Detected streams · ${detected.length}`
    : "No compatible stream yet. Start the video, then reopen this panel.";
  detected.forEach((media, index) => {
    const card = document.createElement("article");
    card.className = "card stream-card";
    card.style.setProperty("--delay", `${Math.min(index * 45, 250)}ms`);
    const title = document.createElement("div");
    title.className = "title";
    title.textContent = shortUrl(media.url);
    const details = document.createElement("div");
    details.className = "hint";
    details.textContent = `${media.type || "media"}${media.size ? ` · ${(media.size / 1048576).toFixed(1)} MB` : ""}`;
    const actions = document.createElement("div");
    actions.className = "buttons";
    [["Play internally", "quick_play", "primary"], ["VLC", "play", ""], ["Download", "download", ""], ["Share", "none", ""]]
      .forEach(([label, action, style]) => {
        const button = document.createElement("button");
        button.className = `action ${style}`;
        button.textContent = label;
        button.addEventListener("click", () => send(action, mediaPayload(media)));
        actions.append(button);
      });
    card.append(title, details, actions);
    box.append(card);
  });
}

function patternFor(url) {
  try {
    const parsed = new URL(url);
    if (!["http:", "https:"].includes(parsed.protocol) || !parsed.hostname) return "";
    return `${parsed.protocol}//${parsed.hostname}/*`;
  } catch (_) { return ""; }
}

async function refreshSitePermission() {
  sitePattern = patternFor(tab?.url || "");
  const button = $("#siteAccessButton");
  const state = $("#siteAccessState");
  if (!sitePattern) {
    siteGranted = false;
    button.disabled = true;
    button.textContent = "Unavailable on this page";
    state.textContent = "Open a regular HTTP or HTTPS video page to manage detection.";
    return;
  }
  button.disabled = false;
  siteGranted = await chrome.permissions.contains({ origins: [sitePattern] });
  button.textContent = siteGranted ? "Remove site access" : "Enable detection for this site";
  state.textContent = siteGranted
    ? `Detection is allowed on ${new URL(tab.url).hostname}.`
    : `Detection is off for ${new URL(tab.url).hostname} until you enable it.`;
}

async function toggleSitePermission() {
  if (!sitePattern) return;
  try {
    if (siteGranted) {
      await chrome.permissions.remove({ origins: [sitePattern] });
      message("Site access removed.");
    } else {
      const granted = await chrome.permissions.request({ origins: [sitePattern] });
      message(granted ? "Detection enabled for this site. Refresh the video page to capture its stream." : "The browser did not grant site access.", granted);
    }
    await refreshSitePermission();
    await refreshGrantedSites();
  } catch (_) { message("Could not change this site's access.", false); }
}

async function refreshGrantedSites() {
  const box = $("#sitePermissions");
  box.replaceChildren();
  const permissions = await chrome.permissions.getAll();
  const sites = (permissions.origins || []).filter((origin) => {
    try { return !["127.0.0.1", "localhost"].includes(new URL(origin.replace("/*", "")).hostname); }
    catch (_) { return false; }
  });
  $("#siteCount").textContent = `${sites.length} site${sites.length === 1 ? "" : "s"} enabled`;
  if (!sites.length) {
    const empty = document.createElement("div");
    empty.className = "hint empty";
    empty.textContent = "No website access has been granted.";
    box.append(empty);
    return;
  }
  sites.forEach((origin) => {
    const row = document.createElement("div");
    row.className = "permission-row";
    const label = document.createElement("span");
    label.textContent = origin.replace(/\/\*$/, "");
    const remove = document.createElement("button");
    remove.className = "action compact";
    remove.textContent = "Remove";
    remove.addEventListener("click", async () => {
      await chrome.permissions.remove({ origins: [origin] });
      await refreshSitePermission();
      await refreshGrantedSites();
      message("Website access removed.");
    });
    row.append(label, remove);
    box.append(row);
  });
}

async function pairExtension() {
  const pin = $("#pairPin").value.trim();
  if (!/^\d{6}$/.test(pin)) { message("Enter the six-digit PIN shown in PIXORA Settings.", false); return; }
  try {
    const result = await localApi("/api/extension/pair", {
      method: "POST", body: JSON.stringify({ pin }),
    }, false);
    if (!result.token) throw new Error("PIXORA did not return a pairing token");
    await chrome.storage.local.set({ bridgeToken: result.token });
    $("#pairPin").value = "";
    $("#pairState").textContent = "This browser is paired with PIXORA.";
    $("#pairButton").textContent = "Paired";
    $("#unpairButton").hidden = false;
    message("Secure pairing complete. The PIN was not saved.");
    await refreshConnectionState();
  } catch (error) { message(error.message || "Could not pair with PIXORA", false); }
}

async function unpairExtension() {
  try {
    await localApi("/api/extension/unpair", { method: "POST", body: "{}" });
    await chrome.storage.local.remove("bridgeToken");
    $("#pairState").textContent = "This browser is not paired.";
    $("#pairButton").textContent = "Pair with PIXORA";
    $("#unpairButton").hidden = true;
    message("This extension has been unpaired.");
  } catch (error) { message(error.message || "Could not unpair", false); }
}

async function refreshConnectionState() {
  const data = await chrome.storage.local.get(["bridgeToken"]);
  const paired = Boolean(data.bridgeToken);
  $("#pairState").textContent = paired ? "This browser is paired with PIXORA." : "This browser is not paired.";
  $("#pairButton").textContent = paired ? "Paired" : "Pair with PIXORA";
  $("#unpairButton").hidden = !paired;
  $("#pairPin").disabled = paired;
  $("#pairButton").disabled = paired;
}

async function savePort() {
  appPort = checkedPort($("#port").value);
  await chrome.storage.local.set({ port: appPort });
  $("#port").value = String(appPort);
  message("Local connection port saved.");
  await ping();
}

async function init() {
  [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  $("#ptitle").textContent = tab?.title || "Current page";
  $("#purl").textContent = tab?.url || "";
  const saved = await chrome.storage.local.get(["port", "accent", "showBadge", "theme"]);
  appPort = checkedPort(saved.port || 8765);
  $("#port").value = String(appPort);
  $("#badge").checked = saved.showBadge !== false;
  if (saved.accent) document.documentElement.style.setProperty("--accent", saved.accent);
  $("#theme").value = saved.theme || "dark";
  document.documentElement.dataset.theme = saved.theme || "dark";
  const session = await chrome.storage.session.get("media");
  detected = (session.media || {})[tab?.id] || [];
  renderStreams();
  await Promise.all([ping(), refreshSitePermission(), refreshGrantedSites(), refreshConnectionState()]);
}

document.querySelectorAll(".nav").forEach((button) => button.addEventListener("click", () => setPage(button.dataset.page)));
document.querySelectorAll("button[data-k=page]").forEach((button) => button.addEventListener("click", () => send(button.dataset.a, pagePayload())));
$("#siteAccessButton").addEventListener("click", toggleSitePermission);
$("#savePort").addEventListener("click", savePort);
$("#pairButton").addEventListener("click", pairExtension);
$("#unpairButton").addEventListener("click", unpairExtension);
$("#badge").addEventListener("change", async () => {
  await chrome.storage.local.set({ showBadge: $("#badge").checked });
  if (tab) chrome.action.setBadgeText({ tabId: tab.id, text: $("#badge").checked ? String(detected.length) : "" });
  message("Badge preference saved.");
});
$("#theme").addEventListener("change", async () => {
  document.documentElement.dataset.theme = $("#theme").value;
  await chrome.storage.local.set({ theme: $("#theme").value });
  message("Theme saved.");
});
document.querySelectorAll(".swatch").forEach((button) => button.addEventListener("click", async () => {
  const color = button.dataset.color;
  document.documentElement.style.setProperty("--accent", color);
  await chrome.storage.local.set({ accent: color });
  message("Accent color saved.");
}));

init().catch(() => message("Could not load extension settings. Close and reopen this panel.", false));
