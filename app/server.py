"""
MusicDL Web Desktop - backend service
Wraps the musicdl library with a small JSON API for the graphical interface.
"""
import os
import sys
import json
import uuid
import time
import threading
import traceback
import subprocess
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from musicdl import musicdl  # noqa: E402
from musicdl.modules.utils.data import SongInfo  # noqa: E402
from musicdl.modules.sources import (  # noqa: E402
    QQMusicClient, KugouMusicClient, KuwoMusicClient, MiguMusicClient,
    QianqianMusicClient, BilibiliMusicClient, SodaMusicClient,
    JamendoMusicClient, SoundCloudMusicClient, YouTubeMusicClient,
    SpotifyMusicClient, AppleMusicClient, JooxMusicClient, DeezerMusicClient,
    TuneHubMusicClient, MyFreeMP3MusicClient, XimalayaMusicClient,
)

APP_DIR = Path(__file__).resolve().parent
CONFIG_PATH = APP_DIR / "config.json"
STATIC_DIR = APP_DIR / "static"

# ---------------------------------------------------------------------------
# Source catalogue
# ---------------------------------------------------------------------------
SOURCES = [
    {"id": "QQMusicClient",        "label": "QQ音乐",     "group": "国内平台"},
    {"id": "KugouMusicClient",     "label": "酷狗音乐",   "group": "国内平台"},
    {"id": "KuwoMusicClient",      "label": "酷我音乐",   "group": "国内平台"},
    {"id": "MiguMusicClient",      "label": "咪咕音乐",   "group": "国内平台"},
    {"id": "QianqianMusicClient",  "label": "千千音乐",   "group": "国内平台"},
    {"id": "BilibiliMusicClient",  "label": "哔哩哔哩",   "group": "国内平台"},
    {"id": "SodaMusicClient",      "label": "汽水音乐",   "group": "国内平台"},
    {"id": "YouTubeMusicClient",   "label": "YouTube Music", "group": "海外平台"},
    {"id": "SpotifyMusicClient",   "label": "Spotify",    "group": "海外平台"},
    {"id": "AppleMusicClient",     "label": "Apple Music", "group": "海外平台"},
    {"id": "SoundCloudMusicClient","label": "SoundCloud", "group": "海外平台"},
    {"id": "JooxMusicClient",      "label": "JOOX",       "group": "海外平台"},
    {"id": "DeezerMusicClient",    "label": "Deezer",     "group": "海外平台"},
    {"id": "JamendoMusicClient",     "label": "Jamendo",    "group": "海外平台"},
    {"id": "TuneHubMusicClient",   "label": "聚合搜索",   "group": "聚合站点"},
    {"id": "MyFreeMP3MusicClient", "label": "MyFreeMP3",  "group": "聚合站点"},
    {"id": "XimalayaMusicClient",  "label": "喜马拉雅",   "group": "有声节目"},
]
SOURCE_LABELS = {s["id"]: s["label"] for s in SOURCES}
DEFAULT_SOURCES = ["QQMusicClient", "KugouMusicClient", "KuwoMusicClient",
                   "MiguMusicClient"]
LOSSLESS_EXTS = {"flac", "wav", "alac", "ape", "wv", "tta", "dsf", "dff"}

# Classes whose search stage tries many third-party parsing APIs. Those APIs can
# be slow or unreachable; fast mode skips them and relies on official sources.
PARSE_CLASSES = [
    QQMusicClient, KugouMusicClient, KuwoMusicClient, MiguMusicClient,
    QianqianMusicClient, BilibiliMusicClient, SodaMusicClient,
    JamendoMusicClient, SoundCloudMusicClient, YouTubeMusicClient,
    SpotifyMusicClient, AppleMusicClient, JooxMusicClient, DeezerMusicClient,
    TuneHubMusicClient, MyFreeMP3MusicClient, XimalayaMusicClient,
]
_ORIGINAL_PARSERS = {}
for cls in PARSE_CLASSES:
    if hasattr(cls, "_parsewiththirdpartapis"):
        _ORIGINAL_PARSERS[cls] = cls._parsewiththirdpartapis


def apply_fast_mode(enabled):
    """Patch/unpatch third-party parsers (class level, safe to call repeatedly)."""
    for cls, original in _ORIGINAL_PARSERS.items():
        if enabled:
            cls._parsewiththirdpartapis = lambda self, search_result, request_overrides=None, _cls=cls: SongInfo(source=self.source)
        else:
            cls._parsewiththirdpartapis = original

# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------
def load_config():
    default = {"output_dir": str(ROOT / "musicdl_outputs"), "fast_mode": True}
    try:
        if CONFIG_PATH.exists():
            default.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
    except Exception:
        pass
    return default


