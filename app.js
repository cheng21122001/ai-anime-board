const STAGES = ["原文", "分镜", "关键帧", "视频", "粗剪", "已发"];
const STATE_ORDER = { "进行中": 0, "已发布": 1, "已暂停": 2 };
const $app = document.getElementById("app");
const $top = document.getElementById("top");
let DATA = null;

const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const url = (p) => encodeURI(p);
const shotIdOf = (name) => (name.match(/^[A-Z]{1,2}\d{2,3}/) || [""])[0];
const fmtDay = (d) => { const [, m, dd] = d.split("-"); const w = "日一二三四五六"[new Date(d).getDay()]; return `${+m}月${+dd}日 周${w}`; };

async function load() {
  const r = await fetch("data/films.json", { cache: "no-cache" });
  DATA = await r.json();
  DATA.bySlug = Object.fromEntries(DATA.films.map((f) => [f.slug, f]));
  route();
}

function frac(v) {
  if (Array.isArray(v)) return v[1] ? Math.min(1, v[0] / v[1]) : 0;
  return v ? 1 : 0;
}

function bar(f) {
  const segs = STAGES.map((k) => `<div class="seg ${k === f.stuck ? "cur" : ""}"><i style="width:${(f.bvid ? 1 : frac(f.stages[k])) * 100}%"></i></div>`).join("");
  const labels = STAGES.map((k) => `<span class="${k === f.stuck ? "cur" : ""}">${k}</span>`).join("");
  return `<div class="bar">${segs}</div><div class="bar-labels">${labels}</div>`;
}

function missing(f, stage) {
  if (stage === "关键帧") return f.shots.filter((s) => !s.keyframes.length).map((s) => s.id);
  if (stage === "视频") return f.shots.filter((s) => (s.kind === "动" || s.kind === "说") && !s.videos.length).map((s) => s.id);
  return [];
}

function stuckLine(f) {
  if (f.bvid) return `已发 B站 · ${esc(f.bvid)}`;
  if (f.stuck === "完成") return "全部完成";
  const v = f.stages[f.stuck];
  const n = Array.isArray(v) ? `（${v[0]}/${v[1]}）` : "";
  const miss = missing(f, f.stuck);
  const tail = miss.length && miss.length <= 12 ? `，还缺 ${miss.join(" ")}` : "";
  return `卡在：${f.stuck}${n}${tail}`;
}

function setTop(html) { $top.innerHTML = html; }

/* ---------- 首页 ---------- */
function home() {
  setTop(`<h1>AI动画总览</h1><span class="built">更新于 ${esc(DATA.built)}</span>`);
  const films = [...DATA.films].sort((a, b) => STATE_ORDER[a.state] - STATE_ORDER[b.state]);
  const list = films.map((f) => `
    <a class="film" href="#/f/${f.slug}">
      <div class="film-head"><b>${esc(f.title)}</b><span class="tag ${f.state}">${f.state}</span><span class="src">${esc(f.source)}</span></div>
      ${bar(f)}
      <div class="stuck">${stuckLine(f)}</div>
    </a>`).join("");
  $app.innerHTML = list;
}

function days() {
  if (!DATA.days.length) return `<p class="muted">近 30 天没有新出的图和视频</p>`;
  return DATA.days.map((d) => {
    const groups = {};
    d.items.forEach((it) => (groups[it.slug] ||= []).push(it));
    const body = Object.entries(groups).map(([slug, items]) => {
      const f = DATA.bySlug[slug];
      const ni = items.filter((i) => i.kind === "图").length;
      const nv = items.length - ni;
      const shown = items.slice(0, 30);
      const more = items.length - shown.length;
      return `<div class="day-film">${esc(f.title)} · ${ni ? `图 ${ni}` : ""}${ni && nv ? "，" : ""}${nv ? `视频 ${nv}` : ""}</div>
        <div class="strip">${shown.map((it) => thumb(f, it)).join("")}${more > 0 ? `<div class="thumb"><div class="noimg"></div><div class="n">还有 ${more} 个</div></div>` : ""}</div>`;
    }).join("");
    return `<div class="day"><div class="day-date">${fmtDay(d.date)}</div>${body}</div>`;
  }).join("");
}

function kfOf(f, name) {
  const s = f.shots.find((s) => s.id === shotIdOf(name));
  return s && s.keyframes[0];
}

function thumb(f, it) {
  const img = it.kind === "图" ? it.url : kfOf(f, it.name);
  const pic = img ? `<img loading="lazy" src="${url(img)}" alt="">` : `<div class="noimg"></div>`;
  return `<div class="thumb" data-slug="${f.slug}" data-kind="${it.kind}" data-url="${esc(it.url)}" data-name="${esc(it.name)}">
    ${pic}<span class="k">${it.kind}</span><div class="n">${esc(it.name)}</div></div>`;
}

