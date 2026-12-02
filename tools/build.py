#!/usr/bin/env python3
"""扫 ~/Downloads/AI视频/*制作/，压小样，写 data/films.json。

用法：python3 tools/build.py [--push]
"""
import datetime as dt
import json
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
SITE = HERE.parent
SRC_ROOT = Path.home() / "Downloads" / "AI视频"

IMG_EXT = {".png", ".jpg", ".jpeg", ".webp"}
VID_EXT = {".mp4", ".mov"}
STAGES = ["原文", "分镜", "关键帧", "视频", "粗剪", "已发"]
MAX_VIDEOS_PER_SHOT = 3
MAX_EXTRA = 60
DAYS_KEPT = 30

SHOT_RE = re.compile(r"^([A-Z]{1,2}\d{2,3})\s+(.*?)\s*\[(动|静|说)\]\s*(.*)$")
TIME_RE = re.compile(r"^(\d+:\d+)\s*[–\-~]\s*(\d+:\d+)$")
NEEDS_VIDEO = {"动", "说"}
NOTE_RE = re.compile(r"([A-Z]{1,2}\d{2,3})_[^\s：:]*\.mp4[：:]\s*(.+)")


# ---------- 解析 ----------

def parse_shots(md: str) -> list:
    shots, cur = [], None
    for raw in md.splitlines():
        line = raw.strip()
        m = SHOT_RE.match(line.replace("*", "").replace("`", ""))
        if m:
            mid, tail = m[2].strip(), m[4].strip()
            t = TIME_RE.match(mid)
            if (not t and len(mid) > 12) or any(x["id"] == m[1] for x in shots):
                cur = None  # 正文里顺带提到镜号的句子，不是分镜行
                continue
            cur = {"id": m[1], "start": t[1] if t else "", "end": t[2] if t else "",
                   "where": "" if t else mid, "kind": m[3], "size": tail if len(tail) <= 6 else "",
                   "desc": tail if len(tail) > 6 else "", "lines": []}
            shots.append(cur)
            continue
        if cur is None:
            continue
        if not line or line.startswith("#"):
            if cur["desc"]:
                cur = None
            continue
        if not cur["desc"]:
            cur["desc"] = line.replace("*", "")
        else:
            cur["lines"].append(line)
    return shots


def verdict_of(text: str) -> str:
    if re.search(r"不能用|作废|不可用|废了", text):
        return "不能用"
    if "能用" in text:
        return "能用"
    return "未标注"


def shot_notes(status_md: str) -> dict:
    notes = {}
    for line in status_md.splitlines():
        m = NOTE_RE.search(line)
        if m:
            note = m[2].strip()
            notes[m[1]] = {"note": note, "verdict": verdict_of(note)}
    return notes


def match_files(shot_id: str, names) -> list:
    pat = re.compile(re.escape(shot_id) + r"([_.\-])")
    return sorted((n for n in names if pat.match(n)), reverse=True)


# ---------- 压缩 ----------

def _fresh(src: Path, dst: Path) -> bool:
    return dst.exists() and dst.stat().st_mtime >= src.stat().st_mtime


def shrink_image(src: Path, dst: Path):
    if _fresh(src, dst):
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(".tmp.webp")
    r = subprocess.run(["cwebp", "-quiet", "-q", "70", "-resize", "800", "0", str(src), "-o", str(tmp)],
                       capture_output=True)
    if r.returncode != 0:  # cwebp 读不了的格式交给 ffmpeg
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vf", "scale=800:-2",
                        "-q:v", "70", str(tmp)], check=True)
    tmp.replace(dst)


def shrink_video(src: Path, dst: Path):
    if _fresh(src, dst):
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.stem + ".tmp.mp4")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-an",
                    "-vf", "scale=640:-2", "-c:v", "libx264", "-crf", "30", "-preset", "veryfast",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(tmp)], check=True)
    tmp.replace(dst)


