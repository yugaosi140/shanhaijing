"""山海夜行 · 静态资源分档索引、SHJPAK01 打包与 PWA / Service Worker / 前端缓存管理器."""

from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import struct
import sys
import threading
from typing import Any

MOCK_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_ROOT = os.path.abspath(os.path.join(MOCK_DIR, "..", "client"))
DEFAULT_CACHE_DIR = os.path.join(MOCK_DIR, "httpres_cache")

SHJPAK_MAGIC = b"SHJPAK01"
CHUNK_TARGET_BYTES = 6 * 1024 * 1024  # ~6 MB raw per online cache chunk

CTYPE_MAP = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".svg": "image/svg+xml",
    ".json": "application/json; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".html": "text/html; charset=utf-8",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".ogg": "audio/ogg",
    ".dbbin": "application/octet-stream",
    ".bin": "application/octet-stream",
    ".data": "application/octet-stream",
    ".fui": "application/octet-stream",
    ".txt": "text/plain; charset=utf-8",
    ".fnt": "text/plain; charset=utf-8",
    ".atlas": "text/plain; charset=utf-8",
    ".proto": "text/plain; charset=utf-8",
}

COMPRESSIBLE_EXTS = {
    ".js",
    ".json",
    ".css",
    ".html",
    ".proto",
    ".fnt",
    ".atlas",
    ".txt",
    ".svg",
}

_EXCLUDED_EXACT = {
    "/index_nav.html",
    "/index.html",
    "/battle/fight.json",
}

_EXCLUDED_PREFIXES = (
    "/h5/client_config/config/unzip/",
    "/sdk/",
    "/h5/sdk/",
)

_INDEX_LOCK = threading.Lock()
_CACHED_INDEX: dict[str, Any] | None = None
_CACHED_KEY: tuple[str, str] | None = None