function bindThumbs() {
  $app.querySelectorAll(".thumb[data-url]").forEach((el) => el.addEventListener("click", () => {
    const { slug, kind, url: u, name } = el.dataset;
    const id = shotIdOf(name);
    const f = DATA.bySlug[slug];
    if (id && f.shots.some((s) => s.id === id)) { location.hash = `#/f/${slug}/分镜/${id}`; return; }
    if (kind === "图") openBox(u); else window.open(url(u));
  }));
}

/* ---------- 片页 ---------- */
let filter = "全部";

function film(slug, tab = "分镜", anchor = "") {
  const f = DATA.bySlug[slug];
  if (!f) return home();
  setTop(`<a class="back" href="#/">‹ 片单</a><h1>${esc(f.title)}</h1>`);
  const tabs = ["分镜", "素材", "原文", "日志"].map((t) => `<button class="${t === tab ? "on" : ""}" data-tab="${t}">${t}</button>`).join("");
  const bv = f.bvid ? ` · <a href="https://www.bilibili.com/video/${esc(f.bvid)}" target="_blank" rel="noopener">B站 ${esc(f.bvid)}</a>` : "";
  const cuts = f.cuts.length ? ` · 成片 ${f.cuts.map(esc).join("、")}` : "";
  $app.innerHTML = `
    <div class="film-top">
      <div class="meta">${f.state} · ${esc(f.source)} · 最后改动 ${esc(f.updated)}${bv}${cuts}</div>
      ${bar(f)}
      <div class="stuck">${stuckLine(f)}</div>
    </div>
    <div class="tabs">${tabs}</div>
    <div id="pane"></div>`;
  $app.querySelectorAll(".tabs button").forEach((b) => b.addEventListener("click", () => { location.hash = `#/f/${slug}/${b.dataset.tab}`; }));
  const pane = document.getElementById("pane");
  ({ "分镜": paneShots, "素材": paneAssets, "原文": paneText, "日志": paneLog }[tab] || paneShots)(f, pane);
  if (anchor) {
    const el = document.getElementById("shot-" + anchor);
    if (el) { el.scrollIntoView({ block: "start" }); window.scrollBy(0, -100); el.style.outline = "2px solid var(--red)"; }
  } else window.scrollTo(0, 0);
}

function shotStatus(s) {
  const needVideo = s.kind === "动" || s.kind === "说";
  if (needVideo && !s.videos.length) return "缺视频";
  if (!s.videos.length) return "";
  return s.verdict;
}

function paneShots(f, pane) {
  if (!f.shots.length) {
    pane.innerHTML = f.text["分镜"] ? `<p class="muted small">这部的分镜格式不是逐镜表，下面是原文件。</p><div class="text">${esc(f.text["分镜"])}</div>` : `<p class="muted">没有分镜</p>`;
    return;
  }
  const opts = ["全部", "缺视频", "未标注", "不能用"];
  const keep = (s) => filter === "全部" || shotStatus(s) === filter;
  const rows = f.shots.filter(keep).map((s) => {
    const st = shotStatus(s);
    const time = s.start ? `${s.start}–${s.end}` : esc(s.where);
    const kfs = s.keyframes.map((k) => `<img loading="lazy" src="${url(k)}" data-big="${esc(k)}" alt="">`).join("");
    const vids = s.videos.map((v, i) => `<button data-v="${esc(v.url)}">▶ ${esc(v.name)}${v.date ? ` · ${v.date.slice(5)}` : ""}</button>`).join("");
    return `<div class="shot" id="shot-${s.id}">
      <div class="shot-head"><b>${s.id}</b><span class="kind ${s.kind}">${s.kind}</span><span class="muted small">${esc(s.size)} ${time}</span>
        ${st ? `<span class="verdict ${st}">${st}</span>` : ""}</div>
      <div class="desc">${esc(s.desc)}</div>
      ${s.lines.length ? `<div class="lines">${s.lines.map(esc).join("<br>")}</div>` : ""}
      ${kfs ? `<div class="media">${kfs}</div>` : `<div class="muted small">没有关键帧</div>`}
      ${vids ? `<div class="vids">${vids}</div><div class="vbox"></div>` : ""}
      ${s.note ? `<div class="note">${esc(s.note)}</div>` : ""}
    </div>`;
  }).join("");
  const counts = Object.fromEntries(opts.map((o) => [o, o === "全部" ? f.shots.length : f.shots.filter((s) => shotStatus(s) === o).length]));
  pane.innerHTML = `<div class="filters">${opts.map((o) => `<button class="${o === filter ? "on" : ""}" data-f="${o}">${o} ${counts[o]}</button>`).join("")}</div>${rows || `<p class="muted">没有</p>`}`;
  pane.querySelectorAll(".filters button").forEach((b) => b.addEventListener("click", () => { filter = b.dataset.f; paneShots(f, pane); }));
  pane.querySelectorAll("img[data-big]").forEach((im) => im.addEventListener("click", () => openBox(im.dataset.big)));
  pane.querySelectorAll("button[data-v]").forEach((b) => b.addEventListener("click", () => {
    const box = b.closest(".shot").querySelector(".vbox");
    box.innerHTML = `<video src="${url(b.dataset.v)}" controls playsinline autoplay muted loop></video>`;
  }));
}