class Jobs:
    """收集要压的文件，返回网站内相对路径，最后并行压。"""

    def __init__(self, out: Path):
        self.out, self.todo, self.seen = out, [], {}

    def image(self, slug: str, src: Path, group: str) -> str:
        return self._add(slug, src, group, ".webp", shrink_image)

    def video(self, slug: str, src: Path, group: str) -> str:
        return self._add(slug, src, group, ".mp4", shrink_video)

    def _add(self, slug, src, group, ext, fn):
        key = str(src)
        if key in self.seen:
            return self.seen[key]
        rel = f"media/{slug}/{group}/{src.stem}{ext}"
        n = 2
        while rel in self.seen.values():
            rel = f"media/{slug}/{group}/{src.stem}_{n}{ext}"
            n += 1
        self.seen[key] = rel
        self.todo.append((fn, src, self.out / rel))
        return rel

    def run(self):
        with ThreadPoolExecutor(max_workers=4) as ex:
            for f in [ex.submit(fn, s, d) for fn, s, d in self.todo]:
                try:
                    f.result()
                except Exception as e:  # 一个坏文件不拖垮整次构建
                    print("压缩失败：", e, file=sys.stderr)

    def keep(self) -> set:
        return {self.out / rel for rel in self.seen.values()}


# ---------- 构建 ----------

def _read(p: Path, limit=300_000) -> str:
    if not p.exists():
        return ""
    return p.read_text(errors="replace")[:limit]


def _files(d: Path, exts, recursive=False) -> list:
    if not d.is_dir():
        return []
    it = d.rglob("*") if recursive else d.iterdir()
    return sorted(p for p in it if p.is_file() and p.suffix.lower() in exts and not p.name.startswith("."))


def _date(p: Path) -> str:
    return dt.date.fromtimestamp(p.stat().st_mtime).isoformat()


def build_film(root: Path, cfg: dict, jobs: Jobs, day_items: list) -> dict:
    d = root / cfg["dir"]
    slug = cfg["slug"]
    texts = {"原文": "文稿/原文.txt", "分镜": "文稿/分镜台本.md", **cfg.get("texts", {})}
    yuanwen = _read(d / texts["原文"])
    taiben = _read(d / texts["分镜"])
    status = _read(d / "项目现状.md", 2_000_000)

    shots = parse_shots(taiben)
    notes = shot_notes(status)
    kf_files = _files(d / "关键帧", IMG_EXT)
    vid_dirs = ["试片"] + cfg.get("video_dirs", [])
    vid_files = [p for vd in vid_dirs for p in _files(d / vd, VID_EXT) if "8fps" not in p.name]
    kf_by_name = {p.name: p for p in kf_files}
    vid_by_name = {p.name: p for p in vid_files}
    used = set()

    def note_day(p, kind, url):
        day_items.append({"date": _date(p), "slug": slug, "title": cfg["title"], "kind": kind,
                          "url": url, "name": p.stem})

    for s in shots:
        s["keyframes"] = []
        for n in match_files(s["id"], kf_by_name):
            p = kf_by_name[n]
            url = jobs.image(slug, p, "kf")
            s["keyframes"].append(url)
            used.add(p)
            note_day(p, "图", url)
        s["videos"] = []
        vids = match_files(s["id"], vid_by_name)
        for i, n in enumerate(vids):
            p = vid_by_name[n]
            used.add(p)
            if i >= MAX_VIDEOS_PER_SHOT:
                continue
            url = jobs.video(slug, p, "vid")
            s["videos"].append({"url": url, "name": p.stem, "date": _date(p)})
            note_day(p, "视频", url)
        n = notes.get(s["id"])
        s["verdict"] = n["verdict"] if n else ("—" if not s["videos"] else "未标注")
        s["note"] = n["note"] if n else ""

    def extra(files, kind):
        out = []
        for p in sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)[:MAX_EXTRA]:
            url = jobs.image(slug, p, "img") if kind == "图" else jobs.video(slug, p, "vid")
            out.append({"url": url, "name": p.stem})
            note_day(p, kind, url)
        return out

    roles = _files(d / "角色定稿", IMG_EXT)
    assets = {
        "角色": extra(roles, "图"),
        "其它图": extra([p for p in _files(d / "关键帧", IMG_EXT, recursive=True) if p not in used], "图"),
        "其它视频": extra([p for p in vid_files if p not in used], "视频"),
    }

    cut = [p for p in _files(d / "成片", VID_EXT) + _files(d / "粗剪", VID_EXT)]
    if shots:
        kf = [sum(1 for s in shots if s["keyframes"]), len(shots)]
        dong = [s for s in shots if s["kind"] in NEEDS_VIDEO]
        vd = [sum(1 for s in dong if s["videos"]), len(dong)]
    else:
        nk = len(kf_files) + len(assets["其它图"])
        nv = len(vid_files)
        kf, vd = [nk, nk], [nv, nv]
    stages = {
        "原文": bool(yuanwen),
        "分镜": bool(taiben),
        "关键帧": kf,
        "视频": vd,
        "粗剪": bool(cut),
        "已发": bool(cfg.get("bvid")),
    }

    def done(v):
        return v[1] > 0 and v[0] >= v[1] if isinstance(v, list) else v

    stuck = "完成" if cfg.get("bvid") else next((k for k in STAGES if not done(stages[k])), "完成")
    updated = max([p.stat().st_mtime for p in [d / "项目现状.md", *kf_files, *vid_files] if p.exists()] or [0])
    return {
        "slug": slug, "title": cfg["title"], "state": cfg["state"], "source": cfg.get("source", ""),
        "bvid": cfg.get("bvid", ""), "stages": stages, "stuck": stuck,
        "updated": dt.datetime.fromtimestamp(updated).strftime("%Y-%m-%d %H:%M") if updated else "",
        "cuts": [p.name for p in cut],
        "shots": shots, "assets": assets,
        "text": {"原文": yuanwen, "分镜": taiben}, "log": status,
    }