def guess_ctype(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    if ext in CTYPE_MAP:
        return CTYPE_MAP[ext]
    guessed, _ = mimetypes.guess_type(path)
    return guessed or "application/octet-stream"


def _is_compressible(path: str) -> bool:
    return os.path.splitext(path)[1].lower() in COMPRESSIBLE_EXTS


def _load_core_res_urls(root_dir: str) -> set[str]:
    """Read Egret default.res.json groups (preload/login/guide/guide2) and companion sheet PNGs."""
    urls: set[str] = set()
    res_json_path = os.path.join(root_dir, "resource", "default.res.json")
    if not os.path.isfile(res_json_path):
        return urls
    try:
        with open(res_json_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        sys.stderr.write(f"[resource_cache] failed reading default.res.json: {exc}\n")
        return urls

    res_by_name: dict[str, dict[str, Any]] = {}
    for item in data.get("resources") or []:
        name = item.get("name")
        if name:
            res_by_name[str(name)] = item

    target_groups = {"preload", "login", "guide", "guide2"}
    for grp in data.get("groups") or []:
        if grp.get("name") not in target_groups:
            continue
        keys_str = str(grp.get("keys") or "")
        for key in keys_str.split(","):
            k = key.strip()
            if not k:
                continue
            item = res_by_name.get(k)
            if not item:
                continue
            rel = str(item.get("url") or "").replace("\\", "/").lstrip("/")
            if not rel:
                continue
            urls.add("/resource/" + rel)
            if item.get("type") == "sheet" and rel.lower().endswith(".json"):
                sheet_fp = os.path.join(root_dir, "resource", rel.replace("/", os.sep))
                if os.path.isfile(sheet_fp):
                    try:
                        with open(sheet_fp, "r", encoding="utf-8") as sf:
                            sheet_obj = json.load(sf)
                        img_name = sheet_obj.get("file")
                        if img_name:
                            parent_rel = os.path.dirname(rel).replace("\\", "/")
                            img_rel = f"{parent_rel}/{img_name}" if parent_rel else img_name
                            urls.add("/resource/" + img_rel.lstrip("/"))
                    except Exception as exc:
                        sys.stderr.write(f"[resource_cache] sheet parse error {sheet_fp}: {exc}\n")
    return urls


def _classify_tier(url_path: str, core_res_urls: set[str]) -> str | None:
    if url_path in _EXCLUDED_EXACT:
        return None
    for pref in _EXCLUDED_PREFIXES:
        if url_path.startswith(pref):
            return None

    if (
        url_path.startswith("/js/")
        or url_path.startswith("/css/")
        or url_path.startswith("/img/")
        or url_path == "/manifest.json"
        or url_path == "/h5/client_config/config/config.data"
        or url_path == "/resource/default.res.json"
        or url_path.startswith("/resource/proto/")
        or url_path.startswith("/resource/loginres/")
        or url_path in core_res_urls
    ):
        return "core"

    if url_path.startswith("/h5/httpres_shj/"):
        return "common"

    if url_path.startswith("/resource/"):
        return "full"

    return None


def _collect_files(root_dir: str, cache_dir: str) -> dict[str, list[dict[str, Any]]]:
    core_res_urls = _load_core_res_urls(root_dir)
    seen: dict[str, dict[str, Any]] = {}

    for base_dir in (root_dir, cache_dir):
        if not base_dir or not os.path.isdir(base_dir):
            continue
        for dirpath, _, filenames in os.walk(base_dir):
            for fname in filenames:
                if ".tmp." in fname:
                    continue
                fp = os.path.join(dirpath, fname)
                rel = os.path.relpath(fp, base_dir).replace(os.sep, "/")
                url_path = "/" + rel.lstrip("/")
                if url_path in seen:
                    continue
                tier = _classify_tier(url_path, core_res_urls)
                if tier is None:
                    continue
                try:
                    st = os.stat(fp)
                except OSError as exc:
                    sys.stderr.write(f"[resource_cache] stat failed {fp}: {exc}\n")
                    continue
                if st.st_size <= 0:
                    continue
                seen[url_path] = {
                    "p": url_path,
                    "fp": fp,
                    "t": guess_ctype(fp),
                    "s": int(st.st_size),
                    "m": int(st.st_mtime_ns),
                    "tier": tier,
                    "comp": _is_compressible(url_path),
                }

    tiers: dict[str, list[dict[str, Any]]] = {"core": [], "common": [], "full": []}
    for url_path in sorted(seen):
        item = seen[url_path]
        tiers[item["tier"]].append(item)
    return tiers


def _estimate_transfer(entries: list[dict[str, Any]]) -> int:
    total = 0
    for e in entries:
        total += max(1, int(e["s"] * 0.25)) if e["comp"] else e["s"]
    return total


def _build_chunks(tier: str, items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    cur: list[dict[str, Any]] = []
    cur_raw = 0

    def _flush() -> None:
        if not cur:
            return
        idx = len(chunks)
        h = hashlib.sha1()
        for it in cur:
            h.update(f"{it['p']}:{it['s']}:{it['m']};".encode("utf-8"))
        comp_bytes = sum(it["s"] for it in cur if it["comp"])
        raw_bytes = sum(it["s"] for it in cur)
        chunks.append(
            {
                "id": f"{tier}-{idx:03d}-{h.hexdigest()[:8]}",
                "idx": idx,
                "tier": tier,
                "url": f"/api/cache/pack/{tier}/{idx}.shjpak",
                "files": len(cur),
                "raw_bytes": raw_bytes,
                "est_transfer_bytes": _estimate_transfer(cur),
                "compressible": (comp_bytes * 10 > raw_bytes * 3),
                "items": list(cur),
            }
        )
        cur.clear()

    for it in items:
        if cur and (cur_raw + it["s"] > CHUNK_TARGET_BYTES):
            _flush()
            cur_raw = 0
        cur.append(it)
        cur_raw += it["s"]
        if cur_raw >= CHUNK_TARGET_BYTES:
            _flush()
            cur_raw = 0
    _flush()
    return chunks


def _build_index(root_dir: str, cache_dir: str) -> dict[str, Any]:
    tiers = _collect_files(root_dir, cache_dir)
    chunks_by_tier = {t: _build_chunks(t, tiers[t]) for t in ("core", "common", "full")}

    tier_summary: dict[str, Any] = {}
    for t in ("core", "common", "full"):
        items = tiers[t]
        t_chunks = chunks_by_tier[t]
        tier_summary[t] = {
            "files": len(items),
            "raw_bytes": sum(it["s"] for it in items),
            "est_transfer_bytes": _estimate_transfer(items),
            "chunks": [
                {
                    "id": c["id"],
                    "idx": c["idx"],
                    "url": c["url"],
                    "files": c["files"],
                    "raw_bytes": c["raw_bytes"],
                    "est_transfer_bytes": c["est_transfer_bytes"],
                    "compressible": c["compressible"],
                }
                for c in t_chunks
            ],
        }

    # Cumulative download package sizes for offline .shjpak
    cum_items = {
        "core": tiers["core"],
        "common": tiers["core"] + tiers["common"],
        "full": tiers["core"] + tiers["common"] + tiers["full"],
    }
    downloads = {
        t: {
            "url": f"/api/cache/download/{t}.shjpak",
            "filename": f"shj-{t}.shjpak",
            "files": len(lst),
            "raw_bytes": sum(it["s"] for it in lst),
        }
        for t, lst in cum_items.items()
    }

    total_files = sum(len(tiers[t]) for t in ("core", "common", "full"))
    total_raw = sum(sum(it["s"] for it in tiers[t]) for t in ("core", "common", "full"))
    return {
        "version": 1,
        "cache_name": "shj-assets-v6",
        "total_files": total_files,
        "total_raw_bytes": total_raw,
        "tiers": tier_summary,
        "downloads": downloads,
        "_tiers_items": tiers,
        "_cum_items": cum_items,
        "_chunks": chunks_by_tier,
    }


def invalidate_cache() -> None:
    global _CACHED_INDEX, _CACHED_KEY
    with _INDEX_LOCK:
        _CACHED_INDEX = None
        _CACHED_KEY = None


def _get_index(root_dir: str = DEFAULT_ROOT, cache_dir: str = DEFAULT_CACHE_DIR) -> dict[str, Any]:
    global _CACHED_INDEX, _CACHED_KEY
    key = (os.path.abspath(root_dir), os.path.abspath(cache_dir))
    with _INDEX_LOCK:
        if _CACHED_INDEX is not None and _CACHED_KEY == key:
            return _CACHED_INDEX
        idx = _build_index(key[0], key[1])
        _CACHED_INDEX = idx
        _CACHED_KEY = key
        return idx


def get_manifest(root_dir: str = DEFAULT_ROOT, cache_dir: str = DEFAULT_CACHE_DIR) -> dict[str, Any]:
    idx = _get_index(root_dir, cache_dir)
    return {
        "version": idx["version"],
        "cache_name": idx["cache_name"],
        "total_files": idx["total_files"],
        "total_raw_bytes": idx["total_raw_bytes"],
        "tiers": idx["tiers"],
        "downloads": idx["downloads"],
    }


def _build_shjpak_header(tier: str, items: list[dict[str, Any]]) -> bytes:
    entries = [{"p": it["p"], "t": it["t"], "s": it["s"]} for it in items]
    hdr_bytes = json.dumps(
        {"v": 1, "tier": tier, "entries": entries},
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return SHJPAK_MAGIC + struct.pack(">I", len(hdr_bytes)) + hdr_bytes


def build_chunk_bytes(
    tier: str,
    chunk_idx: int,
    root_dir: str = DEFAULT_ROOT,
    cache_dir: str = DEFAULT_CACHE_DIR,
) -> tuple[bytes, bool] | None:
    idx = _get_index(root_dir, cache_dir)
    chunks = idx["_chunks"].get(tier)
    if not chunks or chunk_idx < 0 or chunk_idx >= len(chunks):
        return None
    chunk = chunks[chunk_idx]
    items = chunk["items"]
    parts = [_build_shjpak_header(tier, items)]
    for it in items:
        with open(it["fp"], "rb") as f:
            data = f.read()
        if len(data) != it["s"]:
            raise ValueError(f"Size changed while packing {it['fp']}")
        parts.append(data)
    return b"".join(parts), bool(chunk["compressible"])


def prepare_download_stream(
    tier: str,
    root_dir: str = DEFAULT_ROOT,
    cache_dir: str = DEFAULT_CACHE_DIR,
) -> tuple[int, bytes, list[dict[str, Any]]] | None:
    if tier not in ("core", "common", "full"):
        return None
    idx = _get_index(root_dir, cache_dir)
    items = idx["_cum_items"][tier]
    header = _build_shjpak_header(tier, items)
    total_len = len(header) + sum(it["s"] for it in items)
    return total_len, header, items


PWA_MANIFEST_JSON = json.dumps(
    {
        "name": "山海夜行",
        "short_name": "山海夜行",
        "description": "山海夜行 · 离线可缓存单机版",
        "start_url": "/index_nav.html?yyplat=junhai&appFlag=1&uid=shjtest&autofight=0",
        "scope": "/",
        "display": "standalone",
        "orientation": "portrait",
        "background_color": "#14141c",
        "theme_color": "#14141c",
        "icons": [
            {
                "src": "/img/login_bg.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any",
            }
        ],
    },
    ensure_ascii=False,
    indent=2,
)


SW_JS = r"""/* 山海夜行 Service Worker - Cache-First Static Asset Accelerator */
const CACHE_NAME = 'shj-assets-v6';

const BYPASS_PREFIXES = [
  '/ws',
  '/api/',
  '/dot/',
  '/battle/',
  '/sdk/',
  '/h5/sdk/'
];

const BYPASS_EXACT = new Set([
  '/',
  '/index_nav.html',
  '/index.html',
  '/sw.js',
  '/pwa.webmanifest',
  '/shj-cache-ui.js',
  '/favicon.ico'
]);

const STATIC_PREFIXES = [
  '/js/',
  '/css/',
  '/img/',
  '/resource/',
  '/h5/httpres_shj/',
  '/h5/client_config/'
];

const STATIC_EXACT = new Set([
  '/manifest.json'
]);

function isBypass(pathname) {
  if (BYPASS_EXACT.has(pathname)) return true;
  for (let i = 0; i < BYPASS_PREFIXES.length; i++) {
    if (pathname.startsWith(BYPASS_PREFIXES[i])) return true;
  }
  return false;
}

function isStaticAsset(pathname) {
  if (STATIC_EXACT.has(pathname)) return true;
  for (let i = 0; i < STATIC_PREFIXES.length; i++) {
    if (pathname.startsWith(STATIC_PREFIXES[i])) return true;
  }
  return false;
}

self.addEventListener('install', (event) => {
  event.waitUntil(self.skipWaiting());
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(
        keys
          .filter((k) => k.startsWith('shj-assets-') && k !== CACHE_NAME)
          .map((k) => caches.delete(k))
      )
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;

  let url;
  try {
    url = new URL(req.url);
  } catch (e) {
    return;
  }
  if (url.origin !== self.location.origin) return;

  const pathname = url.pathname;
  if (isBypass(pathname) || !isStaticAsset(pathname)) {
    return;
  }

  const normalizedKey = url.origin + pathname;

  event.respondWith(
    caches.open(CACHE_NAME).then((cache) =>
      cache.match(normalizedKey, { ignoreSearch: true }).then((cached) => {
        if (cached) {
          return cached;
        }
        return fetch(req);
      })
    )
  );
});

self.addEventListener('message', (event) => {
  const data = event.data || {};
  const replyPort = event.ports && event.ports[0];
  const respond = (payload) => {
    if (replyPort) replyPort.postMessage(payload);
    else if (event.source && event.source.postMessage) event.source.postMessage(payload);
  };

  if (data.type === 'GET_STATS') {
    caches.open(CACHE_NAME).then((cache) => cache.keys()).then((keys) => {
      respond({ type: 'STATS', count: keys.length, cacheName: CACHE_NAME });
    }).catch((err) => {
      respond({ type: 'STATS', count: 0, error: String(err) });
    });
  } else if (data.type === 'CLEAR_CACHE') {
    caches.delete(CACHE_NAME).then((ok) => {
      respond({ type: 'CLEARED', cleared: ok });
    }).catch((err) => {
      respond({ type: 'CLEARED', cleared: false, error: String(err) });
    });
  }
});
"""


CACHE_UI_JS = r"""(function () {
  if (window.__SHJ_CACHE_UI_INIT) return;
  window.__SHJ_CACHE_UI_INIT = true;

  var CACHE_NAME = 'shj-assets-v6';
  var LS_DONE_KEY = 'shj_cache_done_chunks_v4';
  var LS_POS_KEY = 'shj_cache_pill_pos_v1';
  var manifestData = null;
  var activeAbort = null;
  var isRunning = false;
  var isPaused = false;
  var swStateText = '注册中...';
  var persistStateText = '检测中...';

  function fmtBytes(bytes) {
    bytes = Number(bytes || 0);
    if (bytes < 1024) return bytes + ' B';
    if (bytes < 1048576) return (bytes / 1024).toFixed(1) + ' KB';
    if (bytes < 1073741824) return (bytes / 1048576).toFixed(1) + ' MB';
    return (bytes / 1073741824).toFixed(2) + ' GB';
  }

  function getDoneSet() {
    try {
      var arr = JSON.parse(localStorage.getItem(LS_DONE_KEY) || '[]');
      return new Set(Array.isArray(arr) ? arr : []);
    } catch (e) {
      return new Set();
    }
  }

  function saveDoneSet(setObj) {
    try {
      localStorage.setItem(LS_DONE_KEY, JSON.stringify(Array.from(setObj)));
    } catch (e) {}
  }

  function registerSW() {
    if (!('serviceWorker' in navigator)) {
      swStateText = '当前浏览器不支持 SW (仍可用HTTP缓存)';
      return;
    }
    navigator.serviceWorker.register('/sw.js', { scope: '/' }).then(function (reg) {
      swStateText = reg.active ? '已激活 (离线优先)' : '已注册 (即将接管)';
      reg.addEventListener('updatefound', function () {
        swStateText = '已更新';
        refreshStats();
      });
      refreshStats();
    }).catch(function (err) {
      swStateText = '注册失败: ' + (err && err.message ? err.message : '需HTTPS');
      refreshStats();
    });

    if (navigator.storage && navigator.storage.persist) {
      navigator.storage.persisted().then(function (already) {
        if (already) {
          persistStateText = '已持久化 (不易被系统清理)';
          refreshStats();
          return;
        }
        return navigator.storage.persist().then(function (granted) {
          persistStateText = granted ? '已授予持久化' : '普通缓存 (建议添加到主屏幕)';
          refreshStats();
        });
      }).catch(function () {
        persistStateText = '浏览器默认策略';
      });
    } else {
      persistStateText = '浏览器默认策略';
    }
  }

  function parseShjpakHeader(buf) {
    if (buf.byteLength < 12) throw new Error('SHJPAK 文件过短');
    var u8 = new Uint8Array(buf);
    var magic = String.fromCharCode(u8[0], u8[1], u8[2], u8[3], u8[4], u8[5], u8[6], u8[7]);
    if (magic !== 'SHJPAK01') throw new Error('无效的资源包格式: ' + magic);
    var dv = new DataView(buf);
    var hdrLen = dv.getUint32(8, false);
    if (12 + hdrLen > buf.byteLength) throw new Error('SHJPAK 头部损坏');
    var hdrJson = new TextDecoder().decode(u8.subarray(12, 12 + hdrLen));
    var hdr = JSON.parse(hdrJson);
    return { hdrLen: hdrLen, hdr: hdr };
  }

  async function storeEntriesFromBuffer(cache, u8, startOffset, entries) {
    var origin = location.origin;
    var off = startOffset;
    var batch = [];
    var batchLimit = 24;
    for (var i = 0; i < entries.length; i++) {
      var ent = entries[i];
      var slice = u8.slice(off, off + ent.s);
      off += ent.s;
      var resp = new Response(slice, {
        status: 200,
        headers: {
          'Content-Type': ent.t || 'application/octet-stream',
          'Cache-Control': 'public, max-age=31536000, immutable'
        }
      });
      batch.push(cache.put(origin + ent.p, resp));
      if (batch.length >= batchLimit) {
        await Promise.all(batch);
        batch = [];
      }
    }
    if (batch.length > 0) {
      await Promise.all(batch);
    }
  }

  // ---- UI DOM Construction ----
  var style = document.createElement('style');
  style.textContent = [
    '#shj-cache-pill{position:fixed;right:10px;top:calc(env(safe-area-inset-top, 0px) + 10px);z-index:99990;',
    'background:rgba(18,20,30,0.78);color:#f3e6c2;border:1px solid rgba(243,210,130,0.45);',
    'border-radius:999px;padding:6px 11px;font:600 12px/1.2 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;',
    'backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px);cursor:pointer;user-select:none;',
    'box-shadow:0 4px 14px rgba(0,0,0,0.35);display:flex;align-items:center;gap:5px;touch-action:none;}',
    '#shj-cache-modal{position:fixed;inset:0;z-index:99995;background:rgba(8,10,16,0.72);display:none;',
    'align-items:center;justify-content:center;padding:14px;box-sizing:border-box;}',
    '#shj-cache-modal.open{display:flex;}',
    '#shj-cache-card{width:100%;max-width:410px;max-height:88vh;overflow-y:auto;background:#161824;color:#eef1f8;',
    'border:1px solid rgba(255,255,255,0.14);border-radius:16px;padding:16px;box-sizing:border-box;',
    'font:13px/1.5 -apple-system,BlinkMacSystemFont,"PingFang SC",sans-serif;box-shadow:0 16px 40px rgba(0,0,0,0.6);}',
    '.shj-c-head{display:flex;align-items:center;justify-content:space-between;margin-bottom:10px;}',
    '.shj-c-title{font-size:16px;font-weight:700;color:#f6d98c;}',
    '.shj-c-close{background:rgba(255,255,255,0.1);border:none;color:#fff;width:28px;height:28px;border-radius:50%;font-size:16px;cursor:pointer;}',
    '.shj-c-box{background:rgba(255,255,255,0.05);border:1px solid rgba(255,255,255,0.08);border-radius:12px;padding:10px 12px;margin-bottom:10px;}',
    '.shj-c-stat{display:flex;justify-content:space-between;font-size:12px;color:#b9c2d6;margin:2px 0;}',
    '.shj-c-stat b{color:#fff;}',
    '.shj-c-sec{font-size:12px;font-weight:700;color:#9eb2d8;margin:10px 0 6px;}',
    '.shj-c-btn{width:100%;border:none;border-radius:10px;padding:10px 12px;margin-bottom:7px;font-size:13px;font-weight:600;',
    'cursor:pointer;display:flex;justify-content:space-between;align-items:center;color:#fff;background:#26324d;text-align:left;}',
    '.shj-c-btn.primary{background:linear-gradient(135deg,#2a6fdb,#1f55b5);}',
    '.shj-c-btn.gold{background:linear-gradient(135deg,#b57f1d,#8f5e0c);}',
    '.shj-c-btn.danger{background:rgba(190,48,48,0.28);border:1px solid rgba(235,87,87,0.45);color:#ffb3b3;justify-content:center;}',
    '.shj-c-btn:disabled{opacity:0.55;cursor:not-allowed;}',
    '.shj-c-sub{font-size:11px;opacity:0.85;font-weight:400;}',
    '.shj-c-prog-wrap{display:none;background:rgba(0,0,0,0.28);border-radius:10px;padding:10px;margin:8px 0;}',
    '.shj-c-prog-wrap.show{display:block;}',
    '.shj-c-bar-bg{height:8px;background:rgba(255,255,255,0.12);border-radius:99px;overflow:hidden;margin:6px 0;}',
    '.shj-c-bar{height:100%;width:0%;background:linear-gradient(90deg,#4ea8ff,#5ce0b8);transition:width 0.15s;}',
    '.shj-c-row{display:flex;gap:8px;}',
    '.shj-c-row > button{flex:1;justify-content:center;margin-bottom:0;}',
    '.shj-c-dl-grid{display:grid;grid-template-columns:1fr 1fr 1fr;gap:6px;margin-bottom:8px;}',
    '.shj-c-dl{display:block;text-align:center;text-decoration:none;background:rgba(255,255,255,0.08);color:#dfe8ff;',
    'border-radius:8px;padding:7px 4px;font-size:11px;border:1px solid rgba(255,255,255,0.1);}',
    '.shj-c-tip{font-size:11px;color:#9aa5bf;line-height:1.45;margin-top:6px;}'
  ].join('');
  document.head.appendChild(style);

  var pill = document.createElement('div');
  pill.id = 'shj-cache-pill';
  pill.innerHTML = '<span>📦</span><span id="shj-pill-txt">缓存</span>';
  document.body.appendChild(pill);

  var modal = document.createElement('div');
  modal.id = 'shj-cache-modal';
  modal.innerHTML = [
    '<div id="shj-cache-card">',
    '  <div class="shj-c-head">',
    '    <div class="shj-c-title">📦 游戏资源缓存管理器</div>',
    '    <button class="shj-c-close" id="shj-c-close" type="button">✕</button>',
    '  </div>',
    '  <div class="shj-c-box">',
    '    <div class="shj-c-stat"><span>已缓存文件</span><b id="shj-st-files">统计中...</b></div>',
    '    <div class="shj-c-stat"><span>浏览器已用空间</span><b id="shj-st-quota">检测中...</b></div>',
    '    <div class="shj-c-stat"><span>离线引擎 (SW)</span><b id="shj-st-sw">检测中...</b></div>',
    '    <div class="shj-c-stat"><span>存储持久性</span><b id="shj-st-persist">检测中...</b></div>',
    '  </div>',
    '  <div class="shj-c-prog-wrap" id="shj-c-prog-wrap">',
    '    <div style="display:flex;justify-content:space-between;font-size:12px;">',
    '      <span id="shj-prog-label">准备中...</span>',
    '      <span id="shj-prog-speed">0 MB/s</span>',
    '    </div>',
    '    <div class="shj-c-bar-bg"><div class="shj-c-bar" id="shj-prog-bar"></div></div>',
    '    <div class="shj-c-row" style="margin-top:8px;">',
    '      <button class="shj-c-btn" id="shj-btn-pause" type="button">⏸ 暂停</button>',
    '      <button class="shj-c-btn danger" id="shj-btn-cancel" type="button">取消</button>',
    '    </div>',
    '  </div>',
    '  <div class="shj-c-sec">在线一键下载并写入手机浏览器缓存</div>',
    '  <button class="shj-c-btn primary" id="shj-btn-core" type="button">',
    '    <span>⚡ 缓存核心启动包</span><span class="shj-c-sub" id="shj-sz-core">计算中...</span>',
    '  </button>',
    '  <button class="shj-c-btn gold" id="shj-btn-common" type="button">',
    '    <span>🎮 缓存常用玩法包 (核心+常用)</span><span class="shj-c-sub" id="shj-sz-common">计算中...</span>',
    '  </button>',
    '  <button class="shj-c-btn" id="shj-btn-full" type="button">',
    '    <span>📦 缓存全部资源 (免流量)</span><span class="shj-c-sub" id="shj-sz-full">计算中...</span>',
    '  </button>',
    '  <div class="shj-c-sec">离线资源包文件（换新外网链接时可免重下）</div>',
    '  <div class="shj-c-dl-grid">',
    '    <a class="shj-c-dl" href="/api/cache/download/core.shjpak" download="shj-core.shjpak" id="shj-dl-core">⬇ 下载核心包</a>',
    '    <a class="shj-c-dl" href="/api/cache/download/common.shjpak" download="shj-common.shjpak" id="shj-dl-common">⬇ 下载常用包</a>',
    '    <a class="shj-c-dl" href="/api/cache/download/full.shjpak" download="shj-full.shjpak" id="shj-dl-full">⬇ 下载全量包</a>',
    '  </div>',
    '  <button class="shj-c-btn" id="shj-btn-import" type="button">',
    '    <span>📂 从手机本地导入 .shjpak 到缓存</span><span class="shj-c-sub">不走流量</span>',
    '  </button>',
    '  <input type="file" id="shj-file-input" accept=".shjpak,application/octet-stream" style="display:none" />',
    '  <button class="shj-c-btn danger" id="shj-btn-clear" type="button" style="margin-top:6px;">🗑 清空本地缓存</button>',
    '  <div class="shj-c-tip">📲 手动缓存模式：游玩过程不会自动后台下载或写入缓存；需要离线加速时，点击上方按钮手动缓存或导入 .shjpak 资源包即可。建议点浏览器菜单「添加到主屏幕」防止系统清理缓存。</div>',
    '</div>'
  ].join('');
  document.body.appendChild(modal);

  // Restore pill position & drag support
  try {
    var savedPos = JSON.parse(localStorage.getItem(LS_POS_KEY) || 'null');
    if (savedPos && typeof savedPos.left === 'number' && typeof savedPos.top === 'number') {
      pill.style.right = 'auto';
      pill.style.left = Math.max(4, Math.min(window.innerWidth - 70, savedPos.left)) + 'px';
      pill.style.top = Math.max(4, Math.min(window.innerHeight - 36, savedPos.top)) + 'px';
    }
  } catch (e) {}

  var dragState = null;
  pill.addEventListener('pointerdown', function (ev) {
    var rect = pill.getBoundingClientRect();
    dragState = { sx: ev.clientX, sy: ev.clientY, lx: rect.left, ty: rect.top, moved: false };
  });
  window.addEventListener('pointermove', function (ev) {
    if (!dragState) return;
    var dx = ev.clientX - dragState.sx;
    var dy = ev.clientY - dragState.sy;
    if (Math.abs(dx) > 6 || Math.abs(dy) > 6) dragState.moved = true;
    if (!dragState.moved) return;
    var nl = Math.max(4, Math.min(window.innerWidth - pill.offsetWidth - 4, dragState.lx + dx));
    var nt = Math.max(4, Math.min(window.innerHeight - pill.offsetHeight - 4, dragState.ty + dy));
    pill.style.right = 'auto';
    pill.style.left = nl + 'px';
    pill.style.top = nt + 'px';
  });
  window.addEventListener('pointerup', function () {
    if (!dragState) return;
    var wasMoved = dragState.moved;
    dragState = null;
    if (wasMoved) {
      var r = pill.getBoundingClientRect();
      try { localStorage.setItem(LS_POS_KEY, JSON.stringify({ left: r.left, top: r.top })); } catch (e) {}
    } else {
      modal.classList.add('open');
      loadManifest();
      refreshStats();
    }
  });

  document.getElementById('shj-c-close').addEventListener('click', function () {
    modal.classList.remove('open');
  });
  modal.addEventListener('click', function (ev) {
    if (ev.target === modal) modal.classList.remove('open');
  });

  async function loadManifest() {
    if (manifestData) return manifestData;
    try {
      var res = await fetch('/api/cache/manifest.json', { cache: 'no-store' });
      manifestData = await res.json();
      var t = manifestData.tiers;
      var cTrans = t.core.est_transfer_bytes;
      var mTrans = cTrans + t.common.est_transfer_bytes;
      var fTrans = mTrans + t.full.est_transfer_bytes;
      document.getElementById('shj-sz-core').textContent = t.core.files + ' 文件 · 约' + fmtBytes(cTrans);
      document.getElementById('shj-sz-common').textContent = (t.core.files + t.common.files) + ' 文件 · 约' + fmtBytes(mTrans);
      document.getElementById('shj-sz-full').textContent = manifestData.total_files + ' 文件 · 约' + fmtBytes(fTrans);
      var dl = manifestData.downloads;
      document.getElementById('shj-dl-core').textContent = '⬇ 核心 ' + fmtBytes(dl.core.raw_bytes);
      document.getElementById('shj-dl-common').textContent = '⬇ 常用 ' + fmtBytes(dl.common.raw_bytes);
      document.getElementById('shj-dl-full').textContent = '⬇ 全量 ' + fmtBytes(dl.full.raw_bytes);
      refreshStats();
    } catch (e) {
      document.getElementById('shj-sz-core').textContent = '清单加载失败';
    }
    return manifestData;
  }

  function updatePillVisual(pct, completed) {
    var txtEl = document.getElementById('shj-pill-txt');
    if (!txtEl) return;
    if (isRunning) {
      var p = Math.max(0, Math.min(100, Number(pct || 0)));
      var pStr = p.toFixed(0) + '%';
      pill.style.background = 'linear-gradient(90deg, rgba(42,111,219,0.88) ' + pStr + ', rgba(18,20,30,0.78) ' + pStr + ')';
      txtEl.textContent = (isPaused ? '⏸ ' : '⬇ ') + Math.round(p) + '%';
    } else if (completed) {
      pill.style.background = 'rgba(20,68,50,0.84)';
      txtEl.textContent = '✓ 已缓存';
    } else {
      pill.style.background = 'rgba(18,20,30,0.78)';
    }
  }

  async function refreshStats() {
    document.getElementById('shj-st-sw').textContent = swStateText;
    document.getElementById('shj-st-persist').textContent = persistStateText;
    try {
      if ('caches' in window) {
        var cache = await caches.open(CACHE_NAME);
        var keys = await cache.keys();
        var total = manifestData ? manifestData.total_files : '?';
        document.getElementById('shj-st-files').textContent = keys.length + ' / ' + total;
        if (!isRunning) {
          var isAllDone = manifestData && keys.length >= manifestData.total_files;
          if (isAllDone) {
            updatePillVisual(100, true);
          } else {
            updatePillVisual(0, false);
            document.getElementById('shj-pill-txt').textContent = keys.length > 0 ? ('缓存 ' + keys.length) : '缓存';
          }
        }
      } else {
        document.getElementById('shj-st-files').textContent = '需 HTTPS 或 localhost';
      }
    } catch (e) {
      document.getElementById('shj-st-files').textContent = '不可用';
    }
    try {
      if (navigator.storage && navigator.storage.estimate) {
        var est = await navigator.storage.estimate();
        document.getElementById('shj-st-quota').textContent = fmtBytes(est.usage || 0) + ' / ' + fmtBytes(est.quota || 0);
      } else {
        document.getElementById('shj-st-quota').textContent = '未知';
      }
    } catch (e) {}
  }

  function setControlsDisabled(disabled) {
    ['shj-btn-core', 'shj-btn-common', 'shj-btn-full', 'shj-btn-import', 'shj-btn-clear'].forEach(function (id) {
      var el = document.getElementById(id);
      if (el) el.disabled = disabled;
    });
  }

  function showProgress(label, pct, speedText, completed) {
    document.getElementById('shj-c-prog-wrap').classList.add('show');
    document.getElementById('shj-prog-label').textContent = label;
    document.getElementById('shj-prog-bar').style.width = Math.max(0, Math.min(100, pct)).toFixed(1) + '%';
    if (speedText !== undefined) {
      document.getElementById('shj-prog-speed').textContent = speedText;
    }
    updatePillVisual(pct, completed);
  }

  async function runTierCache(targetTier) {
    if (!('caches' in window)) {
      alert('当前环境不支持 Cache Storage（请使用 HTTPS 外网地址打开）');
      return;
    }
    if (isRunning) {
      return;
    }
    var mf = await loadManifest();
    if (!mf) return;

    var tierList = targetTier === 'core' ? ['core'] : (targetTier === 'common' ? ['core', 'common'] : ['core', 'common', 'full']);
    var chunks = [];
    tierList.forEach(function (t) {
      chunks = chunks.concat(mf.tiers[t].chunks || []);
    });
    var totalFiles = chunks.reduce(function (a, c) { return a + c.files; }, 0);
    var totalRaw = chunks.reduce(function (a, c) { return a + c.raw_bytes; }, 0);

    var doneSet = getDoneSet();
    var cache = await caches.open(CACHE_NAME);
    var existingKeys = await cache.keys();
    if (existingKeys.length === 0 && doneSet.size > 0) {
      doneSet.clear();
      saveDoneSet(doneSet);
    }

    var doneFiles = 0;
    var doneRaw = 0;
    for (var i = 0; i < chunks.length; i++) {
      if (doneSet.has(chunks[i].id)) {
        doneFiles += chunks[i].files;
        doneRaw += chunks[i].raw_bytes;
      }
    }

    isRunning = true;
    isPaused = false;
    setControlsDisabled(true);
    document.getElementById('shj-btn-pause').textContent = '⏸ 暂停';

    var startTime = Date.now();
    var sessionBytes = 0;
    var cancelled = false;

    try {
      for (var idx = 0; idx < chunks.length; idx++) {
        while (isPaused && isRunning) {
          showProgress('已暂停 (' + doneFiles + '/' + totalFiles + ' 文件)', (doneRaw / Math.max(1, totalRaw)) * 100, '暂停中');
          await new Promise(function (r) { setTimeout(r, 250); });
        }
        if (!isRunning) {
          cancelled = true;
          break;
        }
        var ch = chunks[idx];
        if (doneSet.has(ch.id)) continue;

        var pctBefore = (doneRaw / Math.max(1, totalRaw)) * 100;
        showProgress('分片 ' + (idx + 1) + '/' + chunks.length + ' (' + doneFiles + '/' + totalFiles + ' 文件)', pctBefore);

        activeAbort = new AbortController();
        var fetchOpts = { signal: activeAbort.signal, cache: 'no-store' };
        var resp = await fetch(ch.url, fetchOpts);
        if (!resp.ok) throw new Error('HTTP ' + resp.status);
        var buf = await resp.arrayBuffer();
        sessionBytes += buf.byteLength;

        var parsed = parseShjpakHeader(buf);
        var u8 = new Uint8Array(buf);
        await storeEntriesFromBuffer(cache, u8, 12 + parsed.hdrLen, parsed.hdr.entries || []);

        doneSet.add(ch.id);
        saveDoneSet(doneSet);
        doneFiles += ch.files;
        doneRaw += ch.raw_bytes;

        var elapsed = Math.max(0.1, (Date.now() - startTime) / 1000);
        var spd = (sessionBytes / 1048576 / elapsed).toFixed(2) + ' MB/s';
        showProgress('已缓存 ' + doneFiles + '/' + totalFiles + ' 文件', (doneRaw / Math.max(1, totalRaw)) * 100, spd);
        refreshStats();
      }
      if (!cancelled) {
        var allDone = targetTier === 'full';
        isRunning = false;
        showProgress('缓存完成! 共 ' + doneFiles + ' 个文件已离线可用', 100, '完成', allDone);
      }
    } catch (err) {
      isRunning = false;
      if (err && err.name === 'AbortError' && isPaused) {
        showProgress('已暂停 (' + doneFiles + '/' + totalFiles + ' 文件)', (doneRaw / Math.max(1, totalRaw)) * 100, '暂停中');
      } else if (err && err.name === 'AbortError') {
        showProgress('已暂停/取消 (已完成分片已保留)', (doneRaw / Math.max(1, totalRaw)) * 100, '已停止');
      } else {
        showProgress('出错: ' + (err && err.message ? err.message : err) + ' (可重试断点续传)', (doneRaw / Math.max(1, totalRaw)) * 100, '错误');
      }
    } finally {
      activeAbort = null;
      isRunning = false;
      isPaused = false;
      setControlsDisabled(false);
      refreshStats();
    }
  }

  document.getElementById('shj-btn-core').addEventListener('click', function () { runTierCache('core'); });
  document.getElementById('shj-btn-common').addEventListener('click', function () { runTierCache('common'); });
  document.getElementById('shj-btn-full').addEventListener('click', function () { runTierCache('full'); });

  document.getElementById('shj-btn-pause').addEventListener('click', function () {
    if (!isRunning) return;
    isPaused = !isPaused;
    this.textContent = isPaused ? '▶ 继续' : '⏸ 暂停';
  });

  document.getElementById('shj-btn-cancel').addEventListener('click', function () {
    isRunning = false;
    isPaused = false;
    if (activeAbort) {
      try { activeAbort.abort(); } catch (e) {}
    }
  });

  // Local .shjpak streaming import via file.slice()
  var fileInput = document.getElementById('shj-file-input');
  document.getElementById('shj-btn-import').addEventListener('click', function () {
    if (!('caches' in window)) {
      alert('当前环境不支持 Cache Storage（请使用 HTTPS 外网地址打开）');
      return;
    }
    fileInput.value = '';
    fileInput.click();
  });

  fileInput.addEventListener('change', async function () {
    var file = fileInput.files && fileInput.files[0];
    if (!file) return;
    setControlsDisabled(true);
    try {
      showProgress('正在解析资源包头...', 0, '本地导入');
      var headBuf = await file.slice(0, 12).arrayBuffer();
      if (headBuf.byteLength < 12) throw new Error('文件过小');
      var h8 = new Uint8Array(headBuf);
      var magic = String.fromCharCode(h8[0], h8[1], h8[2], h8[3], h8[4], h8[5], h8[6], h8[7]);
      if (magic !== 'SHJPAK01') throw new Error('不是有效的 .shjpak 资源包');
      var hdrLen = new DataView(headBuf).getUint32(8, false);
      var hdrBuf = await file.slice(12, 12 + hdrLen).arrayBuffer();
      var hdr = JSON.parse(new TextDecoder().decode(hdrBuf));
      var entries = hdr.entries || [];

      var cache = await caches.open(CACHE_NAME);
      var fileOffset = 12 + hdrLen;
      var totalFiles = entries.length;
      var i = 0;
      var MAX_BATCH_BYTES = 4 * 1024 * 1024;
      var MAX_BATCH_FILES = 40;

      while (i < totalFiles) {
        var batchEntries = [];
        var batchBytes = 0;
        var batchStart = fileOffset;
        while (i < totalFiles) {
          var ent = entries[i];
          if (batchEntries.length > 0 && (batchBytes + ent.s > MAX_BATCH_BYTES || batchEntries.length >= MAX_BATCH_FILES)) {
            break;
          }
          batchEntries.push(ent);
          batchBytes += ent.s;
          fileOffset += ent.s;
          i++;
          if (batchBytes >= MAX_BATCH_BYTES) break;
        }
        var sliceBuf = await file.slice(batchStart, batchStart + batchBytes).arrayBuffer();
        await storeEntriesFromBuffer(cache, new Uint8Array(sliceBuf), 0, batchEntries);
        var pct = (i / Math.max(1, totalFiles)) * 100;
        showProgress('本地导入中 ' + i + '/' + totalFiles + ' 文件', pct, '不耗流量');
      }
      showProgress('本地导入完成! 共 ' + totalFiles + ' 个文件', 100, '完成');
    } catch (err) {
      showProgress('导入失败: ' + (err && err.message ? err.message : err), 0, '错误');
    } finally {
      setControlsDisabled(false);
      refreshStats();
    }
  });

  document.getElementById('shj-btn-clear').addEventListener('click', async function () {
    if (!confirm('确定要清空已缓存的游戏资源吗？')) return;
    try {
      if ('caches' in window) await caches.delete(CACHE_NAME);
      localStorage.removeItem(LS_DONE_KEY);
      showProgress('缓存已清空', 0, '');
      setTimeout(function () {
        document.getElementById('shj-c-prog-wrap').classList.remove('show');
      }, 1500);
      refreshStats();
    } catch (e) {}
  });

  try { localStorage.removeItem('shj_auto_bg_cache_v1'); } catch (e) {}
  if ('caches' in window && caches.keys) {
    caches.keys().then(function (keys) {
      keys.forEach(function (k) {
        if (k.indexOf('shj-assets-') === 0 && k !== CACHE_NAME) {
          caches.delete(k);
        }
      });
    }).catch(function () {});
  }
  registerSW();
})();
"""
