const VERSION = 8;
const CACHE = "board-v" + VERSION;
const SHELL = ["./", "index.html", "style.css", "app.js", "manifest.webmanifest", "icon.png", "favicon.svg", "favicon-32.png", "apple-touch-icon.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => Promise.all(SHELL.map((u) => fetch(u, { cache: "reload" }).then((r) => c.put(u, r))))));
  self.skipWaiting();
});
self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin) return;
  // 视频要支持分段请求，不进缓存
  if (u.pathname.endsWith(".mp4")) return;
  // 数据和页面：先走网络，断网才用缓存
  if (u.pathname.includes("/data/") || SHELL.some((s) => u.pathname.endsWith(s.replace("./", "/")))) {
    e.respondWith(fetch(e.request, { cache: "no-cache" }).then((r) => { const c = r.clone(); caches.open(CACHE).then((x) => x.put(e.request, c)); return r; }).catch(() => caches.match(e.request)));
    return;
  }
  // 图片：先用缓存
  e.respondWith(caches.match(e.request).then((hit) => hit || fetch(e.request).then((r) => { const c = r.clone(); caches.open(CACHE).then((x) => x.put(e.request, c)); return r; })));
});