def build(root: Path, out: Path, films: list) -> dict:
    jobs = Jobs(out)
    day_items = []
    result = [build_film(root, cfg, jobs, day_items) for cfg in films if (root / cfg["dir"]).is_dir()]
    jobs.run()

    # 删掉已经没有源文件的小样
    keep = jobs.keep()
    media = out / "media"
    if media.is_dir():
        for p in media.rglob("*"):
            if p.is_file() and p not in keep:
                p.unlink()

    cutoff = (dt.date.today() - dt.timedelta(days=DAYS_KEPT)).isoformat()
    days = {}
    for it in day_items:
        if it["date"] >= cutoff:
            days.setdefault(it["date"], []).append(it)
    data = {
        "built": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "films": result,
        "days": [{"date": k, "items": v} for k, v in sorted(days.items(), reverse=True)],
    }
    (out / "data").mkdir(parents=True, exist_ok=True)
    (out / "data" / "films.json").write_text(json.dumps(data, ensure_ascii=False))
    return data


def push(site: Path):
    def git(*a, **kw):
        return subprocess.run(["git", "-C", str(site), *a], **kw)
    git("add", "-A", check=True)
    if git("diff", "--cached", "--quiet").returncode == 0:
        print("没有变化，不推送")
        return
    git("commit", "-q", "-m", "更新数据 " + dt.datetime.now().strftime("%Y-%m-%d %H:%M"), check=True)
    git("push", "-q", "origin", "main", check=True)
    print("已推送")


if __name__ == "__main__":
    films = json.loads((HERE / "films.json").read_text())
    data = build(SRC_ROOT, SITE, films)
    for f in data["films"]:
        print(f"{f['title']}: 卡在 {f['stuck']}  关键帧 {f['stages']['关键帧']}  视频 {f['stages']['视频']}")
    if "--push" in sys.argv:
        push(SITE)