function paneAssets(f, pane) {
  const grid = (items) => `<div class="grid">${items.map((i) => `<figure><img loading="lazy" src="${url(i.url)}" data-big="${esc(i.url)}" alt=""><figcaption>${esc(i.name)}</figcaption></figure>`).join("")}</div>`;
  const kfs = f.shots.flatMap((s) => s.keyframes.map((k) => ({ url: k, name: k.split("/").pop().replace(/\.webp$/, "") })));
  const vids = [...f.shots.flatMap((s) => s.videos), ...f.assets["其它视频"]];
  const parts = [];
  if (f.assets["角色"].length) parts.push(`<h2>角色定稿（${f.assets["角色"].length}）</h2>${grid(f.assets["角色"])}`);
  if (kfs.length) parts.push(`<h2>分镜关键帧（${kfs.length}）</h2>${grid(kfs)}`);
  if (f.assets["其它图"].length) parts.push(`<h2>其它图（${f.assets["其它图"].length}，最多显示 60 张）</h2>${grid(f.assets["其它图"])}`);
  if (vids.length) parts.push(`<h2>视频小样（${vids.length}）</h2><div class="vids">${vids.map((v) => `<button data-v="${esc(v.url)}">▶ ${esc(v.name)}</button>`).join("")}</div><div class="vbox"></div>`);
  pane.innerHTML = parts.join("") || `<p class="muted">还没有素材</p>`;
  pane.querySelectorAll("img[data-big]").forEach((im) => im.addEventListener("click", () => openBox(im.dataset.big)));
  pane.querySelectorAll("button[data-v]").forEach((b) => b.addEventListener("click", () => {
    pane.querySelector(".vbox").innerHTML = `<video src="${url(b.dataset.v)}" controls playsinline autoplay muted loop></video>`;
    pane.querySelector(".vbox").scrollIntoView({ block: "center" });
  }));
}

function paneText(f, pane) {
  const yw = f.text["原文"];
  const tb = f.text["分镜"];
  pane.innerHTML = `
    <div class="filters"><button class="on" data-t="原文">原文</button>${tb ? `<button data-t="分镜">分镜台本</button>` : ""}</div>
    <div class="text" id="tx">${yw ? esc(yw) : `<span class="muted">没有原文文件</span>`}</div>`;
  pane.querySelectorAll("button[data-t]").forEach((b) => b.addEventListener("click", () => {
    pane.querySelectorAll("button[data-t]").forEach((x) => x.classList.toggle("on", x === b));
    pane.querySelector("#tx").textContent = b.dataset.t === "原文" ? yw : tb;
  }));
}

function paneLog(f, pane) {
  pane.innerHTML = `<button class="jump">跳到最新</button><div class="text log">${esc(f.log.replace(/\*\*/g, "")) || "没有项目现状"}</div><div id="log-end"></div>`;
  pane.querySelector(".jump").addEventListener("click", () => document.getElementById("log-end").scrollIntoView());
}

/* ---------- 大图 ---------- */
const $box = document.getElementById("lightbox");
function openBox(u) { $box.querySelector("img").src = url(u); $box.hidden = false; }
$box.addEventListener("click", () => { $box.hidden = true; });

/* ---------- 路由 ---------- */
function route() {
  if (!DATA) return;
  const parts = decodeURIComponent(location.hash.slice(2)).split("/");
  if (parts[0] === "f") film(parts[1], parts[2], parts[3]);
  else home();
}
window.addEventListener("hashchange", route);
load().catch(() => { $app.innerHTML = `<p class="muted">数据没加载出来，刷新试试</p>`; });

if ("serviceWorker" in navigator) {
  const hadController = !!navigator.serviceWorker.controller;
  navigator.serviceWorker.register("sw.js", { updateViaCache: "none" });
  navigator.serviceWorker.addEventListener("controllerchange", () => { if (hadController) location.reload(); });
}