CONFIG = load_config()
apply_fast_mode(bool(CONFIG.get("fast_mode", True)))
JOBS = {}
SONGS = {}
LOCK = threading.RLock()
CLIENTS = {}


def save_config():
    try:
        CONFIG_PATH.write_text(json.dumps(CONFIG, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def get_client(sources):
    """Create (or reuse) a MusicClient with the configured output directory."""
    sources = [s for s in sources if s in SOURCE_LABELS]
    if not sources:
        sources = list(DEFAULT_SOURCES)
    key = "|".join(sorted(sources)) + "::" + CONFIG["output_dir"]
    with LOCK:
        if key not in CLIENTS:
            cfg = {s: {"work_dir": CONFIG["output_dir"], "disable_print": True} for s in sources}
            CLIENTS[key] = musicdl.MusicClient(music_sources=sources, init_music_clients_cfg=cfg)
        return CLIENTS[key]


def new_job(kind):
    job_id = uuid.uuid4().hex
    with LOCK:
        JOBS[job_id] = {"id": job_id, "kind": kind, "status": "running",
                        "progress": 0, "message": "准备中...", "data": None, "error": None}
    return job_id


def update_job(job_id, **kwargs):
    with LOCK:
        if job_id in JOBS:
            JOBS[job_id].update(kwargs)


def job_view(job_id):
    with LOCK:
        job = JOBS.get(job_id)
        if not job:
            return None
        return dict(job)


def serialize_song(song_id, info):
    ext = (getattr(info, "ext", None) or "").lstrip(".").lower()
    source = getattr(info, "source", None) or ""
    return {
        "id": song_id,
        "song_name": getattr(info, "song_name", None) or "未知歌曲",
        "singers": getattr(info, "singers", None) or "未知歌手",
        "album": getattr(info, "album", None) or "-",
        "duration": getattr(info, "duration", None) or "-",
        "file_size": getattr(info, "file_size", None) or "-",
        "ext": ext.upper(),
        "source": source,
        "source_label": SOURCE_LABELS.get(source, source),
        "cover_url": getattr(info, "cover_url", None),
        "lossless": ext in LOSSLESS_EXTS,
        "has_url": bool(getattr(info, "download_url", None)),
    }


# ---------------------------------------------------------------------------
# Background workers
# ---------------------------------------------------------------------------
def worker_search(job_id, keyword, sources):
    stop = threading.Event()
    deadline = time.time() + 180

    def tick():
        while not stop.is_set():
            with LOCK:
                job = JOBS.get(job_id)
                if not job or job["status"] != "running":
                    break
                if time.time() > deadline:
                    job.update(status="error", progress=0, message="搜索超时",
                               error="该音源响应超时，请尝试其他音源或关闭高速模式")
                    break
                job["progress"] = min(88, job["progress"] + 2)
            stop.wait(0.8)

    threading.Thread(target=tick, daemon=True).start()
    try:
        update_job(job_id, message="正在连接音源并搜索...", progress=10)
        client = get_client(sources)
        results = client.search(keyword=keyword)
        rows = []
        for source, infos in (results or {}).items():
            for info in infos or []:
                song_id = uuid.uuid4().hex
                with LOCK:
                    SONGS[song_id] = {"info": info, "source": source}
                rows.append(serialize_song(song_id, info))
        update_job(job_id, status="done", progress=100,
                   message=f"共找到 {len(rows)} 首歌曲", data=rows)
    except Exception as err:
        traceback.print_exc()
        update_job(job_id, status="error", message="搜索失败", error=str(err))
    finally:
        stop.set()


def worker_download(job_id, song_ids):
    watcher_stop = threading.Event()
    try:
        with LOCK:
            picked = [SONGS[sid] for sid in song_ids if sid in SONGS]
        if not picked:
            raise RuntimeError("没有可下载的歌曲，请重新搜索")

        infos = []
        for entry in picked:
            info = entry["info"]
            info.work_dir = CONFIG["output_dir"]
            try:
                info._save_path = None
            except Exception:
                pass
            infos.append(info)

        targets = []
        for info in infos:
            try:
                path = Path(info.save_path)
                size = int(getattr(info, "file_size_bytes", None) or 0)
            except Exception:
                path, size = None, 0
            targets.append((info, path, size))

        def watch():
            while not watcher_stop.is_set():
                ratios = []
                for info, path, size in targets:
                    if path and path.exists():
                        current = path.stat().st_size
                        ratios.append(min(1.0, current / size) if size else 0.5)
                    else:
                        ratios.append(0.0)
                pct = int((sum(ratios) / max(1, len(ratios))) * 100)
                update_job(job_id, progress=min(99, pct),
                           message=f"正在下载 {len(infos)} 首歌曲 ({pct}%)")
                watcher_stop.wait(0.7)

        watcher_stop.clear()
        threading.Thread(target=watch, daemon=True).start()

        sources = list({entry["source"] for entry in picked})
        client = get_client(sources)
        update_job(job_id, message="正在解析下载地址并下载...", progress=5)
        downloaded = client.download(song_infos=infos)

        saved = []
        for info in downloaded or []:
            try:
                saved.append({"song_name": info.song_name,
                              "singers": info.singers,
                              "path": info.save_path,
                              "ext": info.ext})
            except Exception:
                pass
        update_job(job_id, status="done", progress=100,
                   message=f"下载完成，共 {len(saved)} 首", data=saved)
    except Exception as err:
        traceback.print_exc()
        update_job(job_id, status="error", message="下载失败", error=str(err))
    finally:
        watcher_stop.set()


# ---------------------------------------------------------------------------
# Flask app
# ---------------------------------------------------------------------------
app = Flask(__name__, static_folder=None)
CORS(app)


@app.route("/")
def index():
    return send_from_directory(APP_DIR, "index.html")


@app.route("/static/<path:filename>")
def static_files(filename):
    return send_from_directory(STATIC_DIR, filename)


@app.route("/api/bootstrap")
def bootstrap():
    return jsonify({"sources": SOURCES, "default_sources": DEFAULT_SOURCES,
                    "output_dir": CONFIG["output_dir"], "version": musicdl.__version__,
                    "fast_mode": bool(CONFIG.get("fast_mode", True))})


@app.route("/api/config", methods=["POST"])
def set_config():
    data = request.get_json(silent=True) or {}
    out = (data.get("output_dir") or "").strip()
    if out:
        path = Path(out).expanduser()
        try:
            path.mkdir(parents=True, exist_ok=True)
        except Exception as err:
            return jsonify({"ok": False, "error": str(err)}), 400
        CONFIG["output_dir"] = str(path.resolve())
        CLIENTS.clear()
    if "fast_mode" in data:
        CONFIG["fast_mode"] = bool(data["fast_mode"])
        apply_fast_mode(CONFIG["fast_mode"])
    save_config()
    return jsonify({"ok": True, "output_dir": CONFIG["output_dir"],
                    "fast_mode": CONFIG["fast_mode"]})


@app.route("/api/search", methods=["POST"])
def api_search():
    data = request.get_json(silent=True) or {}
    keyword = (data.get("keyword") or "").strip()
    sources = data.get("sources") or DEFAULT_SOURCES
    if not keyword:
        return jsonify({"error": "请输入搜索关键词"}), 400
    job_id = new_job("search")
    threading.Thread(target=worker_search, args=(job_id, keyword, sources), daemon=True).start()
    return jsonify({"job_id": job_id})


@app.route("/api/download", methods=["POST"])
def api_download():
    data = request.get_json(silent=True) or {}
    song_ids = data.get("ids") or []
    if not song_ids:
        return jsonify({"error": "请先选择要下载的歌曲"}), 400
    job_id = new_job("download")
    threading.Thread(target=worker_download, args=(job_id, song_ids), daemon=True).start()
    return jsonify({"job_id": job_id})


@app.route("/api/job/<job_id>")
def api_job(job_id):
    job = job_view(job_id)
    if not job:
        return jsonify({"error": "任务不存在"}), 404
    return jsonify(job)


@app.route("/api/files")
def api_files():
    folder = Path(CONFIG["output_dir"])
    files = []
    if folder.exists():
        for p in sorted(folder.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
            if p.is_file() and p.name != "download_results.pkl":
                files.append({"name": p.name, "size": p.stat().st_size,
                              "mtime": time.strftime("%Y-%m-%d %H:%M", time.localtime(p.stat().st_mtime))})
    return jsonify({"files": files[:100], "output_dir": str(folder)})


@app.route("/api/open-folder", methods=["POST"])
def open_folder():
    folder = CONFIG["output_dir"]
    try:
        if os.name == "nt":
            os.startfile(folder)  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", folder])
        else:
            subprocess.Popen(["xdg-open", folder])
        return jsonify({"ok": True})
    except Exception as err:
        return jsonify({"ok": False, "error": str(err)}), 400


if __name__ == "__main__":
    port = int(os.environ.get("MUSICDL_PORT", "8756"))
    print("=" * 58)
    print("  MusicDL Web Desktop 已启动")
    print(f"  请在浏览器打开: http://127.0.0.1:{port}")
    print(f"  下载目录: {CONFIG['output_dir']}")
    print("  按 Ctrl+C 退出")
    print("=" * 58)
    app.run(host="127.0.0.1", port=port, threaded=True, use_reloader=False)
