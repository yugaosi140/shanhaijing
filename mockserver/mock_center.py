
"""山海夜行 · 本地 mock 中台（L2 半段）
- 静态托管 client/ 目录
- 拦截 /api/*，返回本地假数据
- 运行时改写 sdk/yueyuSDK_nav.js 的 serviceUrl 指向本机（不改磁盘文件）
"""
import argparse, base64, collections, gzip, json, math, mimetypes, os, re, select, shutil, socket, struct, sys, threading, time, urllib.error, urllib.request, zlib
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, quote

MOCK_DIR = os.path.dirname(os.path.abspath(__file__))
if MOCK_DIR not in sys.path:
    sys.path.insert(0, MOCK_DIR)

import resource_cache

ROOT = r"E:\com\山海经\client"
CACHE_DIR = os.path.join(MOCK_DIR, "httpres_cache")
OFFICIAL_2026_DIR = os.path.abspath(os.path.join(MOCK_DIR, "..", "tools", "gfsync", "official_2026"))
OFFICIAL_2026_CONFIG = os.path.join(OFFICIAL_2026_DIR, "config.data")
OFFICIAL_2026_RESMAP = os.path.join(OFFICIAL_2026_DIR, "resmap.json")
OFFICIAL_2026_NAMECONFIG = os.path.join(OFFICIAL_2026_DIR, "nameConfig.json")
OFFICIAL_2026_CONFIG_VER = "27.0.0.261853_12071837"
OFFICIAL_2026_RES_VER = "20.2.0_240283_202503031800"
HAS_OFFICIAL_2026 = os.path.isfile(OFFICIAL_2026_CONFIG) and os.path.isfile(OFFICIAL_2026_RESMAP)
OFFICIAL_2026_CLIENT_VER = "27.0.0.265060_11161552"
OFFICIAL_2026_MAIN = os.path.join(OFFICIAL_2026_DIR, "client_main.min.js")
OFFICIAL_2026_THM = os.path.join(OFFICIAL_2026_DIR, "client_thm.min.js")
OFFICIAL_2026_H5RES = os.path.join(OFFICIAL_2026_DIR, "h5", "res")
HAS_OFFICIAL_2026_CLIENT = os.path.isfile(OFFICIAL_2026_MAIN) and os.path.isfile(OFFICIAL_2026_THM)
HOST = "127.0.0.1"
PORT = 8810
WS_HOST = "127.0.0.1"
WS_PORT = 8811
UPSTREAM_CDN = "https://shjht01.shxyou.com"
OFFLINE_ONLY = os.environ.get("SHJ_ALLOW_UPSTREAM", "0").strip() != "1"

_GZ_CACHE_LOCK = threading.Lock()
_GZ_CACHE: dict[tuple[str, int, int], bytes] = {}
_GZ_CACHE_MAX = 64

_CDN_CACHE_MAX = 4096
_CDN_LOCK_GUARD = threading.Lock()
_CDN_PATH_LOCKS: dict[str, threading.Lock] = {}
_CDN_MISS_CACHE: set[str] = set()
_CDN_MISS_ORDER: collections.deque[str] = collections.deque()


def _get_cdn_path_lock(key: str) -> threading.Lock:
    """Return a bounded per-path mutex to deduplicate concurrent upstream CDN fetches."""
    with _CDN_LOCK_GUARD:
        lk = _CDN_PATH_LOCKS.get(key)
        if lk is not None:
            _CDN_PATH_LOCKS[key] = _CDN_PATH_LOCKS.pop(key)
            return lk
        while len(_CDN_PATH_LOCKS) >= _CDN_CACHE_MAX:
            evict_k = next((k for k, v in _CDN_PATH_LOCKS.items() if not v.locked()), None)
            if evict_k is None:
                evict_k = next(iter(_CDN_PATH_LOCKS))
            _CDN_PATH_LOCKS.pop(evict_k, None)
        lk = threading.Lock()
        _CDN_PATH_LOCKS[key] = lk
        return lk


def _is_cdn_miss(key: str) -> bool:
    """Thread-safe check against the bounded upstream CDN 404/403 negative cache."""
    with _CDN_LOCK_GUARD:
        return key in _CDN_MISS_CACHE


def _record_cdn_miss(key: str) -> None:
    """Record a missing CDN path while keeping negative cache size <= _CDN_CACHE_MAX."""
    with _CDN_LOCK_GUARD:
        if key in _CDN_MISS_CACHE:
            return
        while len(_CDN_MISS_CACHE) >= _CDN_CACHE_MAX:
            if _CDN_MISS_ORDER:
                old_k = _CDN_MISS_ORDER.popleft()
                _CDN_MISS_CACHE.discard(old_k)
            else:
                _CDN_MISS_CACHE.pop()
        _CDN_MISS_CACHE.add(key)
        _CDN_MISS_ORDER.append(key)


def _is_compressible_ctype(ctype: str) -> bool:
    low = (ctype or "").lower()
    return (
        low.startswith("text/")
        or "javascript" in low
        or "json" in low
        or "svg" in low
    )
TRANSPARENT_PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
)

_BGM_FALLBACK_POOL = (
    "bg_main.mp3",
    "bg_family.mp3",
    "bg_fight1.mp3",
    "bg_boxing.mp3",
    "bg_strike.mp3",
    "greekmain.mp3",
)


def _resolve_audio_fallback(bname: str) -> str:
    """Route missing .mp3 requests across distinct local BGM/SFX tracks without collapsing all BGMs."""
    stem = os.path.basename(str(bname or "").lower())
    if stem in {
        "award_sound.mp3",
        "bg_boxing.mp3",
        "bg_family.mp3",
        "bg_fight1.mp3",
        "bg_main.mp3",
        "bg_strike.mp3",
        "btn_back_nomutex.mp3",
        "btn_click_nomutex.mp3",
        "card.mp3",
        "duanweizhanpipei.mp3",
        "fight_win_sound.mp3",
        "greekmain.mp3",
        "hit_voice_nomutex.mp3",
        "open_module_nomutex.mp3",
        "power_up_sound.mp3",
        "recruit.mp3",
    }:
        return stem
    if any(k in stem for k in ("family", "guild", "home", "manor", "house")):
        return "bg_family.mp3"
    if any(k in stem for k in ("box", "arena", "pvp", "tournament", "kingwar", "sports", "jiujie", "wanjie")):
        return "bg_boxing.mp3"
    if any(k in stem for k in ("strike", "camp", "expedition", "adventure", "travel")):
        return "bg_strike.mp3"
    if any(k in stem for k in ("greek", "temple", "holy", "pantheon")):
        return "greekmain.mp3"
    if any(k in stem for k in ("match", "pipei", "ladder", "kf3v3")):
        return "duanweizhanpipei.mp3"
    if any(k in stem for k in ("fight", "battle", "boss", "war", "trial", "tower")):
        return "bg_fight1.mp3"
    is_bgm = stem.startswith("bg_") or any(k in stem for k in ("main", "shanhai", "music", "bgm"))
    if is_bgm:
        idx = zlib.crc32(stem.encode("utf-8")) % len(_BGM_FALLBACK_POOL)
        return _BGM_FALLBACK_POOL[idx]
    if any(k in stem for k in ("award", "reward", "gift", "box")):
        return "award_sound.mp3"
    if any(k in stem for k in ("win", "victory", "suc")):
        return "fight_win_sound.mp3"
    if any(k in stem for k in ("recruit", "draw", "chou", "star")):
        return "recruit.mp3"
    if "card" in stem:
        return "card.mp3"
    if any(k in stem for k in ("power", "up", "lv", "starup")):
        return "power_up_sound.mp3"
    if any(k in stem for k in ("back", "close", "exit", "cancel")):
        return "btn_back_nomutex.mp3"
    if any(k in stem for k in ("open", "pop", "win")):
        return "open_module_nomutex.mp3"
    if any(k in stem for k in ("hit", "atk", "hurt", "skill")):
        return "hit_voice_nomutex.mp3"
    return "btn_click_nomutex.mp3"


CTYPE_MAP = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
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
    ".atlas": "text/plain; charset=utf-8",
    ".proto": "text/plain; charset=utf-8",
}

def guess_ctype(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in CTYPE_MAP:
        return CTYPE_MAP[ext]
    guessed, _ = mimetypes.guess_type(path)
    return guessed or "application/octet-stream"

def j(obj, code=200):
    return code, json.dumps(obj, ensure_ascii=False).encode("utf-8")


def _safe_join(base_dir, rel_path):
    base_abs = os.path.abspath(base_dir)
    target_abs = os.path.abspath(os.path.join(base_abs, rel_path))
    if target_abs == base_abs or target_abs.startswith(base_abs + os.sep):
        return target_abs
    return None


INJECT_TEMPLATE = """<script>(function(){
  var LOG=[]; function L(s){LOG.push(s); try{console.log('[MOCK] '+s);}catch(e){}}
  window.__MOCKLOG = LOG;
  var __ORIGIN = (location.origin || ('http://127.0.0.1:__PORT__')) + '/';
  var __IS_HTTPS = (location.protocol === 'https:');
  var __IS_LOOPBACK = (location.hostname === '127.0.0.1' || location.hostname === 'localhost');
  var __WS_TARGET = (__IS_LOOPBACK && !__IS_HTTPS) ? (location.hostname + ':__WS_PORT__') : (location.host + '/ws');
  var __UID = (function(){
    try{
      var m = /[?&]uid=([^&#]+)/.exec(location.search);
      return m ? (decodeURIComponent(m[1]).trim() || 'shjtest') : 'shjtest';
    }catch(e){ return 'shjtest'; }
  })();

  // ---- R21A A2: 纯离线零外网泄漏拦截盾（XHR / fetch / sendBeacon / Image / window.open / WebSocket）----
  (function installOfflineNetShield(){
    if(window.__r21aOfflineNetShield) return;
    window.__r21aOfflineNetShield = true;
    var localOrigin = (location.origin || ('http://127.0.0.1:__PORT__')).replace(/\\/+$/, '');
    function isLocalHost(host){
      if(!host) return true;
      var h = String(host).toLowerCase();
      if(h === (location.host || '').toLowerCase() || h === (location.hostname || '').toLowerCase()) return true;
      return h === '127.0.0.1' || h === 'localhost' || h.indexOf('127.0.0.1:') === 0 || h.indexOf('localhost:') === 0;
    }
    function rewriteExternalUrl(rawUrl, isImage){
      try{
        if(typeof rawUrl !== 'string') return rawUrl;
        var s = rawUrl.trim();
        if(!s || s.indexOf('data:') === 0 || s.indexOf('blob:') === 0 || s.indexOf('about:') === 0 || s.indexOf('javascript:') === 0) return rawUrl;
        if(s.indexOf('//') === 0) s = location.protocol + s;
        if(!/^https?:\\/\\//i.test(s)) return rawUrl;
        var u = new URL(s);
        if(u.origin === localOrigin || isLocalHost(u.host) || isLocalHost(u.hostname)) return rawUrl;
        var path = u.pathname || '/';
        var qs = u.search || '';
        var lowerHost = (u.hostname || '').toLowerCase();
        var lowerPath = path.toLowerCase();
        if(lowerPath.indexOf('/h5/httpres_shj_hj/') === 0){
          return localOrigin + '/h5/httpres_shj/' + path.slice('/h5/httpres_shj_hj/'.length) + qs;
        }
        if(lowerPath.indexOf('/h5/httpres_shj/') === 0){
          return localOrigin + path + qs;
        }
        if(lowerPath.indexOf('/httpres/shj/') === 0){
          return localOrigin + '/h5/httpres_shj/' + path.slice('/httpres/shj/'.length) + qs;
        }
        if(lowerPath.indexOf('/h5/sdk/') === 0 || lowerPath.indexOf('/h5/client_config/') === 0 || lowerPath.indexOf('/h5/res_map/') === 0){
          return localOrigin + path + qs;
        }
        if(lowerPath.indexOf('/api/playerloginip/ip') === 0){
          return localOrigin + '/api/PlayerLoginIp/ip';
        }
        if(lowerPath.indexOf('/api/material/lists') === 0){
          return localOrigin + '/api/material/lists' + qs;
        }
        if(lowerPath.indexOf('/fcm/') === 0){
          return localOrigin + path + qs;
        }
        if(lowerPath.indexOf('/dot/') === 0 || lowerPath.indexOf('/logs/') === 0 || lowerPath.indexOf('sync_js') >= 0 || lowerHost.indexOf('dot') === 0 || lowerHost.indexOf('ta-colony') === 0 || lowerHost.indexOf('battle-shj') === 0){
          return localOrigin + '/dot/local_ok';
        }
        if(lowerPath.indexOf('/api/') === 0){
          return localOrigin + path + qs;
        }
        if(isImage || /\\.(png|jpg|jpeg|webp|gif)(\\?|$)/i.test(lowerPath)){
          return localOrigin + '/api/local/ext_pixel.png';
        }
        return localOrigin + '/api/local/ext_ok';
      }catch(e){
        return rawUrl;
      }
    }
    window.__shjRewriteExternalUrl = rewriteExternalUrl;
    try{
      if(window.XMLHttpRequest && XMLHttpRequest.prototype && !XMLHttpRequest.prototype.__r21aOpenPatched){
        XMLHttpRequest.prototype.__r21aOpenPatched = true;
        var origOpen = XMLHttpRequest.prototype.open;
        XMLHttpRequest.prototype.open = function(method, url){
          var args = Array.prototype.slice.call(arguments);
          if(typeof url === 'string'){
            var rewritten = rewriteExternalUrl(url, false);
            if(rewritten !== url){
              L('OFFLINE XHR rewrite: ' + url.slice(0, 90) + ' -> ' + rewritten);
              args[1] = rewritten;
            }
          }
          return origOpen.apply(this, args);
        };
      }
    }catch(e){}
    try{
      if(typeof window.fetch === 'function' && !window.fetch.__r21aPatched){
        var origFetch = window.fetch;
        var wrappedFetch = function(input, init){
          try{
            if(typeof input === 'string'){
              var rw = rewriteExternalUrl(input, false);
              if(rw !== input){
                L('OFFLINE fetch rewrite: ' + input.slice(0, 90) + ' -> ' + rw);
                input = rw;
              }
            }else if(input && typeof input.url === 'string'){
              var rw2 = rewriteExternalUrl(input.url, false);
              if(rw2 !== input.url){
                L('OFFLINE fetch(Req) rewrite: ' + input.url.slice(0, 90) + ' -> ' + rw2);
                input = new Request(rw2, input);
              }
            }
          }catch(e){}
          return origFetch.call(this, input, init);
        };
        wrappedFetch.__r21aPatched = true;
        window.fetch = wrappedFetch;
      }
    }catch(e){}
    try{
      if(navigator && typeof navigator.sendBeacon === 'function' && !navigator.sendBeacon.__r21aPatched){
        var origBeacon = navigator.sendBeacon.bind(navigator);
        var wrappedBeacon = function(url, data){
          var rw = rewriteExternalUrl(String(url || ''), false);
          if(rw !== String(url || '')){
            L('OFFLINE sendBeacon blocked: ' + String(url || '').slice(0, 90));
            return true;
          }
          return origBeacon(url, data);
        };
        wrappedBeacon.__r21aPatched = true;
        navigator.sendBeacon = wrappedBeacon;
      }
    }catch(e){}
    try{
      if(typeof window.open === 'function' && !window.open.__r21aPatched){
        var origWinOpen = window.open;
        var wrappedOpen = function(url){
          if(typeof url === 'string' && /^(?:https?:)?\\/\\//i.test(url.trim())){
            var rw = rewriteExternalUrl(url, false);
            if(rw !== url){
              L('OFFLINE window.open blocked: ' + url.slice(0, 90));
              return null;
            }
          }
          return origWinOpen.apply(this, arguments);
        };
        wrappedOpen.__r21aPatched = true;
        window.open = wrappedOpen;
      }
    }catch(e){}
    try{
      if(window.HTMLImageElement && Object.getOwnPropertyDescriptor){
        var desc = Object.getOwnPropertyDescriptor(HTMLImageElement.prototype, 'src');
        if(desc && desc.set && !desc.set.__r21aPatched){
          var origImgSet = desc.set;
          var wrappedImgSet = function(val){
            if(typeof val === 'string'){
              var rw = rewriteExternalUrl(val, true);
              if(rw !== val){
                L('OFFLINE Image.src rewrite: ' + val.slice(0, 90) + ' -> ' + rw);
                val = rw;
              }
            }
            return origImgSet.call(this, val);
          };
          wrappedImgSet.__r21aPatched = true;
          Object.defineProperty(HTMLImageElement.prototype, 'src', {
            configurable: true,
            enumerable: desc.enumerable,
            get: desc.get,
            set: wrappedImgSet
          });
        }
      }
    }catch(e){}
    try{
      if(typeof window.WebSocket === 'function' && !window.WebSocket.__r21aPatched){
        var OrigWS = window.WebSocket;
        var WrappedWS = function(url, protocols){
          var targetUrl = String(url || '');
          try{
            var u = new URL(targetUrl);
            if(!isLocalHost(u.host) && !isLocalHost(u.hostname)){
              var proto = __IS_HTTPS ? 'wss://' : 'ws://';
              targetUrl = proto + __WS_TARGET;
              L('OFFLINE WebSocket rewrite: ' + String(url).slice(0, 90) + ' -> ' + targetUrl);
            }
          }catch(e){}
          return protocols !== undefined ? new OrigWS(targetUrl, protocols) : new OrigWS(targetUrl);
        };
        WrappedWS.prototype = OrigWS.prototype;
        WrappedWS.CONNECTING = OrigWS.CONNECTING;
        WrappedWS.OPEN = OrigWS.OPEN;
        WrappedWS.CLOSING = OrigWS.CLOSING;
        WrappedWS.CLOSED = OrigWS.CLOSED;
        WrappedWS.__r21aPatched = true;
        window.WebSocket = WrappedWS;
      }
    }catch(e){}
  })();

  // ---- 0. 尽早接管 egret.ExternalInterface.addCallback ----
  function ei(){
    try{
      if(!window.egret || !egret.ExternalInterface) return;
      var EI = egret.ExternalInterface;
      if(EI.__wrapped) return;
      EI.__wrapped = true;
      window.__NCB = window.__NCB || {};
      var _add = EI.addCallback;
      EI.addCallback = function(name, fn){
        window.__NCB = window.__NCB || {};
        window.__NCB[name] = function(d){ try{ fn(d); }catch(e){ L('cb '+name+' ERR '+e.message); } };
        L('addCallback ' + name);
        try{ _add.call(EI, name, fn); }catch(e){}
        if(name === 'onAdinit'){
          setTimeout(function(){ try{ window.__NCB.onAdinit(''); }catch(e){} }, 50);
        }
      };
      var _call = EI.call;
      EI.call = function(name, arg){
        L('EI.call ' + name + ' ' + String(arg).slice(0,60));
        if(name === 'sdkAdShow'){
          setTimeout(function(){
            try{
              if(window.__NCB && typeof window.__NCB.onAdAward === 'function') window.__NCB.onAdAward('');
              else if(window.SdkUtils && typeof SdkUtils.onAdAward === 'function') SdkUtils.onAdAward();
            }catch(e){ L('onAdAward ERR ' + e.message); }
          }, 20);
        }
      };
    }catch(e){}
  }

  // ---- 1. 伪造原生桥 ----
  function bridge(){
    try{
      if(!window.XYLogin || !XYLogin.NativeHelper) return false;
      var NH = XYLogin.NativeHelper;
      if(NH.__patched) return true;
      NH.__patched = true;
      window.__NCB = window.__NCB || {};
      NH.addNativeCallBack = function(name, cb, thisObj){
        window.__NCB[name] = function(d){ try{ cb.call(thisObj, d); }catch(e){ L('cb '+name+' ERR '+e.message); } };
      };
      NH.callNative = function(name, data){
        L('callNative ' + name + ' ' + String(data).slice(0,120));
        if(window.__NCB && window.__NCB[name]) window.__NCB[name](data);
      };
      NH.login = function(){
        L('nativeLogin -> fake respond');
        setTimeout(function(){
          if(window.__NCB && window.__NCB.nativeLoginSuccess)
            window.__NCB.nativeLoginSuccess(JSON.stringify({uid:__UID, access_token:'localtoken', appFlag:0, time:Math.floor(Date.now()/1000)}));
        }, 150);
      };
      return true;
    }catch(e){ return false; }
  }

  // ---- 2. 伪造 YUSDK.loginVerify / login ----
  function sdk(){
    if(!window.YUSDK) return;
    var Y = window.YUSDK;
    Y.serviceUrl = __ORIGIN;
    Y.serviceURL = __ORIGIN;
    Y.httpResUrl = __ORIGIN + 'h5/httpres_shj/';
    Y.dotServiceUrl = __ORIGIN + 'dot/';
    Y.isHttps = __IS_HTTPS;
    Y.isProxyWss = __IS_HTTPS;
    if(typeof Y.removeLoadingUi === 'function' && !Y.__rmLoadingWrapped){
      Y.__rmLoadingWrapped = true;
      var _origRmUi = Y.removeLoadingUi;
      Y.removeLoadingUi = function(){
        if(Y.__rmLoadingCalled) return;
        Y.__rmLoadingCalled = true;
        return _origRmUi.apply(this, arguments);
      };
    }
    if(typeof Y.loadGame === 'function' && !Y.__loadGameWrapped){
      Y.__loadGameWrapped = true;
      var _origLoadGame = Y.loadGame;
      Y.loadGame = function(){
        try{
          if(Y.__loadGameCalled) return;
          var st = window.egret && egret.MainContext && egret.MainContext.instance && egret.MainContext.instance.stage;
          if(st){
            for(var i=0;i<st.numChildren;i++){
              var ch = st.getChildAt(i);
              if(ch && typeof ch.initMainGameScene === 'function'){ Y.__loadGameCalled = true; return; }
            }
          }
        }catch(e){}
        Y.__loadGameCalled = true;
        return _origLoadGame.apply(this, arguments);
      };
    }
    if(Y.__patched) return;
    Y.__patched = true;
    Y.certificationState = 1;
    Y.useFcm = false;
    Y.fcmTips = false;
    Y.fcmCharge = false;
    Y.fcmGameTime = false;
    Y.fcmEnterPop = false;
    Y.isClosePay = false;
    Y.onCertification = function(cb){
      try{
        Y.certificationState = 1;
        if(typeof cb === 'function') cb(true);
      }catch(e){}
      return true;
    };
    Y.shareState = function(){ return 1; };
    Y.focusState = function(){ return 1; };
    Y.addShortcutState = function(){ return 1; };
    Y.addShortcut = function(cb){ try{ if(typeof cb === 'function') cb(true); }catch(e){} return true; };
    Y.addColorSign = function(cb){
      L('YUSDK.addColorSign -> local pass');
      setTimeout(function(){ try{ if(typeof cb === 'function') cb(0); }catch(e){} }, 10);
      return true;
    };
    Y.onShare = function(arg){ L('YUSDK.onShare -> local pass'); return true; };
    Y.onFocus = function(cb){ try{ if(typeof cb === 'function') cb(true); }catch(e){} return true; };
    Y.subscribeAppMsg = function(cb){
      L('YUSDK.subscribeAppMsg -> local pass');
      setTimeout(function(){ try{ if(typeof cb === 'function') cb(0); }catch(e){} }, 20);
    };
    Y.wechatShare = function(t, e, cb, ctx){
      L('YUSDK.wechatShare -> local pass');
      var resObj = {status:1, code:0, isShare:true, result:{code:1}};
      setTimeout(function(){
        try{
          if(typeof cb === 'function') cb.call(ctx || null, resObj);
          if(Number(t) < 3 && window.SdkUtils){
            var wxCb = SdkUtils.wxShareCb;
            var wxObj = SdkUtils.wxShareCbObj;
            SdkUtils.wxStartShare = false;
            SdkUtils.wxShareCb = null;
            SdkUtils.wxShareCbObj = null;
            if(typeof wxCb === 'function') wxCb.apply(wxObj || null, [resObj]);
          }
        }catch(err){}
      }, 20);
    };
    Y.wechatShareByImage = function(t, e, cb){
      L('YUSDK.wechatShareByImage -> local pass');
      setTimeout(function(){ try{ if(typeof cb === 'function') cb({status:1, code:0, isShare:true, result:{code:1}}); }catch(err){} }, 20);
    };
    Y.getGameGift = function(t, cb){
      setTimeout(function(){ try{ if(typeof cb === 'function') cb({code:200, status:1, msg:'ok', data:{}}); }catch(err){} }, 20);
    };
    Y.openQQActivity = function(){ L('YUSDK.openQQActivity -> local pass'); return true; };
    Y.openWeChannelsEvent = function(t, cb){ setTimeout(function(){ try{ if(typeof cb === 'function') cb({code:0, status:1}); }catch(e){} }, 20); };
    Y.jumpWeChatMiniProgram = function(){ L('YUSDK.jumpWeChatMiniProgram -> local pass'); return true; };
    Y.jumpWeChatVideoChannel = function(){ L('YUSDK.jumpWeChatVideoChannel -> local pass'); return true; };
    Y.jumpQQRedActLink = function(){ L('YUSDK.jumpQQRedActLink -> local pass'); return true; };
    Y.qqHongbao = function(arg){
      L('YUSDK.qqHongbao -> local pass');
      setTimeout(function(){ try{ if(arg && typeof arg.callBack === 'function') arg.callBack(0); }catch(e){} }, 10);
      return true;
    };
    Y.customerService = function(){ L('YUSDK.customerService -> local pass'); return true; };
    Y.showClient = function(t, cb){
      var fn = typeof cb === 'function' ? cb : (typeof t === 'function' ? t : null);
      setTimeout(function(){ try{ if(fn) fn({code: 200, message: 'ok'}); }catch(e){} }, 10);
    };
    Y.getWeChatGameClubInfoByType = function(t, cb, ctx){
      var list = (Array.isArray(t) ? t : []).map(function(x){
        return {dataType: {type: (x && typeof x === 'object') ? x.type : x}, value: 10};
      });
      setTimeout(function(){ try{ if(typeof cb === 'function') cb.call(ctx || null, {code: 0, dataList: list}); }catch(e){} }, 10);
    };
    Y.getQQRedActNumOfPeople = function(cb){ setTimeout(function(){ try{ if(typeof cb === 'function') cb(10); }catch(e){} }, 10); };
    Y.getQQRedActGetNumOfPeople = function(cb){ setTimeout(function(){ try{ if(typeof cb === 'function') cb(10); }catch(e){} }, 10); };
    Y.h5InitAd = function(cb){
      try{ if(window.GameCache && GameCache.RoleCache) GameCache.RoleCache.initADSDK = true; }catch(e){}
      setTimeout(function(){ try{ if(typeof cb === 'function') cb({code:200, status:1, msg:'ok'}); }catch(e){} }, 10);
    };
    Y.h5ShowAd = function(adId, cb){
      L('YUSDK.h5ShowAd -> instant local reward');
      setTimeout(function(){
        try{ if(typeof cb === 'function') cb({code:0, data:{action:'onReward', isEnded:true}}); }catch(e){}
      }, 20);
    };
    Y.createRewardedVideoAd = function(adId){
      var closeCbs = [], loadCbs = [], errCbs = [];
      return {
        adUnitId: adId,
        load: function(){
          setTimeout(function(){ loadCbs.forEach(function(fn){ try{ fn(); }catch(e){} }); }, 10);
          return Promise.resolve();
        },
        show: function(){
          L('RewardedVideoAd.show -> instant local reward');
          setTimeout(function(){ closeCbs.forEach(function(fn){ try{ fn({isEnded:true}); }catch(e){} }); }, 20);
          return Promise.resolve();
        },
        onClose: function(fn){ if(typeof fn === 'function') closeCbs.push(fn); },
        offClose: function(fn){ closeCbs = fn ? closeCbs.filter(function(f){ return f !== fn; }) : []; },
        onLoad: function(fn){ if(typeof fn === 'function') loadCbs.push(fn); },
        offLoad: function(fn){ loadCbs = fn ? loadCbs.filter(function(f){ return f !== fn; }) : []; },
        onError: function(fn){ if(typeof fn === 'function') errCbs.push(fn); },
        offError: function(fn){ errCbs = fn ? errCbs.filter(function(f){ return f !== fn; }) : []; },
        destroy: function(){ closeCbs = []; loadCbs = []; errCbs = []; }
      };
    };
    Y.loginVerify = function(d, cb){
      L('loginVerify ' + JSON.stringify(d).slice(0,100));
      cb({status:1, uid:__UID, access_token:'localtoken', appFlag:0,
          unique_id:'local-1', yyplat:'junhai', yychannel:'1000',
          certificationState:1, useFcm:0, fcmCharge:0, fcmGameTime:0, fcmEnterPop:0, fcmTips:0, isClosePay:false});
    };
    Y.login = function(){ L('YUSDK.login'); if(Y.onLogin) Y.onLogin({uid:__UID, token:'localtoken'}); };
    Y.pay = function(m){
      try{
        L('YUSDK.pay ' + JSON.stringify(m || {}).slice(0, 120));
        if(window.GlobalVar) GlobalVar.isClosePay = false;
        if(window.GlobalView && GlobalView.removeLoadingSceneView) GlobalView.removeLoadingSceneView();
        var pid = (m && typeof m === 'object') ? +(m.productId || m.id || 0) : +m;
        var djq = (m && typeof m === 'object') ? m.djq : undefined;
        if(window.ProxyManager && ProxyManager.instance && ProxyManager.instance.charge && pid > 0){
          ProxyManager.instance.charge.reqChargeBuy(pid, djq);
        }
      }catch(e){ L('YUSDK.pay ERR ' + e.message); }
    };
    Y.getPayOrder = function(m, cb){
      L('YUSDK.getPayOrder -> free direct charge');
      Y.pay(m);
      try{ if(typeof cb === 'function') cb('local-free-order'); }catch(e){}
    };
    Y.sdkLoginData = {uid:__UID, game_channel_id:'1000', package_id:'9999'};
  }

  // ---- 3. 自动点「开始游戏」 ----

  // ---- 4. 直接调用 LoadView.checkLogin（绕过原生回调注册时序） ----
  function directLogin(){
    try{
      var st = egret.MainContext.instance.stage, target = null;
      (function walk(n, d){
        if(!n || target || d > 7) return;
        if(typeof n.checkLogin === 'function') target = n;
        for(var i=0;i<(n.numChildren||0);i++) walk(n.getChildAt(i), d+1);
      })(st, 0);
      if(!target){ L('checkLogin host not found'); return; }
      var payload = JSON.stringify({uid:__UID, access_token:'localtoken', appFlag:0, time:Math.floor(Date.now()/1000)});
      L('call checkLogin');
      setTimeout(function(){
        try{
          if(window.YUSDK && window.YUSDK.__loadGameCalled) return;
          var ld = {uid:__UID, yyplat:'junhai', yychannel:'1000', version_code:'__CLIENT_VER__',
                    time:Math.floor(Date.now()/1000), sign:'', appFlag:0, gcid:9999,
                    resUrl:'resource/', clientVersion:'', ws:__WS_TARGET};
          if(window.YUSDK && window.YUSDK.loadGame){ window.YUSDK.loadGame(ld); L('loadGame called'); }
          else L('no YUSDK.loadGame');
        }catch(e){ L('loadGame ERR '+e.message); }
      }, 1200);
      target.checkLogin(payload);
    }catch(e){ L('directLogin ERR ' + e.message); }
  }


  window.__shjPatchW17Proto = function(pj, pp){
    if(pj && typeof pj==='object'){
      if(!pj['16607']) pj['16607']='Req_Mist_CatchInfo';
      if(!pj['36607']) pj['36607']='Res_Mist_CatchInfo';
      if(!pj['11508']) pj['11508']='Req_Feedback';
      if(!pj['11522']) pj['11522']='Req_BindYqsQQ';
      if(!pj['31522']) pj['31522']='Res_BindYqsQQ';
    }
    if(typeof pp==='string'){
      var _w17Protos=[];
      if(pp.indexOf('message Req_Mist_CatchInfo')<0) _w17Protos.push('message Req_Mist_CatchInfo { optional int32 msg = 1; }');
      if(pp.indexOf('message Res_Mist_CatchInfo')<0) _w17Protos.push('message Res_Mist_CatchInfo { optional int32 suc = 1; repeated string infos = 2; }');
      if(pp.indexOf('message Req_Feedback')<0) _w17Protos.push('message Req_Feedback { optional int32 type = 1; optional string content = 2; }');
      if(pp.indexOf('message Req_BindYqsQQ')<0) _w17Protos.push('message Req_BindYqsQQ { optional string qq = 1; }');
      if(pp.indexOf('message Res_BindYqsQQ')<0) _w17Protos.push('message Res_BindYqsQQ { optional int32 suc = 1; }');
      var _nl=String.fromCharCode(10);
      if(_w17Protos.length) pp = pp + _nl + _w17Protos.join(_nl) + _nl;
    }
    return pp;
  };
  window.__shjEnsureW17SocketMsg = function(msg){
    if(!msg) return;
    window.__shjPatchW17Proto(msg.protoConfig, null);
    if(window.dcodeIO && dcodeIO.ProtoBuf && msg.protoFile && typeof msg.protoFile.build==='function' && !msg.protoFile.build('Req_Feedback')){
      try{ dcodeIO.ProtoBuf.loadProto(window.__shjPatchW17Proto(null, ''), msg.protoFile); }catch(e){}
    }
  };
  // ---- 5. 登录后自动建链：预取 proto -> 等 TimerUtils/ProxyManager/NetControl 就绪 -> initSocket ----
  window.__autoConnect = function(){
    if(window.__connecting) return; window.__connecting = true;
    var waitAndConnect = function(){
      try{
        if(!window.TimerUtils || !TimerUtils.instance || !Array.isArray(TimerUtils.instance.voPool) || !window.ProxyManager || !window.NetControl){
          setTimeout(waitAndConnect, 150);
          return;
        }
        if(window.GlobalVar && GlobalVar.isOnline){ window.__connecting = false; return; }
        if(!ProxyManager.instance.main) ProxyManager.instance.init();
        if(!NetControl.instance.socket){
          NetControl.instance.initSocket(__WS_TARGET);
        }
        L('autoConnect done');
      }catch(e){ L('autoConnect ERR '+e.message); window.__connecting=false; }
    };
    var finish = function(){ waitAndConnect(); };
    if(window.__PJ && window.__PP){ finish(); return; }
    Promise.all([
      fetch('resource/proto/proto_86e0e50b.json').then(function(r){return r.json();}),
      fetch('resource/proto/proto_7e2aef26.proto').then(function(r){return r.text();})
    ]).then(function(a){
      window.__PJ=a[0];
      window.__PP=window.__shjPatchW17Proto(window.__PJ, a[1]);
      if(!RES.__patched){ RES.__patched=true; var _g=RES.getRes.bind(RES);
        RES.getRes=function(n){
          if(n==='proto_json') return (window.__shjPatchW17Proto(window.__PJ, null), window.__PJ);
          if(n==='proto_proto') return (window.__PP=window.__shjPatchW17Proto(null, window.__PP));
          var res=_g(n);
          if(n==='proto_json' && res) window.__shjPatchW17Proto(res, null);
          if(n==='proto_proto' && typeof res==='string') res=window.__shjPatchW17Proto(null, res);
          return res;
        }; }
      if(!window.dcodeIO){ var s=document.createElement('script'); s.src='js/protobuf.min_395f6631.js'; s.onload=finish; s.onerror=finish; document.head.appendChild(s); }
      else finish();
    }).catch(function(e){ L('proto fetch ERR '+e.message); window.__connecting=false; });
  };


  // ---- 6. 连接看门狗：socket 在但未在线则重连 ----
  var lastTry = 0;
  function watchdog(){
    try{
      if(!window.NetControl || !window.GlobalVar) return;
      if(window.GlobalVar.isOnline) return;
      if(!window.__connected) return;
      var now = Date.now();
      if(now - lastTry < 6000) return;
      lastTry = now;
      try{ if(NetControl.instance.socket){ NetControl.instance.socket.close && NetControl.instance.socket.close(); NetControl.instance.socket = null; } }catch(e){}
      NetControl.instance.initSocket(__WS_TARGET);
      L('watchdog reconnect');
    }catch(e){}
  }

  // ---- 7. 持续关闭公告弹窗 ----
  function closeNotice(){
    try{
      if(!window.egret || !egret.MainContext || !egret.MainContext.instance) return;
      var st = egret.MainContext.instance.stage; if(!st) return;
      var hit = null;
      (function w(n, d){
        if(!n || hit || d > 9) return;
        try{
          var sn = String(n.skinName||'');
          if(sn === 'NoticeWindowSkin' || sn === 'LoginNoticeWindowSkin') { hit = n; return; }
        }catch(e){}
        for(var i=0;i<(n.numChildren||0);i++) w(n.getChildAt(i), d+1);
      })(st, 0);
      if(hit){ try{ hit.close ? hit.close() : (hit.parent && hit.parent.removeChild(hit)); L('notice closed'); }catch(e){} }
    }catch(e){}
  }

  // ---- 8. 角色数据就绪后自动点「开始游戏」 ----
  function autoStartGame(){
    try{
      if(window.__started) return;
      if(!window.GameCache || !GameCache.RoleCache || !GameCache.RoleCache.inited) return;
      var st = egret.MainContext.instance.stage, v = null;
      (function w(n, d){
        if(!n || v || d > 9) return;
        try{ if(typeof n.onStartGame === 'function') v = n; }catch(e){}
        for(var i=0;i<(n.numChildren||0);i++) w(n.getChildAt(i), d+1);
      })(st, 0);
      if(!v) return;
      v.sdkLoginSuccess = true;
      if(!v.curSelServer) v.curSelServer = {name:'本地一区', index:1, status:'1', version_code:'__CLIENT_VER__'};
      window.__started = true;
      L('autoStartGame -> onStartGame');
      v.onStartGame();
    }catch(e){ L('autoStartGame ERR '+e.message); }
  }
  var clicked = false;
  function autoStart(){
    if(clicked) return;
    if(/[?&]stoplogin=1/.test(location.search)) return;
    try{
      if(!window.egret || !egret.MainContext || !egret.MainContext.instance) return;
      var st = egret.MainContext.instance.stage; if(!st) return;
      var hit = null;
      (function walk(n, d){
        if(!n || hit || d > 7) return;
        try{
          if(n.touchEnabled){
            var b = n.getBounds();
            if(Math.round(b.width) === 257 && Math.round(b.height) === 68) hit = n;
          }
        }catch(e){}
        for(var i=0;i<(n.numChildren||0);i++) walk(n.getChildAt(i), d+1);
      })(st, 0);
      if(hit && typeof hit.onClickHandler === 'function'){
        hit.onClickHandler();
        clicked = true; L('auto-clicked start button');
        setTimeout(directLogin, 400);
        setTimeout(function(){ if(window.__autoConnect) window.__autoConnect(); }, 5000);
      }
    }catch(e){ L('autoStart ERR '+e.message); }
  }

  function patchGlobalVar(){
    try{
      if(!window.GlobalVar) return;
      var G = GlobalVar;
      if(!G.userId){ G.userId = __UID; }
      if(!G.plat) G.plat = 'junhai';
      if(!G.channel) G.channel = '1000';
      if(!G.versionCode || G.versionCode === '1.0') G.versionCode = '__CLIENT_VER__';
      if(!G.configVersion || G.configVersion === '1.0.local') G.configVersion = '__CFG_VER__';
      G.resourceVersion = '__RES_VER__';
      if(!G.loginTime) G.loginTime = Math.floor(Date.now()/1000);
      if(G.loginSign === undefined) G.loginSign = '';
      if(!G.serverId || isNaN(Number(G.serverId))) G.serverId = 1;
      else G.serverId = Number(G.serverId);
      if(G.fsStage === undefined || G.fsStage === null || isNaN(Number(G.fsStage))) G.fsStage = 0;
      if(G.fsLevel === undefined || G.fsLevel === null || isNaN(Number(G.fsLevel))) G.fsLevel = 0;
      if(!G.gcid) G.gcid = 9999;
      G.cdnRoot = __ORIGIN;
      G.serviceURL = __ORIGIN;
      G.httpresURL = __ORIGIN + 'h5/httpres_shj/';
      G.httpresMd5URL = __ORIGIN + 'h5/res/';
      if(window.URLManager && !URLManager.resourceMap) URLManager.resourceMap = {};
      if(window.GameCache && GameCache.PartnerCache) GameCache.PartnerCache.hasSpecialGenesis = true;
      G.isClosePay = false;
      G.useFcm = false;
      G.fcmTips = false;
      G.fcmCharge = false;
      G.fcmGameTime = false;
      G.fcmEnterPop = false;
      if(__IS_HTTPS || !__IS_LOOPBACK){
        G.isWSS = __IS_HTTPS;
        G.isProxyWSS = __IS_HTTPS;
      }
      if(window.NetControl && NetControl.prototype && !NetControl.prototype.__wsOriginPatched){
        NetControl.prototype.__wsOriginPatched = true;
        var _origInitSocket = NetControl.prototype.initSocket;
        NetControl.prototype.initSocket = function(addr){
          if(window.RES && typeof RES.getRes==='function' && !RES.__shjW17ProtoResPatched){
            RES.__shjW17ProtoResPatched=true;
            var _origResGet=RES.getRes.bind(RES);
            RES.getRes=function(n){
              var r=_origResGet(n);
              if(n==='proto_json' && r && window.__shjPatchW17Proto) window.__shjPatchW17Proto(r, null);
              if(n==='proto_proto' && typeof r==='string' && window.__shjPatchW17Proto) r=window.__shjPatchW17Proto(null, r);
              return r;
            };
          }
          var target = addr;
          if(!addr || String(addr).indexOf('undefined') >= 0 || __IS_HTTPS || !__IS_LOOPBACK){
            target = __WS_TARGET;
            if(window.GlobalVar){
              GlobalVar.isWSS = __IS_HTTPS;
              GlobalVar.isProxyWSS = __IS_HTTPS;
              var prevRm = GlobalVar.releaseMode;
              if(__IS_HTTPS && (!prevRm || prevRm === 0)){
                GlobalVar.releaseMode = 1;
                try{
                  var resS = _origInitSocket.call(this, target);
                  if(this.socket && this.socket.msg && window.__shjEnsureW17SocketMsg) window.__shjEnsureW17SocketMsg(this.socket.msg);
                  return resS;
                }finally{
                  GlobalVar.releaseMode = prevRm;
                }
              }
            }
          }
          var resN = _origInitSocket.call(this, target);
          if(this.socket && this.socket.msg && window.__shjEnsureW17SocketMsg) window.__shjEnsureW17SocketMsg(this.socket.msg);
          return resN;
        };
      }
      var _acProto = (window.ActivityCache && ActivityCache.prototype) || (window.GameCache && GameCache.ActivityCache && Object.getPrototypeOf(GameCache.ActivityCache));
      if(_acProto && _acProto.getVersionServer && !_acProto.__getVerSrvPatched){
        _acProto.__getVerSrvPatched = true;
        var _origGetVerSrv = _acProto.getVersionServer;
        _acProto.getVersionServer = function(t){
          try{
            if(!t || !window.Config || typeof Config.getActivityserverConfigByKey !== 'function') return null;
            var cfg = Config.getActivityserverConfigByKey(t);
            if(!cfg) return null;
            var v = _origGetVerSrv.apply(this, arguments);
            return v === undefined ? null : v;
          }catch(e){
            return null;
          }
        };
      }
      if(window.ThemeRecruitView && ThemeRecruitView.prototype && ThemeRecruitView.prototype.initShow && !ThemeRecruitView.prototype.__trvInitPatched){
        ThemeRecruitView.prototype.__trvInitPatched = true;
        var _origTrvInitShow = ThemeRecruitView.prototype.initShow;
        ThemeRecruitView.prototype.initShow = function(){
          try{
            if(!this.config){
              this.config = (this.data && this.data.config)
                || (this.data && this.data.act_id && window.Config && Config.configMap && Config.configMap.activityConfig && Config.configMap.activityConfig[String(this.data.act_id)])
                || (window.Config && Config.configMap && Config.configMap.activityConfig && Config.configMap.activityConfig["9010101"])
                || {};
            }
          }catch(e){}
          return _origTrvInitShow.apply(this, arguments);
        };
      }
      if(window.URLManager) URLManager.httpresUrlLen = G.httpresURL.length;
      if(G.newRole === undefined) G.newRole = 1;
      if(window.HTMLMediaElement && HTMLMediaElement.prototype && HTMLMediaElement.prototype.play && !HTMLMediaElement.prototype.__playAbortPatched){
        HTMLMediaElement.prototype.__playAbortPatched = true;
        var _origMediaPlay = HTMLMediaElement.prototype.play;
        HTMLMediaElement.prototype.play = function(){
          try{
            var p = _origMediaPlay.apply(this, arguments);
            if(p && typeof p.catch === 'function'){
              return p.catch(function(){});
            }
            return p;
          }catch(e){}
        };
      }
    }catch(e){}
  }

  // ---- 10. 配置表兜底与进入主城 ----
  function ensureFallbackConfigs(){
    try{
      if(window.GlobalVar){
        if(!GlobalVar.configVersion || GlobalVar.configVersion === '1.0.local') GlobalVar.configVersion = '__CFG_VER__';
        GlobalVar.resourceVersion = '__RES_VER__';
        GlobalVar.httpresMd5URL = __ORIGIN + 'h5/res/';
        if(GlobalVar.fsStage === undefined || GlobalVar.fsStage === null || isNaN(Number(GlobalVar.fsStage))) GlobalVar.fsStage = 0;
        if(GlobalVar.fsLevel === undefined || GlobalVar.fsLevel === null || isNaN(Number(GlobalVar.fsLevel))) GlobalVar.fsLevel = 0;
        GlobalVar.serverId = Number(GlobalVar.serverId) || 1;
      }
      if(window.URLManager && !URLManager.resourceMap) URLManager.resourceMap = {};
      if(window.GameCache && GameCache.PartnerCache) GameCache.PartnerCache.hasSpecialGenesis = true;
      if(!window.Config || !Config.configMap) return;
      var map = Config.configMap;
      var _buildRangeObj = function(startId, endId, makeItem){
        var out = {};
        for(var idx = startId; idx <= endId; idx++){
          out[String(idx)] = makeItem(idx);
        }
        return out;
      };

      if(!map.MainlookConfig){
        function makeMainlookEntry(title, musicName, musicRes){
          return new Proxy({
            name: title,
            music_name: musicName,
            music_res: musicRes,
            target_pre: "sys_",
            target_pos: [0, 0],
            resource: ["main_bg_01_jpg", "main_bg_02_jpg", "main_bg_03_jpg"],
            more_effect: [],
            particle_effect: null
          }, {
            get: function(t, p){
              if(p in t) return t[p];
              if(typeof p === 'symbol' || p === 'toJSON' || p === 'then') return undefined;
              return {white_pos: [0, 0], eff_pos: [0, 0]};
            }
          });
        }
        Config.addConfig("MainlookConfig", {
          "60500001": makeMainlookEntry("异界山海", "异界山海", "bg_main"),
          "60500002": makeMainlookEntry("宗族秘境", "宗族秘境", "bg_family"),
          "60500003": makeMainlookEntry("山海出征", "山海出征", "bg_strike"),
          "60500004": makeMainlookEntry("演武擂台", "演武擂台", "bg_boxing"),
          "60500005": makeMainlookEntry("圣域神殿", "圣域神殿", "greekmain"),
          "60500006": makeMainlookEntry("决战洪荒", "决战洪荒", "bg_fight1")
        });
      }else{
        var _mlDefaults = {
          "60500001": ["异界山海", "bg_main"],
          "60500002": ["宗族秘境", "bg_family"],
          "60500003": ["山海出征", "bg_strike"],
          "60500004": ["演武擂台", "bg_boxing"],
          "60500005": ["圣域神殿", "greekmain"],
          "60500006": ["决战洪荒", "bg_fight1"]
        };
        for(var mlk in _mlDefaults){
          var mlEntry = map.MainlookConfig[mlk] || {};
          if(!mlEntry.music_name) mlEntry.music_name = _mlDefaults[mlk][0];
          if(!mlEntry.music_res) mlEntry.music_res = _mlDefaults[mlk][1];
          if(!mlEntry.name) mlEntry.name = _mlDefaults[mlk][0];
          map.MainlookConfig[mlk] = mlEntry;
        }
      }
      if(window.HTMLMediaElement && HTMLMediaElement.prototype && HTMLMediaElement.prototype.play && !HTMLMediaElement.prototype.__playAbortPatched){
        HTMLMediaElement.prototype.__playAbortPatched = true;
        var _origMediaPlay2 = HTMLMediaElement.prototype.play;
        HTMLMediaElement.prototype.play = function(){
          try{
            var p = _origMediaPlay2.apply(this, arguments);
            if(p && typeof p.catch === 'function'){
              return p.catch(function(){});
            }
            return p;
          }catch(e){}
        };
      }
      if(window.SoundMusic && SoundMusic.prototype && !SoundMusic.prototype.__soundSafePatched){
        SoundMusic.prototype.__soundSafePatched = true;
        var _origMusicStart = SoundMusic.prototype.startPay;
        SoundMusic.prototype.startPay = function(){
          try{ return _origMusicStart.apply(this, arguments); }catch(e){}
        };
      }
      if(window.SoundEffects && SoundEffects.prototype && !SoundEffects.prototype.__soundSafePatched){
        SoundEffects.prototype.__soundSafePatched = true;
        var _origFxStart = SoundEffects.prototype.startPay;
        SoundEffects.prototype.startPay = function(){
          try{ return _origFxStart.apply(this, arguments); }catch(e){}
        };
        if(SoundEffects.prototype.startPayBtn){
          var _origFxBtn = SoundEffects.prototype.startPayBtn;
          SoundEffects.prototype.startPayBtn = function(){
            try{ return _origFxBtn.apply(this, arguments); }catch(e){}
          };
        }
      }
      var _shIcon20011 = {key: "20011", icon_pos: 3, open: "SHANHAI_WINDOW", name: "山海世界", icon: "shanhai_icon", sort: 20, x: 0, y: 0, layout: [[100, 100], [560, 520], [0, 0], [0, 0], [0, 0]], ui: [], layout_debug: 0};
      if(map.systemiconConfig){
        var si = map.systemiconConfig;
        for(var sk in si){
          if(si[sk] && si[sk].layout_debug) si[sk].layout_debug = 0;
        }
        if(!si["20011"]) si["20011"] = _shIcon20011;
      }
      if(window.Config && typeof Config.getSystemiconConfig === "function" && !Config.__sysIconGuard){
        Config.__sysIconGuard = true;
        var _origGetSysIcon = Config.getSystemiconConfig.bind(Config);
        Config.getSystemiconConfig = function(){
          var res = _origGetSysIcon();
          if(res && typeof res === "object" && !res["20011"]){
            res["20011"] = _shIcon20011;
          }
          return res;
        };
      }
      if(window.Config && Config.getSystemiconConfig){
        var siLive = Config.getSystemiconConfig();
        if(siLive){
          for(var sk2 in siLive){
            if(siLive[sk2] && siLive[sk2].layout_debug) siLive[sk2].layout_debug = 0;
          }
          if(!siLive["20011"]) siLive["20011"] = _shIcon20011;
        }
      }
      var defaultRandomPics = [60000003, 60000004, 60000005, 60000006, 60000007, 60000008, 60000009, 60000010, 60000011, 60000012];
      function patchRecruitPools(tbl){
        if(!tbl || typeof tbl !== 'object') return;
        for(var pk in tbl){
          var pv = tbl[pk];
          if(!pv || typeof pv !== 'object') continue;
          if(pv["10"] && typeof pv["10"] === 'object' && (!Array.isArray(pv["10"].random_pic) || pv["10"].random_pic.length < 10)){
            pv["10"].random_pic = defaultRandomPics.slice();
          }
          if(pv["1"] && typeof pv["1"] === 'object' && pv["1"]["10"] && typeof pv["1"]["10"] === 'object' && (!Array.isArray(pv["1"]["10"].random_pic) || pv["1"]["10"].random_pic.length < 10)){
            pv["1"]["10"].random_pic = defaultRandomPics.slice();
          }
        }
      }
      if(map.recruitConfig){
        patchRecruitPools(map.recruitConfig);
        if(map.recruitConfig["101"]) patchRecruitPools(map.recruitConfig["101"]);
        if(map.recruitConfig["102"]) patchRecruitPools(map.recruitConfig["102"]);
      }
      if(window.Config && Config.getRecruitConfig){
        patchRecruitPools(Config.getRecruitConfig());
      }
      if(map.areaConfig && !map.areaConfig.country){
        var srcProv = map.areaConfig.province || {"未设置": ["未设置"]};
        var provObj = {};
        var provKeys = Object.keys(srcProv);
        var allIds = [];
        for(var pi=0; pi<provKeys.length; pi++){
          var pk = String(pi + 1);
          provObj[pk] = {dec: provKeys[pi], city: Array.isArray(srcProv[provKeys[pi]]) ? srcProv[provKeys[pi]] : ["未设置"]};
          if(pi > 0) allIds.push(pk);
        }
        map.areaConfig.country = { province: provObj, area: { "全国": allIds } };
      }
      if(!map.artifactConfig || !map.artifactConfig["1"] || !map.artifactConfig["6"]){
        var _artDefs = [
          [1, "诛仙剑", 12900010, 401001001, 5000, 500],
          [2, "神农鼎", 12900020, 401002001, 6000, 600],
          [3, "盘古斧", 12900030, 401003001, 7000, 700],
          [4, "射日弓", 12900040, 401004001, 8000, 800],
          [5, "东皇钟", 12900050, 401005001, 9000, 900],
          [6, "女娲石", 12900060, 401006001, 10000, 1000]
        ];
        var _artObj = map.artifactConfig && typeof map.artifactConfig === "object" ? map.artifactConfig : {};
        for(var ai = 0; ai < _artDefs.length; ai++){
          var ad = _artDefs[ai];
          if(map.skillConfig && map.skillConfig[String(ad[3])] && map.skillConfig[String(ad[3])].energy === undefined){
            map.skillConfig[String(ad[3])].energy = 100;
          }
          var aEntry = {
            id: ad[0], name: ad[1], public_id: ad[2], star_level: 1, quality: 5,
            rank: ad[0], show: 1, skill_id: ad[3],
            base_att: {"1001": ad[4], "1002": ad[5]},
            expend: [[200000002, 50000], [201000007, 10]],
            unlock_cost: [[200000002, 50000]],
            unlock_cost_2: [[200000002, 50000]], talent: [1, 2, 3, 4, 5], next_id: 0
          };
          if(!_artObj[String(ad[0])]){
            _artObj[String(ad[0])] = aEntry;
          }
          // ShenQiView.getLeftTabData also looks up Config.getArtifactConfigByKey(Number(public_id) + 1)
          if(!_artObj[String(ad[2] + 1)]){
            _artObj[String(ad[2] + 1)] = Object.assign({}, _artObj[String(ad[0])], {id: ad[2] + 1});
          }
        }
        Config.addConfig("artifactConfig", _artObj);
      }
      if(map.skillConfig && !map.skillConfig.__artEnergyPatched){
        var _artSkIds = ["401001001","401002001","401003001","401004001","401005001","401006001"];
        for(var ask = 0; ask < _artSkIds.length; ask++){
          var sRow = map.skillConfig[_artSkIds[ask]];
          if(sRow && (sRow.energy === undefined || sRow.energy === null)){
            sRow.energy = 100;
          }
        }
        Object.defineProperty(map.skillConfig, "__artEnergyPatched", {value: true, enumerable: false, configurable: true});
      }
      if(map.skillConfig && !map.skillConfig.__powerEffectPatched){
        Object.keys(map.skillConfig).forEach(function(sk){
          var r = map.skillConfig[sk];
          if(r && r.power_effect && !Array.isArray(r.power_effect)) r.power_effect = [r.power_effect];
        });
        Object.defineProperty(map.skillConfig, "__powerEffectPatched", {value: true, enumerable: false, configurable: true});
      }
      var _fillArtifactPathway = function(targetPathway){
        var defPw = {source: "活动/副本解锁", location: "山海神器"};
        for(var pwi=1; pwi<=20; pwi++){
          if(!targetPathway[String(pwi)]) targetPathway[String(pwi)] = defPw;
        }
        if(map.artifactConfig){
          Object.keys(map.artifactConfig).forEach(function(ak){
            var arow = map.artifactConfig[ak];
            if(!arow || typeof arow !== "object") return;
            if(!targetPathway[String(ak)]) targetPathway[String(ak)] = defPw;
            if(arow.id !== undefined && arow.id !== null && !targetPathway[String(arow.id)]){
              targetPathway[String(arow.id)] = defPw;
            }
            if(arow.public_id !== undefined && arow.public_id !== null && !targetPathway[String(arow.public_id)]){
              targetPathway[String(arow.public_id)] = defPw;
            }
          });
        }
        return targetPathway;
      };
      if(!map.artifactgeneralConfig){
        Config.addConfig("artifactgeneralConfig", {
          general: {energy_upper: 100},
          unlock: {"1": 1, "2": 1, "3": 1, "4": 1, "5": 1, "6": 1},
          reset_expend: [[200000003, 50]],
          forge: {forge_max: 10, expend: [[200000002, 10000]], "return": [[200000002, 10000]], limit: [10]},
          dlc: {},
          god_stone_open: 99,
          pathway: _fillArtifactPathway({})
        });
      }else{
        map.artifactgeneralConfig.general = map.artifactgeneralConfig.general || {energy_upper: 100};
        if(!map.artifactgeneralConfig.unlock) map.artifactgeneralConfig.unlock = {"1": 1, "2": 1, "3": 1, "4": 1, "5": 1, "6": 1};
        if(!map.artifactgeneralConfig.reset_expend) map.artifactgeneralConfig.reset_expend = [[200000003, 50]];
        map.artifactgeneralConfig.forge = map.artifactgeneralConfig.forge || {forge_max: 10, expend: [[200000002, 10000]], "return": [[200000002, 10000]], limit: [10]};
        if(!map.artifactgeneralConfig.forge["return"]) map.artifactgeneralConfig.forge["return"] = [[200000002, 10000]];
        map.artifactgeneralConfig.dlc = map.artifactgeneralConfig.dlc || {};
        if(map.artifactgeneralConfig.god_stone_open === undefined) map.artifactgeneralConfig.god_stone_open = 99;
        map.artifactgeneralConfig.pathway = _fillArtifactPathway(map.artifactgeneralConfig.pathway || {});
      }
      if(!map.artifactGiftConfig){
        Config.addConfig("artifactGiftConfig", _buildRangeObj(1, 30, function(gid){
          return {id: gid, times: 5, level_limit: 1, talent_type: 1, dec: "攻击+5%", expend: [[200000002, 10000]], "return": [[200000002, 10000]]};
        }));
      }
      if(!map.artifactWakGenConfig){
        Config.addConfig("artifactWakGenConfig", {
          main_dlc_day: 9999,
          quality: 99,
          waking_star: 99,
          wak_condition: {"1": {intensify: 1, talent: 1}, "2": {intensify: 1, talent: 1}},
          wak_exp: {"1": [200000002, 999], "2": [200000002, 999]},
          wak_att: {"1": {"1001": 0, "1002": 0}, "2": {"1001": 0, "1002": 0}, "3": {"1001": 0, "1002": 0}, "4": {"1001": 0, "1002": 0}},
          wak_dec: {"1": "", "2": "", "3": "", "4": "", "5": ""},
          wak_quality: 5,
          special_exp: [200000002, 999]
        });
      }
      if(!map.BuffCollectConfig){
        Config.addConfig("BuffCollectConfig", {
          ignoring_shield: [],
          resurgence: [605],
          dot: [401, 402, 404, 408, 704, 706, 716, 717],
          shield: [903, 9003, 9004, 9010],
          dispel: [403, 408]
        });
      }
      if(!map.artifactLevelConfig || !map.artifactLevelConfig["1"] || map.artifactLevelConfig["1"].coef === undefined || !map.artifactLevelConfig["1"]["return"]){
        var _artLvObj = {};
        var _cumGold = 0;
        var _cumEss = 0;
        for(var alv = 0; alv <= 200; alv++){
          var eff = Math.max(1, alv);
          var row = {
            coef: 0.05,
            "return": [[200000002, _cumGold], [201000007, _cumEss]],
            attribute: {"1001": eff * 500, "1002": eff * 50}
          };
          if(alv < 200){
            var stepGold = eff * 5000;
            var stepEss = eff * 5;
            row.expend = [[200000002, stepGold], [201000007, stepEss]];
            _cumGold += stepGold;
            _cumEss += stepEss;
          }
          _artLvObj[String(alv)] = row;
        }
        Config.addConfig("artifactLevelConfig", _artLvObj);
      }
      if(window.GlobalView && typeof GlobalView.opensqbackAlert === "function" && !GlobalView.__sqBackPatched){
        Object.defineProperty(GlobalView, "__sqBackPatched", {value: true, enumerable: false, configurable: true});
        var _origOpenSqBack = GlobalView.opensqbackAlert;
        GlobalView.opensqbackAlert = function(sqId, sure, cancel, title){
          var effId = sqId;
          if(effId !== undefined && effId !== null && String(effId).indexOf("129") !== 0 && window.Config && Config.getArtifactConfigByKey){
            var ac = Config.getArtifactConfigByKey(effId);
            if(ac && ac.public_id && String(ac.public_id).indexOf("129") === 0){
              effId = ac.public_id + 1;
            }
          }
          return _origOpenSqBack.call(this, effId, sure, cancel, title);
        };
      }
      if(!map.FashionConfig || !map.FashionConfig.fashion_config || !map.FashionConfig.fashion_config["12010200"] || !map.FashionConfig.config || !map.FashionConfig.config.score_modulus){
        var fBase = {
          id: 12010200, same_id: 12010200, name: "朱雀霓裳", star: 0, quality: 5,
          attribute: {"1001": 1000, "1002": 100}, attribute_occupation: {},
          skill_score: 500, full_stand_level: 1, skill_unlock: 0,
          unlock_item: [200000003, 100],
          cost: [[200000003, 100]], up_cost: [[200000002, 5000]],
          res_id: "12010205", icon: "12010205"
        };
        var fUpMap = {};
        for(var fst = 1; fst <= 5; fst++){
          fUpMap[String(12010200 + fst)] = {
            id: 12010200 + fst, same_id: 12010200, name: "朱雀霓裳", star: fst, quality: 5,
            attribute: {"1001": 1000 + fst * 500, "1002": 100 + fst * 50}, attribute_occupation: {},
            skill_score: 500 + fst * 100, full_stand_level: 1, skill_unlock: 0,
            unlock_item: [200000003, 100],
            rising_star: [[200000002, 5000]],
            cost: [[200000003, 100]], up_cost: [[200000002, 5000]],
            res_id: "12010205", icon: "12010205"
          };
        }
        Config.addConfig("FashionConfig", {
          fashion_up: fUpMap,
          fashion_config: {"12010200": fBase},
          config: {score_modulus: {"1001": 1, "1002": 10, "1003": 10, "1004": 20}}
        });
      }
      if(!map.treasureBookConfig){
        var _tbBooks = {
          "1": {id: 1, name: "太古洪荒经", quality: 5, prop_id: 201000004, show: 0, attribute_1: {"1001": 4000, "1002": 400}, attribute_2: {"1003": 200}, attribute_3: {"1001": 2000, "1002": 200}, attribute_4: {"1004": 20}},
          "2": {id: 2, name: "九天玄女经", quality: 5, prop_id: 201000004, show: 0, attribute_1: {"1001": 3800, "1002": 380}, attribute_2: {"1003": 190}, attribute_3: {"1001": 1800, "1002": 180}, attribute_4: {"1004": 18}},
          "3": {id: 3, name: "昆仑太虚经", quality: 4, prop_id: 201000004, show: 0, attribute_1: {"1001": 2800, "1002": 280}, attribute_2: {"1003": 150}, attribute_3: {"1001": 1400, "1002": 140}, attribute_4: {"1004": 15}},
          "4": {id: 4, name: "四海龙渊经", quality: 4, prop_id: 201000004, show: 0, attribute_1: {"1001": 2600, "1002": 260}, attribute_2: {"1003": 140}, attribute_3: {"1001": 1200, "1002": 120}, attribute_4: {"1004": 12}},
          "5": {id: 5, name: "八荒伏魔经", quality: 3, prop_id: 201000004, show: 0, attribute_1: {"1001": 1800, "1002": 180}, attribute_2: {"1003": 100}, attribute_3: {"1001": 900, "1002": 90}, attribute_4: {"1004": 10}},
          "6": {id: 6, name: "混沌道源经", quality: 3, prop_id: 201000004, show: 0, attribute_1: {"1001": 1600, "1002": 160}, attribute_2: {"1003": 90}, attribute_3: {"1001": 800, "1002": 80}, attribute_4: {"1004": 8}}
        };
        var _tbStar = {};
        for(var _tbs = 0; _tbs <= 10; _tbs++){
          _tbStar[String(_tbs)] = {star_cost: 5 + _tbs * 5, star_coef_1: 1 + _tbs * 0.25, star_coef_2: 1 + _tbs * 0.25, star_coef_3: 1 + _tbs * 0.2, star_coef_4: 1 + _tbs * 0.15};
        }
        var _tbUp = {};
        for(var _tbl = 1; _tbl <= 200; _tbl++){
          _tbUp[String(_tbl)] = {upgrade_cost: [[200000002, 1000 * _tbl]], upgrade_coef_1: {"1001": _tbl * 0.05, "1002": _tbl * 0.05}, upgrade_coef_2: {"1003": _tbl * 0.05}, upgrade_coef_3: {"1001": _tbl * 0.04, "1002": _tbl * 0.04}, upgrade_coef_4: {"1004": _tbl * 0.03}};
        }
        Config.addConfig("treasureBookConfig", {
          config: {unlock_cost: {"3": 10, "4": 20, "5": 30}, decompose: {}, equip_limit: {"1": 1, "2": 1}},
          book: _tbBooks, star: _tbStar, upgrade: _tbUp, fetter: {}, fetter_att: {}
        });
      }else{
        if(!map.treasureBookConfig.fetter_att) map.treasureBookConfig.fetter_att = {};
        if(!map.treasureBookConfig.config) map.treasureBookConfig.config = {unlock_cost: {"3": 10, "4": 20, "5": 30}, decompose: {}};
        if(!map.treasureBookConfig.config.equip_limit) map.treasureBookConfig.config.equip_limit = {"1": 1, "2": 1};
      }
      if(!map.SgPartnerConfig) Config.addConfig("SgPartnerConfig", {config: {awaken_main: [99, 99], sp_awaken_main: [99, 99], awaken_replace: []}, awaken: {}, sp_awaken: {}});
      if(!map.partnerCurrencyConfig){
        Config.addConfig("partnerCurrencyConfig", {
          weapon_upgrade_cost: {},
          conversion_special: null,
          heavenly_icon: {star: 5, camp: 5},
          partner_star_up: {open_lv: [5, 16], camp_limit: [], player_lv_limit: 1}
        });
      }else{
        if(!map.partnerCurrencyConfig.heavenly_icon){
          map.partnerCurrencyConfig.heavenly_icon = {star: 5, camp: 5};
        }else if(!map.partnerCurrencyConfig.heavenly_icon.star){
          map.partnerCurrencyConfig.heavenly_icon.star = 5;
        }
        if(!map.partnerCurrencyConfig.partner_star_up){
          map.partnerCurrencyConfig.partner_star_up = {open_lv: [5, 16], camp_limit: [], player_lv_limit: 1};
        }
      }
      if(map.carCurrencyConfig){
        if(!map.carCurrencyConfig.skill_type_name) map.carCurrencyConfig.skill_type_name = {"1": "攻击", "2": "防御", "3": "辅助"};
        if(!map.carCurrencyConfig.skill_type) map.carCurrencyConfig.skill_type = {"1": [], "2": [], "3": []};
        if(map.carCurrencyConfig.zb_break_num === undefined) map.carCurrencyConfig.zb_break_num = 15;
        if(Array.isArray(map.carCurrencyConfig.skill_list) || !map.carCurrencyConfig.skill_list || !map.carCurrencyConfig.skill_list["1"]){
          var rawCarSk = Array.isArray(map.carCurrencyConfig.skill_list) ? map.carCurrencyConfig.skill_list : [];
          var tierCarSk = {
            "1": (rawCarSk[0] && rawCarSk[0].length) ? rawCarSk[0] : [301900101, 301900102, 301900103],
            "2": (rawCarSk[1] && rawCarSk[1].length) ? rawCarSk[1] : [301900201, 301900202, 301900203],
            "3": (rawCarSk[2] && rawCarSk[2].length) ? rawCarSk[2] : [301900301, 301900302, 301900303]
          };
          tierCarSk["4"] = (rawCarSk[3] && rawCarSk[3].length) ? rawCarSk[3] : tierCarSk["3"].slice(0, 6);
          var carSkillMap = {};
          for(var cdlv = 0; cdlv <= 200; cdlv++){
            carSkillMap[String(cdlv)] = tierCarSk;
          }
          map.carCurrencyConfig.skill_list = carSkillMap;
        }
      }
      if(map.propConfig){
        for(var pk in map.propConfig){
          var pr = map.propConfig[pk];
          if(!pr || typeof pr !== 'object') continue;
          if(pr.props_type === undefined || pr.props_type === null){
            if(pr.type === 2 || [3, 4, 11, 12, 13].indexOf(pr.use_type) !== -1 || String(pk).indexOf("202") === 0){
              pr.props_type = 1;
            }else{
              pr.props_type = 2;
            }
          }
        }
      }
      if(!map.guardBeastBasicsConfig || !map.guardBeastBasicsConfig.formula_tag || !map.guardBeastBasicsConfig.blood_grid){
        Config.addConfig("guardBeastBasicsConfig", {
          dlc_open: 9999,
          dec_1: "选择5枚同品质血脉晶石进行熔合，有机会获得更高品质晶石",
          dec_7: "选择1枚血脉晶石进行重塑，重置其随机属性与技能",
          blood_grid: {
            "1": {lock: [0, 1, 2, 3]},
            "2": {lock: [0, 1, 2, 3]},
            "3": {lock: [0, 1, 2, 3]},
            "4": {lock: [0, 1, 2, 3]},
            "5": {lock: [0, 1, 2, 3, 4]},
            "6": {lock: [0, 1, 2, 3, 4]}
          },
          formula_tag: {
            "0": {
              name: "熔合",
              quality: {
                "0": {text: "全部", quality: [1, 2, 3, 4, 5, 6]},
                "1": {text: "紫色", quality: [3]},
                "2": {text: "橙色", quality: [4]},
                "3": {text: "红色", quality: [5, 6]}
              }
            },
            "1": {
              name: "重塑",
              quality: {
                "0": {text: "全部", quality: [1, 2, 3, 4, 5, 6]},
                "1": {text: "橙色", quality: [4]},
                "2": {text: "红色", quality: [5, 6]}
              }
            }
          }
        });
      }
      if(map.systemopenConfig){
        if(!map.systemopenConfig["HOLYBEAST_MAIN_WINDOW"]){
          map.systemopenConfig["HOLYBEAST_MAIN_WINDOW"] = {open_lv: 1, open_dlc: 0};
        }else{
          map.systemopenConfig["HOLYBEAST_MAIN_WINDOW"].open_lv = 1;
          map.systemopenConfig["HOLYBEAST_MAIN_WINDOW"].open_dlc = 0;
        }
        map.systemopenConfig["ASSISTANTS_WINDOW"] = {open_lv: 1, open_dlc: 0};
        ["FAMILY_XIANMAI_MAIN_WINDOW", "KF3V3_WINDOW", "CHAMPION_WINDOW", "NEW_WORLDSPORTS_WINDOW"].forEach(function(sk){
          if(!map.systemopenConfig[sk]) map.systemopenConfig[sk] = {open_lv: 1, open_dlc: 0};
        });
        if(!map.systemopenConfig["SHENQI_MAIN_WINDOW"]){
          map.systemopenConfig["SHENQI_MAIN_WINDOW"] = {open_lv: 1, open_dlc: 0};
        }
        if(!map.systemopenConfig["SHENQI_WINDOW"]){
          map.systemopenConfig["SHENQI_WINDOW"] = {open_lv: 1, open_dlc: 0};
        }
        if(!map.systemopenConfig["COUPLE_MAIN_WINDOW"]){
          map.systemopenConfig["COUPLE_MAIN_WINDOW"] = {open_lv: 1, open_dlc: 0};
        }
        if(!map.systemopenConfig["SHEN_MO_DAO_WINDOW"]){
          map.systemopenConfig["SHEN_MO_DAO_WINDOW"] = {open_lv: 1, open_dlc: 0};
        }
        if(!map.systemopenConfig["ZHUJUE_MAIN_WINDOW"]){
          map.systemopenConfig["ZHUJUE_MAIN_WINDOW"] = {open_lv: 1, open_dlc: 0};
        }
      }
      if(window.Config && typeof Config.getArtifactGiftConfig === "function" && !Config.__artGiftPatched){
        Config.__artGiftPatched = true;
        var _origGetArtGift = Config.getArtifactGiftConfig.bind(Config);
        Config.getArtifactGiftConfig = function(id){
          var res = _origGetArtGift(id);
          return res || { id: id, times: 0, expend: [], level_limit: 0, dec: "", talent_type: 0, attr: {} };
        };
        if(!map.systemopenConfig["NEW_WORLDSPORTS_WINDOW"]){
          map.systemopenConfig["NEW_WORLDSPORTS_WINDOW"] = {open_lv: 60, open_dlc: 0, tips: "60级开启", dec: ""};
        }
        if(!map.systemopenConfig["FAMILY_XIANMAI_MAIN_WINDOW"]){
          map.systemopenConfig["FAMILY_XIANMAI_MAIN_WINDOW"] = {open_lv: 60, open_dlc: 0, tips: "60级开启", dec: ""};
        }
        ["CAMP_STORY_WINDOW", "WJJD_MAIN_WINDOW", "WJJD_FIGHT_WINDOW", "GREEK_MAIN_WINDOW", "GREEK_BOOK_WINDOW", "GREEK_EQUIP_WINDOW", "GREEK_PVP_WINDOW", "MOTORCADE_MAIN_WINDOW", "SHANHAIBAOKU_WINDOW", "SHANHAICHUZHAN_WINDOW", "XLIANCAM_WINDOW", "XLIANCAMTOU_WINDOW", "FORMATION_MAIN_WINDOW", "FORMATION_WINDOW", "NATAL_LINK_WINDOW", "JINGWUDUANGUAN_WINDOW", "BOSS_ATTACK_WINDOW", "TEAM_FUBEN_WINDOW", "JINJI_DAOGUAN_WINDOW", "BLACK_HAND_WINDOW", "KUAFU_WINDOW", "KF3V3_WINDOW", "KF3V3_TEAM_WINDOW", "KF3V3_DOPLAYERS_WINDOW", "KF3V3_TEAMJUST_WINDOW", "LADDER_RECE_WINDOW", "CHAMPION_WINDOW", "CHAMPION_MAIN_WINDOW", "TAICHU_MAIN_WINDOW", "ALTAR_CHANGE_WINDOW", "ARMY_GUARD_WINDOW", "COUPLE_MAIN_WINDOW", "COUPLE_WINDOW", "XIANLV_GALLERY_WINDOW", "FAMILY_XIANMAI_MAIN_WINDOW", "NEW_WORLDSPORTS_WINDOW", "WORLDSPORTS_WINDOW", "FEISHENGENTRANCE_WINDOW", "FEISHENG_SHOP_WINDOW", "SHEN_BING_WINDOW", "SHEN_BING_TUJIAN_WINDOW", "FATALITY_WINDOW", "BULLRING_WINDOW", "SHANHAI_WINDOW", "WORLDMAP_WINDOW", "SHEN_MO_DAO_WINDOW", "JIDAO_WINDOW", "JIDAO_WINDOW#1", "JIDAO_MATCH_WINDOW", "JIDAO_GUESS_WINDOW", "JIDAO_ORDER_WINDOW", "JIDAO_LEGEND_WINDOW", "JIDAO_RECORD_WINDOW", "JIDAO_VIDEO_WINDOW", "HOLYBEAST_MAIN_WINDOW", "HOLYBEAST_WINDOW", "BUY_VIP_WINDOW", "BUY_VIP_WINDOW#0#1", "BUY_VIP_WINDOW#0#2", "BUY_VIP_WINDOW#0#3", "BUY_VIP_WINDOW#0#4", "BUY_VIP_WINDOW#1", "BUY_VIP_WINDOW#1#0", "BUY_VIP_WINDOW#2", "DAILY_RECHARGE_WINDOW", "SUPER_RECHARGE_WINDOW", "FAMILY_LALISAI_WINDOW", "TREASURE_WINDOW", "TREASURES_WINDOW", "TREASURES_WINDOW#treasure", "TREASURES_WINDOW#exotic", "TREASURES_WINDOW#gem", "TREASURES_SPLIT_WINDOW", "PARTNER_INFO_PAGE#3", "PARTNER_INFO_PAGE#5", "PARTNER_TALENT_BRANCH_WINDOW", "PARTNER_TALENT_SKILL_WINDOW"].forEach(function(wk){
          if(map.systemopenConfig[wk]){
            map.systemopenConfig[wk].open_lv = 1;
            if(map.systemopenConfig[wk].open_day) map.systemopenConfig[wk].open_day = 1;
            if(map.systemopenConfig[wk].main_day) map.systemopenConfig[wk].main_day = 1;
            if(map.systemopenConfig[wk].open_dlc) map.systemopenConfig[wk].open_dlc = 0;
            if(!map.systemopenConfig[wk].tips) map.systemopenConfig[wk].tips = "暂未开启";
          }else{
            map.systemopenConfig[wk] = {open_lv: 1, open_dlc: 0, tips: "暂未开启"};
          }
        });
        Object.keys(map.systemopenConfig).forEach(function(sok){
          var sor = map.systemopenConfig[sok];
          if(sor && typeof sor === "object" && !sor.tips){
            sor.tips = "暂未开启";
          }
        });
      }
      if(window.Config && typeof Config.getSystemopenConfigByKey === "function" && !Config.__sysOpenGuard){
        Config.__sysOpenGuard = true;
        var _origGetSysOpen = Config.getSystemopenConfigByKey.bind(Config);
        Config.getSystemopenConfigByKey = function(k){
          var res = _origGetSysOpen(k);
          return res || {open_lv: 1, open_dlc: 0, tips: "暂未开启"};
        };
      }
      if(window.ShanHaiProxy && ShanHaiProxy.prototype && typeof ShanHaiProxy.prototype.onResShanHaiIntro === "function" && !ShanHaiProxy.prototype.__shIntroSync){
        ShanHaiProxy.prototype.__shIntroSync = true;
        var _origShIntro = ShanHaiProxy.prototype.onResShanHaiIntro;
        ShanHaiProxy.prototype.onResShanHaiIntro = function(t){
          try {
            if(t && t.info && window.GameCache && GameCache.ShanhaiCache){
              var segs = String(t.info).split("_");
              var parts = (segs[2] || "").split("#");
              var dur = Number(parts[3]);
              if(isFinite(dur) && dur > 0) GameCache.ShanhaiCache.shanhaiIntro = dur;
            }
          } catch(_e) {}
          return _origShIntro.call(this, t);
        };
      }
      if(window.ActivityProxy && ActivityProxy.prototype && typeof ActivityProxy.prototype.onResFszcAnnounce === "function" && !ActivityProxy.prototype.__fsAnnounceSync){
        ActivityProxy.prototype.__fsAnnounceSync = true;
        var _origFsAnn = ActivityProxy.prototype.onResFszcAnnounce;
        ActivityProxy.prototype.onResFszcAnnounce = function(t){
          try {
            if(t && t.infos && window.GameCache && GameCache.ShanhaiCache){
              var segs = String(t.infos).split("_");
              var parts = (segs[2] || "").split("#");
              var dur = Number(parts[3]);
              if(isFinite(dur) && dur > 0 && typeof GameCache.ShanhaiCache.setFSDurTime === "function") {
                GameCache.ShanhaiCache.setFSDurTime(dur);
              }
            }
          } catch(_e) {}
          return _origFsAnn.call(this, t);
        };
      }
      if(window.ShanHaiView && ShanHaiView.prototype && !ShanHaiView.prototype.__buildCfgGuard){
        ShanHaiView.prototype.__buildCfgGuard = true;
        ["onResBaseInfo", "onResAction"].forEach(function(fn){
          if(typeof ShanHaiView.prototype[fn] === "function"){
            var _origShFn = ShanHaiView.prototype[fn];
            ShanHaiView.prototype[fn] = function(){
              if(!this.buildConfig && window.Config && Config.getShanHaiBuildConfig){
                this.buildConfig = Config.getShanHaiBuildConfig();
              }
              return _origShFn.apply(this, arguments);
            };
          }
        });
      }
      if(!map.errorConfig) Config.addConfig("errorConfig", {});
      var _extraErrors = {
        "319018": "山海大世界暂未开启",
        "100404": "心愿技能列表为空",
        "100016": "暂未满足开启条件",
        "100017": "当前不可操作",
        "100020": "参数异常",
        "100023": "道具不足",
        "100026": "次数已用尽",
        "100031": "未达成条件",
        "100032": "状态异常",
        "100425": "异兽状态不可用",
        "100448": "已达上限",
        "100530": "未满足挑战条件",
        "100531": "挑战次数不足",
        "100704": "合成材料不足",
        "100814": "当前不可领取",
        "101330": "宗族条件不足",
        "101505": "无法操作该目标",
        "101513": "已达到最大数量",
        "102707": "当前不可挑战",
        "103110": "冷却中，请稍后再试",
        "103111": "当前阶段不可操作",
        "160055": "星魂未解锁",
        "160056": "星魂槽位不足",
        "160061": "星魂材料不足",
        "200201": "活动尚未开启",
        "203016": "当前不可进入",
        "203020": "次数不足",
        "203022": "暂未开启",
        "204002": "未满足条件",
        "204003": "资源不足",
        "204004": "操作失败",
        "204005": "请先完成前置挑战",
        "204006": "已达今日上限",
        "204007": "未找到目标数据",
        "251903": "活动已结束",
        "30013": "操作频繁",
        "30015": "当前不可使用",
        "30016": "数量不足",
        "312016": "暂不可操作",
        "409850102": "当前活动未开启",
        "801480601": "暂未开启",
        "801480602": "条件未达成",
        "825002": "暂不可领取",
        "825003": "挑战尚未完成"
      };
      Object.keys(_extraErrors).forEach(function(ek){
        if(!map.errorConfig[ek]) map.errorConfig[ek] = _extraErrors[ek];
      });
      if(!map.shopConfig){
        Config.addConfig("shopConfig", {});
      }
      if(!map.shopConfig["1010014"]){
        map.shopConfig["1010014"] = {
          shop_id: 1010, vip_limit: 0, overbalance: 0, show: 101,
          number: 1, limit_type: 0, label_big: 1, item: 203000002,
          cost: [200000003, 220], limit: 0
        };
      }
      if(!map.shopConfig["9006001"]){
        map.shopConfig["9006001"] = {id: 9006001, shop_id: 9006, vip_limit: 0, overbalance: 0, show: 1, order: 1, number: 10, limit_type: 1, label_big: 1, item: 201000002, cost: [200000003, 100], limit: 2};
        map.shopConfig["9006002"] = {id: 9006002, shop_id: 9006, vip_limit: 0, overbalance: 0, show: 2, order: 2, number: 5, limit_type: 1, label_big: 1, item: 205000300, cost: [200000003, 200], limit: 3};
        map.shopConfig["9006003"] = {id: 9006003, shop_id: 9006, vip_limit: 0, overbalance: 0, show: 3, order: 3, number: 1, limit_type: 1, label_big: 1, item: 203000002, cost: [200000003, 300], limit: 1};
      }
      if(!map.shopConfig["8002001"]){
        map.shopConfig["8002001"] = {id: 8002001, shop_id: 8002, vip_limit: 0, overbalance: 0, show: 1, order: 1, number: 10, limit_type: 1, label_big: 13, item: 201000002, cost: [200000003, 100], limit: 2};
        map.shopConfig["8002002"] = {id: 8002002, shop_id: 8002, vip_limit: 0, overbalance: 0, show: 2, order: 2, number: 5, limit_type: 1, label_big: 13, item: 205000300, cost: [200000003, 200], limit: 3};
        map.shopConfig["8002003"] = {id: 8002003, shop_id: 8002, vip_limit: 0, overbalance: 0, show: 3, order: 3, number: 1, limit_type: 1, label_big: 13, item: 203000002, cost: [200000003, 300], limit: 1};
      }
      if(!map.guardBeastLevelConfig || !map.guardBeastLevelConfig["0"]){
        var gbLv = {};
        for(var gbi=0; gbi<=20; gbi++){
          gbLv[String(gbi)] = {id: gbi, level: gbi, coef: gbi * 0.1, extra_att: {}, expend: [[200000002, (gbi + 1) * 1000]], attribute: {"1001": gbi * 500, "1002": gbi * 50}};
        }
        Config.addConfig("guardBeastLevelConfig", gbLv);
      }
      if(!map.guardBeastStarConfig || !map.guardBeastStarConfig["1"] || !map.guardBeastStarConfig["100101"] || !map.guardBeastStarConfig["10010100"]){
        var gbBaseAtt = {"0": {"1001": 1000, "1002": 100}, "1": {"1001": 1200, "1002": 120}, "2": {"1001": 1400, "1002": 140}};
        Config.addConfig("guardBeastStarConfig", {
          "1": {
            id: 1, same_id: 1, public_id: 100, show: 0,
            star: 1, star_level: 1, quality: 5, camp: 1, sort: 1,
            name: "青龙圣兽", card: "12010205", action: "12010205", bust: "12010205", bust_effect: [],
            principal_skill: 300101411, help_skill: 300101411, skill: [300101411], skill_show: [300101411],
            rising_star: [200000002, 1000], steps_num: 10, item: 200000002, next_id: 0,
            partner_id1: 0, partner_id2: 0, effect_id: 0,
            unlock_cost: [[200000002, 1000]], expend: [[200000002, 1000]],
            base_att: gbBaseAtt, attribute: {"1001": 1000, "1002": 100}
          },
          "100101": {
            id: 100101, same_id: 100101, public_id: 100101, show: 1,
            star: 1, star_level: 1, quality: 5, camp: 1, sort: 1,
            name: "青龙圣兽", card: "12010205", action: "12010205", bust: "12010205", bust_effect: [],
            principal_skill: 300101411, help_skill: 300101411, skill: [300101411], skill_show: [300101411],
            rising_star: [200000002, 1000], steps_num: 10, item: 200000002, next_id: 0,
            partner_id1: 0, partner_id2: 0, effect_id: 0,
            unlock_cost: [[200000002, 1000]], expend: [[200000002, 1000]],
            base_att: gbBaseAtt, attribute: {"1001": 1000, "1002": 100}
          },
          "10010100": {
            id: 10010100, same_id: 100101, public_id: 10010100, show: 0,
            star: 1, star_level: 1, quality: 5, camp: 1, sort: 1,
            name: "青龙圣兽", card: "12010205", action: "12010205", bust: "12010205", bust_effect: [],
            principal_skill: 300101411, help_skill: 300101411, skill: [300101411], skill_show: [300101411],
            rising_star: [200000002, 1000], steps_num: 10, item: 200000002, next_id: 0,
            partner_id1: 0, partner_id2: 0, effect_id: 0,
            unlock_cost: [[200000002, 1000]], expend: [[200000002, 1000]],
            base_att: gbBaseAtt, attribute: {"1001": 1000, "1002": 100}
          }
        });
      }
      if(!map.coupleSkinConfig || !map.coupleSkinConfig["1"]){
        Config.addConfig("coupleSkinConfig", {
          "1": {id: 1, skin_id: 1, same_id: 1, quality: 5, star: 1, name: "青丘霓裳", resource: "12010205", action: "12010205", attribute: {"1001": 500, "1002": 50}}
        });
      }
      if(!map.fateTransformConfig) Config.addConfig("fateTransformConfig", {});
      var defaultIllustrated = {
        "1": {id: 1, title: "tujian_yishou", name: "异兽图鉴", desc: "山海洪荒百兽全览", jump: "", module_name: "LEADER_WINDOW.tujian_1", red_dot: 0},
        "2": {id: 2, title: "tujian_skin", name: "皮肤图鉴", desc: "异兽华裳与绝版皮肤", jump: "SKIN_LEADER_WINDOW#1", module_name: "LEADER_WINDOW.tujian_2", red_dot: 0}
      };
      var heroImageDef = {
        "1000": {id: 1000, name_1: "默认道君", name_2: "默认仙子", model_1: "zj_figure_1", model_2: "zj_figure_2", picture_1: "zj_figure_1", picture_2: "zj_figure_2", card_1: "zj_figure_1", card_2: "zj_figure_2"},
        "100100": {id: 100100, name_1: "山海道君", name_2: "山海仙子", model_1: "zj_figure_1", model_2: "zj_figure_2", picture_1: "zj_figure_1", picture_2: "zj_figure_2", card_1: "zj_figure_1", card_2: "zj_figure_2"}
      };
      var heroShow1Def = {
        "100101": {id: 100101, same_id: 100100, star: 1, quality: 5, base_attr: {"1001": 1000, "1002": 100}, passive_skill_c: [], next_id: 0, rising_star: [[200000002, 1000]], unloc_cost: [[200000002, 1000]], fetters: []}
      };
      var heroBaseDef = {};
      for(var hlv = 1; hlv <= 500; hlv++){
        heroBaseDef[String(hlv)] = {id: hlv, level: hlv, attribute: {"1001": hlv * 500, "1002": hlv * 50, "1003": hlv * 30, "1004": hlv * 5}};
      }
      var heroDragonDef = {};
      for(var hdl = 1; hdl <= 200; hdl++){
        heroDragonDef[String(hdl)] = {id: hdl, level: hdl, exp: hdl * 100, attribute: {"1001": hdl * 200, "1002": hdl * 20}};
      }
      if(!map.HeroConfig){
        Config.addConfig("HeroConfig", {config: {initial: 1000, dragon_item: [200000002, 1], open_entrance: [1, 1], guide: 0, sp_picture: ["common_bg1", "common_bg1", "common_bg1"]}, sp_entrance: {}, dragon: heroDragonDef, base: heroBaseDef, show: {"1": heroShow1Def, "2": {}, "3": {}}, image: heroImageDef, illustrated: defaultIllustrated});
      }else{
        map.HeroConfig.config = map.HeroConfig.config || {initial: 1000, dragon_item: [200000002, 1]};
        if(!map.HeroConfig.config.initial) map.HeroConfig.config.initial = 1000;
        if(!map.HeroConfig.config.dragon_item) map.HeroConfig.config.dragon_item = [200000002, 1];
        if(!map.HeroConfig.config.open_entrance) map.HeroConfig.config.open_entrance = [1, 1];
        if(map.HeroConfig.config.guide === undefined) map.HeroConfig.config.guide = 0;
        if(!map.HeroConfig.config.sp_picture) map.HeroConfig.config.sp_picture = ["common_bg1", "common_bg1", "common_bg1"];
        if(!map.HeroConfig.sp_entrance) map.HeroConfig.sp_entrance = {};
        if(!map.HeroConfig.dragon || !map.HeroConfig.dragon["1"]) map.HeroConfig.dragon = heroDragonDef;
        if(!map.HeroConfig.base || !map.HeroConfig.base["1"]) map.HeroConfig.base = heroBaseDef;
        map.HeroConfig.show = map.HeroConfig.show || {"1": heroShow1Def, "2": {}, "3": {}};
        ["1", "2", "3"].forEach(function(hk){ if(!map.HeroConfig.show[hk]) map.HeroConfig.show[hk] = {}; });
        if(!Object.keys(map.HeroConfig.show["1"]).length) map.HeroConfig.show["1"]["100101"] = heroShow1Def["100101"];
        map.HeroConfig.image = map.HeroConfig.image || {};
        if(!map.HeroConfig.image[String(map.HeroConfig.config.initial)]){
          map.HeroConfig.image[String(map.HeroConfig.config.initial)] = heroImageDef["1000"];
        }
        if(!map.HeroConfig.image["100100"] && map.HeroConfig.show["1"]["100101"]){
          map.HeroConfig.image["100100"] = heroImageDef["100100"];
        }
        if(!map.HeroConfig.illustrated || !Object.keys(map.HeroConfig.illustrated).length){
          map.HeroConfig.illustrated = defaultIllustrated;
        }
      }
      if(!map.partnerSkinUpConfig && map.partnerSkinConfig){
        var partnerPrefixMap = {};
        if(map.partnerConfig){
          for(var pk in map.partnerConfig){
            var pRow = map.partnerConfig[pk];
            if(!pRow || !pRow.name || pRow.name === "暂无") continue;
            var pNum = Number(pk);
            if(pNum >= 12000000){
              var pBase = String(Math.floor(pNum / 100));
              if(!partnerPrefixMap[pBase] || (pNum % 100) === 5){
                partnerPrefixMap[pBase] = pRow;
              }
            }
          }
        }
        var skinUpObj = {};
        for(var skId in map.partnerSkinConfig){
          var sr = map.partnerSkinConfig[skId];
          if(!sr || !sr.res_id) continue;
          var nId = Number(skId);
          var resKey = String(sr.res_id);
          var pr = map.partnerConfig ? map.partnerConfig[resKey] : null;
          if(!pr && map.partnerConfig && sr.res_id >= 12000000){
            var pfxKey = String(Math.floor(Number(sr.res_id) / 100));
            var star5Key = pfxKey + "05";
            pr = map.partnerConfig[star5Key] || partnerPrefixMap[pfxKey] || null;
          }
          var rawName = (sr.name && sr.name !== "暂无") ? sr.name : "";
          var displayName = rawName || ((pr && pr.name) ? (pr.name + "·" + (sr.skin_dec || "星级形态")) : ("秘境异兽·" + (sr.skin_dec || "星级形态")));
          var rawQual = Number(sr.unlock_quality || (pr && pr.quality) || 5);
          if(isNaN(rawQual) || rawQual < 3) rawQual = 3;
          if(rawQual > 7) rawQual = 7;
          var unlockDec = sr.unlock_dec || "默认解锁";
          if(unlockDec.indexOf("暂无") === 0){
            unlockDec = ((pr && pr.name) ? pr.name : "异兽") + unlockDec.slice(2);
          }
          skinUpObj[skId] = {
            id: nId,
            skin_id: nId,
            show: (!rawName && !pr) ? 1 : 0,
            if_fly: 0,
            camp: (pr && pr.camp) ? pr.camp : 1,
            star: sr.unlock_quality || 5,
            icon: resKey || String(skId),
            name: displayName,
            res_id: sr.res_id,
            partner_id: sr.res_id,
            quality: rawQual,
            unlock_dec: unlockDec
          };
        }
        Config.addConfig("partnerSkinUpConfig", skinUpObj);
      }
      if(map.partnerConfig && map.partnerSkinConfig){
        var skinByPrefix = {};
        for(var skKey in map.partnerSkinConfig){
          var skRow = map.partnerSkinConfig[skKey];
          if(!skRow || typeof skRow !== 'object') continue;
          var skNum = Number(skKey);
          if(!skRow.skin_id) skRow.skin_id = skNum || skRow.res_id || 0;
          if(!skRow.type) skRow.type = (skRow.skin_dec === "默认皮肤") ? 1 : 3;
          if(!skRow.same_id && skRow.res_id){
            skRow.same_id = Math.floor(Number(skRow.res_id) / 100) * 100;
          }
          if(skNum >= 1000000){
            var skPfx = String(Math.floor(skNum / 100));
            if(!skinByPrefix[skPfx]) skinByPrefix[skPfx] = [];
            skinByPrefix[skPfx].push(skNum);
          }
        }
        for(var spKey in skinByPrefix){
          skinByPrefix[spKey].sort(function(a, b){ return a - b; });
        }
        for(var pKey in map.partnerConfig){
          var pCfg = map.partnerConfig[pKey];
          if(!pCfg || typeof pCfg !== 'object') continue;
          if(!Array.isArray(pCfg.skin_aberrance) || !pCfg.skin_aberrance.length){
            var abList = [];
            var seenAb = {};
            var addAb = function(sid){
              var sn = Number(sid);
              if(sn > 0 && map.partnerSkinConfig[String(sn)] && !seenAb[sn]){
                seenAb[sn] = 1;
                abList.push(sn);
                var sObj = map.partnerSkinConfig[String(sn)];
                if((!sObj.name || sObj.name === "暂无") && pCfg.name && pCfg.name !== "暂无"){
                  sObj.name = pCfg.name + (sObj.skin_dec ? ("·" + sObj.skin_dec) : "");
                }
              }
            };
            if(Array.isArray(pCfg.skin_group)){
              for(var gi = 0; gi < pCfg.skin_group.length; gi++) addAb(pCfg.skin_group[gi]);
            }
            if(pCfg.skin_id){
              addAb(pCfg.skin_id);
              var basePfx = String(Math.floor(Number(pCfg.skin_id) / 100));
              var extras = skinByPrefix[basePfx] || [];
              for(var ei = 0; ei < extras.length; ei++) addAb(extras[ei]);
            }
            if(abList.length){
              pCfg.skin_aberrance = abList;
            }
          }
        }
      }
      if(map.systemopenConfig && map.systemopenConfig["LEADER_WINDOW#2"]){
        map.systemopenConfig["LEADER_WINDOW#2"].open_lv = 1;
      }
      if(map.partnerFetterConfig){
        for(var fk in map.partnerFetterConfig){
          var fRow = map.partnerFetterConfig[fk];
          if(!fRow || typeof fRow !== 'object') continue;
          var fkNum = Number(fk) || 10101;
          if(!fRow.show) fRow.show = 1;
          if(!fRow.serial_number) fRow.serial_number = Math.floor((fkNum % 100) / 10) + 1;
          if(!fRow.sort) fRow.sort = fRow.serial_number;
          if(!fRow.fetter_name) fRow.fetter_name = String(fRow.name || "异兽因缘").replace(/LV\\.\\d+$/i, "");
          if(!fRow.fetter_icon) fRow.fetter_icon = (fkNum % 10) || 1;
          if(!fRow.attribute_dec01) fRow.attribute_dec01 = fRow.attribute_dec || "";
          if(Array.isArray(fRow.fetter) && map.partnerConfig){
            fRow.fetter = fRow.fetter.filter(function(fcid){ return !!map.partnerConfig[String(fcid)]; });
          }
        }
      }
      if(!map.basicsTextConfig){
        Config.addConfig("basicsTextConfig", {ret_opentime: {ret_time: 0}, config: {uid_hide: [], Privacy_gcid: {}}});
      }else{
        if(!map.basicsTextConfig.ret_opentime) map.basicsTextConfig.ret_opentime = {ret_time: 0};
        if(!map.basicsTextConfig.config){
          map.basicsTextConfig.config = {uid_hide: [], Privacy_gcid: {}};
        }else{
          map.basicsTextConfig.config.uid_hide = map.basicsTextConfig.config.uid_hide || [];
          map.basicsTextConfig.config.Privacy_gcid = map.basicsTextConfig.config.Privacy_gcid || {};
        }
      }
      if(!map.redDotConfig){
        Config.addConfig("redDotConfig", {});
      }
      ["10010", "1001001", "100100102", "100100103", "1001002", "100100201", "100100202", "100100203", "100100204", "100100205", "100100206", "100100207", "100100208", "100100209", "1001004", "100100401", "100100402", "100100403", "100100404", "100100405", "100100406", "1001008", "100100801", "100100802", "10106", "101010112", "101010113", "101010114", "101010115", "10301", "20128", "1040202", "1040803", "1040805", "1040806", "104080601", "104080602", "104080603", "10410", "10412", "1050101", "1050102", "1050201", "1050601", "1050602", "105071", "105072", "1050704", "1050705", "1050706", "10508", "106010601", "106010801", "10609", "1060901", "1060902", "1060903", "1060904", "1005601", "1005602", "2001101", "2001103", "2001104", "990000101", "250306011", "250306012"].forEach(function(rdId){
        if(!map.redDotConfig[rdId]){
          map.redDotConfig[rdId] = {id: Number(rdId) || 0, lv: 1, module: "MAIN_PAGE", parent: 100, children: []};
        }else if((map.redDotConfig[rdId].lv || 0) > 60){
          map.redDotConfig[rdId].lv = 1;
        }
      });
      // R20A: Accurate parent-child red-dot tree for Rank(100540101->1005401->10054), FuYuan(100550104), ChatRedbag(980101->98010101), Farm(250305031..33), ShanHai(1001204/34)
      if(!map.redDotConfig["100540101"]){
        map.redDotConfig["100540101"] = {id: 100540101, lv: 10, module: "RANK_MAIN_WINDOW", son_node: 1, module_s: "RANK_MAIN_WINDOW", parent: 1005401, children: []};
      }
      if(map.redDotConfig["1005401"]){
        map.redDotConfig["1005401"].children = map.redDotConfig["1005401"].children || [];
        if(map.redDotConfig["1005401"].children.indexOf(100540101) === -1){
          map.redDotConfig["1005401"].children.push(100540101);
        }
      }
      if(!map.redDotConfig["100550104"]){
        map.redDotConfig["100550104"] = {id: 100550104, lv: 5, module: "CHENG_JIU_WINDOW", son_node: 1, module_s: "CHENG_JIU_WINDOW", parent: 1005501, children: []};
      }
      if(map.redDotConfig["1005501"]){
        map.redDotConfig["1005501"].children = map.redDotConfig["1005501"].children || [100550101, 100550102];
        if(map.redDotConfig["1005501"].children.indexOf(100550104) === -1){
          map.redDotConfig["1005501"].children.push(100550104);
        }
      }
      map.redDotConfig["980101"] = {id: 980101, lv: 1, module: "MAIN_PAGE", parent: 0, children: [98010101]};
      map.redDotConfig["98010101"] = {id: 98010101, lv: 1, module: "MAIN_PAGE", son_node: 1, parent: 980101, children: []};
      ["250305031", "250305032", "250305033"].forEach(function(rdId){
        if(!map.redDotConfig[rdId]){
          map.redDotConfig[rdId] = {id: Number(rdId), lv: 1, module: "FARM_MAIN_WINDOW", son_node: 1, parent: 0, children: []};
        }
      });
      if(!map.redDotConfig["1001204"]){
        map.redDotConfig["1001204"] = {id: 1001204, lv: 1, module: "SHANHAI_WINDOW", parent: 0, children: [10012041, 10012042, 10012043]};
      }
      ["10012041", "10012042", "10012043"].forEach(function(rdId){
        if(!map.redDotConfig[rdId]){
          map.redDotConfig[rdId] = {id: Number(rdId), lv: 1, module: "SHANHAI_WINDOW", son_node: 1, parent: 1001204, children: []};
        }
      });
      ["10012033", "10012034", "10012035", "100120311", "100120312"].forEach(function(rdId){
        if(!map.redDotConfig[rdId]){
          map.redDotConfig[rdId] = {id: Number(rdId), lv: 1, module: "SHANHAI_WINDOW", son_node: 1, parent: 0, children: []};
        }
      });
      if(window.RdManager && RdManager.prototype && RdManager.prototype.registerBtn && !RdManager.prototype.__redDotPatched){
        RdManager.prototype.__redDotPatched = true;
        var _origRdRegisterBtn = RdManager.prototype.registerBtn;
        RdManager.prototype.registerBtn = function(t, e){
          if(t && t != 104081011 && window.Config && Config.getRedDotConfigById && !Config.getRedDotConfigById(t)){
            Config.configMap.redDotConfig = Config.configMap.redDotConfig || {};
            Config.configMap.redDotConfig[t + ""] = {id: Number(t) || 0, lv: 1, module: "MAIN_PAGE", parent: 0, children: []};
          }
          return _origRdRegisterBtn.apply(this, arguments);
        };
      }
      if(!map.dropConfig){
        Config.addConfig("dropConfig", {});
      }
      if(!map.dropConfig["213006"]){
        map.dropConfig["213006"] = {id: 213006, drop_list: [201100001, 201200001, 201300004], drop_num: [2, 1, 5], drop_rate: [100, 100, 100]};
      }
      if(!map.dropConfig["213004"]){
        map.dropConfig["213004"] = {id: 213004, drop_list: [205011205, 205011105], drop_num: [1, 1], drop_rate: [100, 100]};
      }
      if(!map.dropConfig["212001"]){
        map.dropConfig["212001"] = {id: 212001, drop_list: [201300004], drop_num: [5], drop_rate: [100]};
      }
      if(!map.dropConfig["213001"]){
        map.dropConfig["213001"] = {id: 213001, drop_list: [200000002, 201100001], drop_num: [5000, 2], drop_rate: [100, 100]};
      }
      if(window.Config && Config.getDropConfig && !Config.__dropConfigPatched){
        Config.__dropConfigPatched = true;
        var _origGetDropConfig = Config.getDropConfig.bind(Config);
        Config.getDropConfig = function(did){
          var res = _origGetDropConfig(did);
          if(!res && did !== undefined && did !== null){
            Config.configMap.dropConfig = Config.configMap.dropConfig || {};
            var k = String(did);
            if(!Config.configMap.dropConfig[k]){
              Config.configMap.dropConfig[k] = {id: Number(did) || 0, drop_list: [200000002], drop_num: [1000], drop_rate: [100]};
            }
            return Config.configMap.dropConfig[k];
          }
          return res;
        };
      }
      if(window.GameUtils && GameUtils.getDlcConfigById && !GameUtils.__getDlcConfigByIdPatched){
        GameUtils.__getDlcConfigByIdPatched = true;
        var _origGetDlcCfg = GameUtils.getDlcConfigById.bind(GameUtils);
        GameUtils.getDlcConfigById = function(t, e, i, a){
          if(!t || typeof t !== "object"){
            return {str: void 0, cfg: []};
          }
          return _origGetDlcCfg(t, e, i, a);
        };
      }
      if(!map.talkframeConfig){
        var talkFrames = _buildRangeObj(60400001, 60400020, function(tfid){
          return {
            id: tfid,
            name: "山海气泡",
            res_id: String(tfid),
            dec: "系统赠送",
            day: 0,
            show_limit: 0,
            attribute: {"1001": 100}
          };
        });
        Config.addConfig("talkframeConfig", talkFrames);
      }
      if(map.currencyConfig && !map.currencyConfig.neglect_id){
        map.currencyConfig.neglect_id = {};
      }
      if(!map.ActivityserverConfig && typeof Config.addConfig === 'function'){
        Config.addConfig("ActivityserverConfig", {});
      }
      if(map.activityConfig){
        if(!map.activityConfig.xsup_class) map.activityConfig.xsup_class = {"-1": {}, "0": {}, "1": {}, "2": {}, "3": {}};
        if(!map.activityConfig.xmbk_limit) map.activityConfig.xmbk_limit = {client_identify: {}, initial_vip_limit: 0};
        ["3000101", "3000301", "3000302", "3000331", "3000332"].forEach(function(aid){
          var cfg = map.activityConfig[aid];
          if(cfg && !cfg.server_default) cfg.server_default = "label";
        });
        if(map.activityConfig["9000301"] && !map.activityConfig["9000301"].server_default){
          map.activityConfig["9000301"].server_default = "day";
        }
        if(!map.activityConfig["9000300"] && map.activityConfig["9000301"]){
          map.activityConfig["9000300"] = map.activityConfig["9000301"];
        }
        if(map.activityConfig["9000007"] && !map.activityConfig["9000007"].server_default){
          var c7 = map.activityConfig["9000007"];
          c7.server_default = "default_v";
          c7.default_v = {vip_buy: c7.vip_buy || 0, label: c7.label || {}};
        }
        if(map.activityConfig["9000201"] && !map.activityConfig["9000201"].display_days){
          map.activityConfig["9000201"].display_days = [[200000003, 680], [203000002, 5], [203000007, 1]];
        }
        if(!map.activityConfig["9000641"]){
          var fszlL1 = {};
          for(var fli=1; fli<=10; fli++){
            fszlL1[String(fli)] = {
              id: fli, level: fli, num: fli * 100, exp: fli * 100,
              award: [[200000002, fli * 5000]],
              high_award: [[200000003, fli * 50]],
              award_1: [[200000002, fli * 5000]],
              award_2: [[200000003, fli * 50]]
            };
          }
          map.activityConfig["9000641"] = {
            id: 9000641, name: "封神战令", picture: "act_3001301",
            recharge_id: 302, money_id: 302,
            buy: {eyes_award: [[200000003, 500], [200000002, 50000]]},
            eyes_award: [[200000003, 500], [200000002, 50000]],
            label_1: fszlL1,
            label_2: {
              "1": {
                "1": {
                  id: 1, name: "每日参战", dec: "每日参与封神战场1次",
                  num: 1, task_number: 1, exp: 100, jump: "FSZC_MAP_WINDOW",
                  award: [[200000002, 5000]]
                }
              }
            },
            label_3: {
              "1": {
                id: 1, name: "累计参战", dec: "累计参与封神战场3次",
                num: 3, task_number: 3, exp: 300, jump: "FSZC_MAP_WINDOW",
                award: [[200000003, 100]]
              }
            }
          };
        }
        ["9000651", "9000671"].forEach(function(shAid){
          if(!map.activityConfig[shAid]){
            var shL1 = {};
            for(var sli=1; sli<=10; sli++){
              shL1[String(sli)] = {
                id: sli, level: sli, num: sli * 100, exp: sli * 100,
                award: [[200000002, sli * 5000]],
                high: [[200000003, sli * 50], [200000002, sli * 10000]],
                "super": [[200000003, sli * 100], [200000002, sli * 20000]],
                high_award: [[200000003, sli * 50]],
                super_award: [[200000003, sli * 100]],
                award_1: [[200000002, sli * 5000]],
                award_2: [[200000003, sli * 50]],
                award_3: [[200000003, sli * 100]]
              };
            }
            var shJump = shAid === "9000671" ? "GREEK_MAIN_WINDOW" : "SHANHAI_WINDOW";
            map.activityConfig[shAid] = {
              id: Number(shAid), name: shAid === "9000671" ? "诸神战令" : "山海战令",
              picture: "act_3001301", recharge_id: 302, money_id: 302,
              eyes_award: [[200000003, 500], [200000002, 50000]],
              task_dec: "完成山海战令任务领取丰厚奖励",
              stage: {
                high: {
                  name: "进阶战令", name_worlds: "进阶战令", medal: "act_3001301",
                  recharge_id: 302, money_id: 302,
                  eyes_award: [[200000003, 500], [200000002, 50000]]
                },
                "super": {
                  name: "至尊战令", name_worlds: "至尊战令", medal: "act_3001301",
                  recharge_id: 303, money_id: 303,
                  eyes_award: [[200000003, 1280], [200000002, 100000]]
                }
              },
              label_1: shL1,
              label_2: {
                "1": {
                  id: 1, name: "每日探索", dec: "每日完成山海探索",
                  num: 1, task_number: 1, exp: 100, jump: shJump,
                  award: [[200000002, 5000]]
                }
              },
              label_3: {
                "1": {
                  id: 1, name: "累计积分", dec: "累计获得战令积分",
                  num: 3, task_number: 3, exp: 300, jump: shJump,
                  award: [[200000003, 100]]
                }
              }
            };
          }
        });
        if(!map.activityConfig["3300211"] || !map.activityConfig["3300211"].limit_feedback){
          map.activityConfig["3300211"] = {
            id: 3300211, name: "寻宝目标",
            target_img: "act_3001301", target_img2: "act_3001301", feedback_img: "act_3001301",
            limit_feedback: {name: "寻宝回馈", task_number: 10, up_limit: 5, award: [200000003, 100]},
            limit_target: {
              "1": {name: "寻宝达人I", task_number: 10, award: [[200000003, 200]]},
              "2": {name: "寻宝达人II", task_number: 30, award: [[200000003, 500]]}
            },
            award: [[200000003, 100]]
          };
        }
        Object.keys(map.activityConfig).forEach(function(aid){
          var cfg = map.activityConfig[aid];
          if(cfg && typeof cfg === "object" && !Array.isArray(cfg) && !cfg.server_default){
            if(cfg.default && typeof cfg.default === "object") cfg.server_default = "default";
            else if(cfg.label && typeof cfg.label === "object") cfg.server_default = "label";
          }
        });
      }
      var _makeStarMap = function(ids){
        var res = {};
        ids.forEach(function(baseId){
          for(var st=1; st<=5; st++){
            var sid = String(baseId) + (st < 10 ? "0" + st : String(st));
            res[sid] = {id: Number(sid), general_id: baseId, star: st, top_star: 5, attribute: {"1001": 500 * st, "1002": 50 * st}, attribute_star: {"1001": 500 * st, "1002": 50 * st}, expend: [[200000002, 10000 * st]], deplete_star: [[200000002, 10000 * st]]};
          }
        });
        return res;
      };
      var tsTit = _makeStarMap([60300001, 60300002, 60300003, 60300004, 60300005, 60300006, 60300007, 60300008, 60300009, 60300010, 60300101]);
      var tsMl = _makeStarMap([60500001, 60500002, 60500003, 60500004, 60500005, 60500006]);
      var tsHf = _makeStarMap([60100001, 60100002, 60100003, 60100004, 60100005, 60100006, 60100007, 60100008, 60100009, 60100010]);
      if(!map.TitleStarConfig){
        Config.addConfig("TitleStarConfig", {titlestar: tsTit, mainlookstar: tsMl, headframestar: tsHf});
      }else{
        if(!map.TitleStarConfig.titlestar || !Object.keys(map.TitleStarConfig.titlestar).length) map.TitleStarConfig.titlestar = tsTit;
        if(!map.TitleStarConfig.mainlookstar || !Object.keys(map.TitleStarConfig.mainlookstar).length) map.TitleStarConfig.mainlookstar = tsMl;
        if(!map.TitleStarConfig.headframestar || !Object.keys(map.TitleStarConfig.headframestar).length) map.TitleStarConfig.headframestar = tsHf;
      }
      if(!map.fishConfig || !map.fishConfig.fish || !map.fishConfig.fish["29400001"]){
        var defaultFishes = {
          "29400001": {id: 29400001, public_id: 29400001, name: "灵鲤", quality: 3, type: 1, icon: "200000001", resource: "cbx_01", perfect: 100, max_perfect: 200, price: [[200000002, 100]], attribute: {"1001": 500}, point: 100, limit: 0},
          "29400011": {id: 29400011, public_id: 29400011, name: "玄鲲", quality: 5, type: 2, icon: "200000002", resource: "cbx_01", perfect: 150, max_perfect: 300, price: [[200000002, 200]], attribute: {"1002": 120}, point: 200, limit: 0},
          "29400021": {id: 29400021, public_id: 29400021, name: "赤龙蛟", quality: 6, type: 3, icon: "200000003", resource: "cbx_01", perfect: 200, max_perfect: 400, price: [[200000002, 300]], attribute: {"1003": 90}, point: 300, limit: 0},
          "29400031": {id: 29400031, public_id: 29400031, name: "九霄灵鲲", quality: 6, type: 1, icon: "200000003", resource: "cbx_01", perfect: 250, max_perfect: 500, price: [[200000003, 50]], attribute: {"1001": 2000}, point: 500, limit: 1}
        };
        if(!map.fishConfig){
          Config.addConfig("fishConfig", {fish: defaultFishes});
        }else{
          map.fishConfig.fish = defaultFishes;
        }
      }
      if(!map.aquariumConfig || !map.aquariumConfig.normalconfig || !map.aquariumConfig.specialconfig || !map.aquariumConfig.specialconfig["1"]){
        var aqNorm = {};
        for(var aqlv = 1; aqlv <= 10; aqlv++){
          aqNorm[String(aqlv)] = {
            id: aqlv,
            name: aqlv + "级鱼馆",
            deposit: {"1": 5 + aqlv, "2": 5 + aqlv, "3": 5 + aqlv, "4": 5 + aqlv},
            cost: [[200000002, aqlv * 1000]],
            roleicon: "cbx_01",
            resource: "bahuangbg_a083a7f5",
            attribute: [[1001, aqlv * 500], [1002, aqlv * 50]]
          };
        }
        var aqObj = map.aquariumConfig || {};
        aqObj.normalconfig = aqNorm;
        aqObj.specialconfig = {
          "1": {
            id: 1,
            name: "珍稀鱼馆",
            num: 1,
            roleicon: "cbx_01",
            resource: "bahuangbg_a083a7f5",
            deposit: {"1": 5, "2": 5, "3": 5, "4": 5},
            cost: [[200000002, 1000]],
            attribute: [[1001, 500], [1002, 50]]
          }
        };
        for(var aqk in aqNorm){
          if(!aqObj[aqk]) aqObj[aqk] = aqNorm[aqk];
        }
        if(!map.aquariumConfig) Config.addConfig("aquariumConfig", aqObj);
      }
      var manorRetFinite = _buildRangeObj(1, 50, function(lv){
        return {exp: lv >= 50 ? 0 : lv * 100};
      });
      if(!map.ManorConfig){
        var manorStar = _buildRangeObj(0, 10, function(msi){
          var mVal = msi || 1;
          return {award: [[200000002, 1000 * mVal]], award_exp: 10 * mVal, time: 60, num: 1, mature: 200000002};
        });
        Config.addConfig("ManorConfig", {
          pet_list: [],
          pets: {},
          star: manorStar,
          petsup: {},
          "return": manorRetFinite,
          config: {team_unlock: {0: 0, 1: 0, 2: 0}, lattice: {"1": 1, "2": 1, "3": 1, "4": 1, "5": 2, "6": 3, "7": 4, "8": 5}, growth_progress: {}, stealing_num: 10, my_stealing_num: 10, exp_icon: 200000001},
          privilege: {"2": {effect: {time: 0.1, yield: 0.1}}}
        });
      }else{
        if(!Array.isArray(map.ManorConfig.pet_list)) map.ManorConfig.pet_list = [];
        map.ManorConfig.pets = map.ManorConfig.pets || {};
        if(!map.ManorConfig.star || !map.ManorConfig.star["0"]){
          map.ManorConfig.star = map.ManorConfig.star || {};
          for(var msi=0; msi<=10; msi++){
            if(!map.ManorConfig.star[String(msi)]){
              var mVal = msi || 1;
              map.ManorConfig.star[String(msi)] = {award: [[200000002, 1000 * mVal]], award_exp: 10 * mVal, time: 60, num: 1, mature: 200000002};
            }
          }
        }
        map.ManorConfig.petsup = map.ManorConfig.petsup || {};
        if(!map.ManorConfig["return"]){
          map.ManorConfig["return"] = manorRetFinite;
        }else{
          for(var mrl=1; mrl<=50; mrl++){
            if(!map.ManorConfig["return"][String(mrl)]){
              map.ManorConfig["return"][String(mrl)] = {exp: mrl >= 50 ? 0 : mrl * 100};
            }
          }
        }
        map.ManorConfig.config = map.ManorConfig.config || {team_unlock: {0: 0, 1: 0, 2: 0}, lattice: {}, growth_progress: {}, stealing_num: 10, my_stealing_num: 10, exp_icon: 200000001};
        if(!map.ManorConfig.config.team_unlock) map.ManorConfig.config.team_unlock = {0: 0, 1: 0, 2: 0};
        if(!map.ManorConfig.config.lattice || Object.keys(map.ManorConfig.config.lattice).length === 0){
          map.ManorConfig.config.lattice = {"1": 1, "2": 1, "3": 1, "4": 1, "5": 2, "6": 3, "7": 4, "8": 5};
        }
        map.ManorConfig.privilege = map.ManorConfig.privilege || {"2": {effect: {time: 0.1, yield: 0.1}}};
      }
      if(map.ManorConfig){
        if(!map.ManorConfig.config) map.ManorConfig.config = {};
        if(!map.ManorConfig.config.dec_rank){
          map.ManorConfig.config.dec_rank = "每日根据灵田种植积分结算排名奖励，积分越高奖励越丰厚。";
        }
        if(!map.ManorConfig.config.dec_shop){
          map.ManorConfig.config.dec_shop = "每日消耗灵田积分兑换稀有灵种与养成资源。";
        }
        if(!map.ManorConfig.config.exp_icon){
          map.ManorConfig.config.exp_icon = 200000001;
        }
        if(!map.ManorConfig.config.currency){
          map.ManorConfig.config.currency = 200000002;
        }
        if(!map.ManorConfig.rank || !map.ManorConfig.rank["1"]){
          map.ManorConfig.rank = {
            "1": {id: 1, ranking_personal: [1, 1], award_personal: [[200000003, 500], [200000002, 50000]]},
            "2": {id: 2, ranking_personal: [2, 10], award_personal: [[200000003, 200], [200000002, 20000]]},
            "3": {id: 3, ranking_personal: [11, 50], award_personal: [[200000003, 100], [200000002, 10000]]}
          };
        }
        if(!map.ManorConfig.event || !map.ManorConfig.event["1"]){
          map.ManorConfig.event = {
            "1": {id: 1, name: "{0}在{1}拜访了{2}，采集了{3}个{4}"},
            "2": {id: 2, name: "{0}在{1}为{2}浇水施肥，灵田长势喜人"},
            "3": {id: 3, name: "{0}在{1}协助{2}驱虫除草"},
            "4": {id: 4, name: "{0}在{1}收获了{2}的{3}个{4}"}
          };
        }
        if(!map.ManorConfig.thing || !map.ManorConfig.thing["1"] || typeof map.ManorConfig.thing["1"].effect !== "number"){
          map.ManorConfig.thing = {
            "1": {id: 1, name: "灵草", effect: 0.1},
            "2": {id: 2, name: "仙果", effect: 0.2}
          };
        } else {
          if(typeof map.ManorConfig.thing["1"].effect !== "number") map.ManorConfig.thing["1"].effect = 0.1;
          if(!map.ManorConfig.thing["2"]) map.ManorConfig.thing["2"] = {id: 2, name: "仙果", effect: 0.2};
          else if(typeof map.ManorConfig.thing["2"].effect !== "number") map.ManorConfig.thing["2"].effect = 0.2;
        }
        if(!map.ManorConfig.starvibes || !map.ManorConfig.starvibes["1"]){
          map.ManorConfig.starvibes = {
            "1": {id: 1, lv: 1, type: 1, reset: 1, discount: 8, limit: 10, cost: [[200000002, 500]], cost_sp: [[200000002, 400]], award: [[201000002, 5]]},
            "2": {id: 2, lv: 1, type: 1, reset: 1, discount: 9, limit: 10, cost: [[200000002, 1000]], cost_sp: [[200000002, 800]], award: [[200000003, 20]]},
            "3": {id: 3, lv: 2, type: 1, reset: 2, discount: 8, limit: 5, cost: [[200000002, 2000]], cost_sp: [[200000002, 1600]], award: [[205000300, 5]]},
            "4": {id: 4, lv: 3, type: 1, reset: 2, discount: 7, limit: 3, cost: [[200000003, 50]], cost_sp: [[200000003, 40]], award: [[203000002, 1]]}
          };
        }
        if(!map.ManorConfig.task || !map.ManorConfig.task["1"] || !map.ManorConfig.task["1"]["1"]){
          map.ManorConfig.task = {
            "1": {
              "1": {id: 1, dec: "今日收获灵田1次", target: 1, award: [[200000002, 5000]], award_exp: 50},
              "2": {id: 2, dec: "今日播种灵种2次", target: 2, award: [[200000003, 30]], award_exp: 80},
              "3": {id: 3, dec: "今日拜访好友灵田1次", target: 1, award: [[201000002, 5]], award_exp: 100}
            },
            "2": {
              "1": {id: 1, dec: "本周累计收获灵田5次", target: 5, award: [[200000003, 100]], award_exp: 200},
              "2": {id: 2, dec: "本周累计购买灵田商店3次", target: 3, award: [[205000300, 5]], award_exp: 300}
            }
          };
        }
        var _privDef = {
          "1": {id: 1, name: "灵田丰收特权", icon: "cbx_01", label: "cbx_01", time: 7, recharge: 120, effect: {time: 0.1, yield: 0.1, object: 9}},
          "2": {id: 2, name: "灵田加速特权", icon: "cbx_01", label: "cbx_01", time: 30, recharge: 121, effect: {time: 0.1, yield: 0.1, object: 8}},
          "3": {id: 3, name: "灵田折扣特权", icon: "cbx_01", label: "cbx_01", time: 30, recharge: 122, effect: {time: 0.15, yield: 0.15, object: 8}}
        };
        map.ManorConfig.privilege = map.ManorConfig.privilege || {};
        ["1", "2", "3"].forEach(function(pk){
          var cur = map.ManorConfig.privilege[pk];
          if(!cur || !cur.recharge || !cur.effect || cur.effect.object === undefined){
            map.ManorConfig.privilege[pk] = _privDef[pk];
          }
        });
      }
      if(!map.attributeListConfig || !map.attributeListConfig["1001"]){
        var baseAttrs = {
          "1001": {attribute: "生命", type: 0}, "1002": {attribute: "攻击", type: 0},
          "1003": {attribute: "防御", type: 0}, "1004": {attribute: "速度", type: 0},
          "1101": {attribute: "暴击", type: 0}, "1102": {attribute: "抗暴", type: 0},
          "1103": {attribute: "命中", type: 0}, "1104": {attribute: "闪避", type: 0},
          "1105": {attribute: "必杀", type: 0}, "1106": {attribute: "坚韧", type: 0},
          "1107": {attribute: "格挡", type: 0}, "1108": {attribute: "穿透", type: 0},
          "1201": {attribute: "护甲", type: 0}, "1202": {attribute: "破甲", type: 0},
          "2001": {attribute: "生命加成", type: 1}, "2002": {attribute: "攻击加成", type: 1},
          "2003": {attribute: "防御加成", type: 1}, "2004": {attribute: "速度加成", type: 1},
          "2203": {attribute: "无视防御", type: 1}, "2204": {attribute: "减免无视", type: 1},
          "2207": {attribute: "伤害加成", type: 1}, "2208": {attribute: "伤害减免", type: 1},
          "2213": {attribute: "治疗提升", type: 1}, "2214": {attribute: "治疗降低", type: 1},
          "2215": {attribute: "受疗提升", type: 1}, "2216": {attribute: "受疗降低", type: 1},
          "2217": {attribute: "暴伤加成", type: 1}, "2240": {attribute: "暴伤减免", type: 1},
          "2301": {attribute: "暴击率", type: 1}, "2302": {attribute: "抗暴率", type: 1},
          "2303": {attribute: "命中率", type: 1}, "2304": {attribute: "闪避率", type: 1},
          "2305": {attribute: "必杀率", type: 1}, "2306": {attribute: "坚韧率", type: 1},
          "2307": {attribute: "格挡率", type: 1}, "2308": {attribute: "穿透率", type: 1}
        };
        var attrProxy = new Proxy(baseAttrs, {
          get: function(t, p){
            if(p in t) return t[p];
            if(typeof p === 'symbol' || p === 'toJSON' || p === 'then') return undefined;
            var num = Number(p);
            return {attribute: "属性" + String(p), type: (!isNaN(num) && num >= 2000) ? 1 : 0};
          }
        });
        Config.addConfig("attributeListConfig", attrProxy);
      }
      var coupleAtlasDef = {
        atlas_level: {
          "1": {id: 1, open_level: 1}, "2": {id: 2, open_level: 1},
          "3": {id: 3, open_level: 60}, "4": {id: 4, open_level: 80},
          "5": {id: 5, open_level: 100}, "6": {id: 6, open_level: 120}
        }
      };
      var coupleAttrRatio1 = {"1001": 0.1, "1002": 0.1, "1003": 0.1, "1004": 0.05};
      var coupleAttrRatio2 = {"1001": 0.2, "1002": 0.2, "1003": 0.2, "1004": 0.1};
      var coupleWeaponDef = {
        lv_limit: {"0": 10, "1": 20, "2": 30, "3": 40, "4": 50, "5": 60}
      };
      var coupleUnlockSkillDef = {"1": {"1": 1, "2": 2, "3": 3, "4": 4}};
      if(!map.coupleCurrencyConfig){
        Config.addConfig("coupleCurrencyConfig", {
          dcl_open: 9999, level_open: 999, couple_talk_time: 10, couple_stay_time: 5,
          restrict: {quality_main: 5}, atlas: coupleAtlasDef, weapon: coupleWeaponDef,
          unlocking_skill: coupleUnlockSkillDef,
          attribute_ratio: coupleAttrRatio1, attribute_ratio2: coupleAttrRatio2
        });
      }else{
        if(map.coupleCurrencyConfig.couple_talk_time === undefined) map.coupleCurrencyConfig.couple_talk_time = 10;
        if(map.coupleCurrencyConfig.couple_stay_time === undefined) map.coupleCurrencyConfig.couple_stay_time = 5;
        if(!map.coupleCurrencyConfig.restrict) map.coupleCurrencyConfig.restrict = {quality_main: 5};
        else if(map.coupleCurrencyConfig.restrict.quality_main === undefined) map.coupleCurrencyConfig.restrict.quality_main = 5;
        if(!map.coupleCurrencyConfig.atlas || !map.coupleCurrencyConfig.atlas.atlas_level) map.coupleCurrencyConfig.atlas = coupleAtlasDef;
        if(!map.coupleCurrencyConfig.weapon || !map.coupleCurrencyConfig.weapon.lv_limit) map.coupleCurrencyConfig.weapon = coupleWeaponDef;
        if(!map.coupleCurrencyConfig.unlocking_skill) map.coupleCurrencyConfig.unlocking_skill = coupleUnlockSkillDef;
        if(!map.coupleCurrencyConfig.attribute_ratio) map.coupleCurrencyConfig.attribute_ratio = coupleAttrRatio1;
        if(!map.coupleCurrencyConfig.attribute_ratio2) map.coupleCurrencyConfig.attribute_ratio2 = coupleAttrRatio2;
      }
      if(!map.coupleWeaponLvConfig || !map.coupleWeaponLvConfig["1"]){
        var cwLvDef = {};
        for(var cwl=0; cwl<=60; cwl++){
          cwLvDef[String(cwl)] = {id: cwl, level: cwl, expend: [[200000002, 1000]], attribute: {"1001": cwl * 200, "1002": cwl * 20}};
        }
        Config.addConfig("coupleWeaponLvConfig", cwLvDef);
      }
      if(!map.coupleWeaponStarConfig || !map.coupleWeaponStarConfig["1"]){
        var cwStDef = {};
        for(var cws=0; cws<=5; cws++){
          cwStDef[String(cws)] = {id: cws, star: cws, expend: [[200000002, 2000]], attribute: {"1001": cws * 400, "1002": cws * 40}};
        }
        Config.addConfig("coupleWeaponStarConfig", cwStDef);
      }
      if(!map.breakthroughConfig || !map.breakthroughConfig["1"]){
        var btDef = {};
        for(var bi=1; bi<=20; bi++){
          btDef[String(bi)] = {
            id: bi, level: bi, cost: [[200000002, 1000]], expend: [[200000002, 1000]],
            exp: [[200000002, 500], [200000002, 500]], lucky_value: [0, 100],
            zhu_fu_max: 100, rate: 100,
            attribute: {"1001": bi * 300, "1002": bi * 30, "1003": bi * 20, "1004": bi * 5}
          };
        }
        Config.addConfig("breakthroughConfig", btDef);
      }
      if(!map.xiaoxiaolegameConfig || !map.xiaoxiaolegameConfig["1"] || !map.xiaoxiaolegameConfig["30"] || !map.xiaoxiaolegameConfig["101"] || !map.xiaoxiaolegameConfig["130"]){
        var xxlDef = map.xiaoxiaolegameConfig || {};
        var xxlShowIds = ["12010205", "12010105", "12010305", "12010101"];
        for(var xi=1; xi<=30; xi++){
          var ch1 = Math.floor((xi - 1) / 10) + 1;
          var idx1 = ((xi - 1) % 10) + 1;
          var num1 = 1000 + ch1 * 100 + idx1;
          var xShowId = xxlShowIds[(xi - 1) % xxlShowIds.length];
          if(!xxlDef[String(xi)]){
            var row1 = {id: xi, chapter: ch1, num: num1, show_id: xShowId, name: "家园灵阵" + xi, award: [[200000002, 5000]], reward_show: [200000002, 200000003]};
            if(idx1 === 3 || idx1 === 6 || idx1 === 10){ row1.reward2 = [[200000003, 100]]; }
            xxlDef[String(xi)] = row1;
          } else {
            if(!xxlDef[String(xi)].show_id) xxlDef[String(xi)].show_id = xShowId;
            if(String(xxlDef[String(xi)].num || "").length < 4) xxlDef[String(xi)].num = num1;
            if(typeof xxlDef[String(xi)].chapter !== "number" || xxlDef[String(xi)].chapter < 0 || xxlDef[String(xi)].chapter > 3) xxlDef[String(xi)].chapter = ch1;
            if(!xxlDef[String(xi)].reward_show) xxlDef[String(xi)].reward_show = [200000002, 200000003];
          }
          var ch2 = ch1;
          var num2 = 2000 + ch2 * 100 + idx1;
          if(!xxlDef[String(100 + xi)]){
            var row2 = {id: 100 + xi, chapter: ch2, num: num2, show_id: xShowId, name: "家园灵阵" + (xi + 30), award: [[200000002, 5000]], reward_show: [200000002, 200000003]};
            if(idx1 === 3 || idx1 === 6 || idx1 === 10){ row2.reward2 = [[200000003, 100]]; }
            xxlDef[String(100 + xi)] = row2;
          } else {
            if(!xxlDef[String(100 + xi)].show_id) xxlDef[String(100 + xi)].show_id = xShowId;
            if(String(xxlDef[String(100 + xi)].num || "").length < 4) xxlDef[String(100 + xi)].num = num2;
            if(typeof xxlDef[String(100 + xi)].chapter !== "number" || xxlDef[String(100 + xi)].chapter < 0 || xxlDef[String(100 + xi)].chapter > 3) xxlDef[String(100 + xi)].chapter = ch2;
            if(!xxlDef[String(100 + xi)].reward_show) xxlDef[String(100 + xi)].reward_show = [200000002, 200000003];
          }
        }
        Config.addConfig("xiaoxiaolegameConfig", xxlDef);
      }
      if(!map.HomeMainConfig || !map.HomeMainConfig.__wave3){
        var homeBuildMap = _buildRangeObj(1, 20, function(){
          return {level: {"1": {explore_num: 1, area: 1}, "2": {explore_num: 2, area: 2}}};
        });
        Config.addConfig("HomeMainConfig", {build: homeBuildMap, config: {}, __wave3: true});
      }
      if(!map.HomeAdventureConfig || !map.HomeAdventureConfig["1"] || !map.HomeAdventureConfig.config){
        var evLoseMap = _buildRangeObj(1, 20, function(){ return "探索遇险"; });
        var evWinMap = _buildRangeObj(1, 20, function(){ return "探索获得灵宝"; });
        var homeAdvBase = _buildRangeObj(1, 20, function(hai){
          return {id: hai, name: "灵脉奇遇", time: 3600, award: [[200000003, 50]], cost: [[200000002, 1000]], dec: "洞天奇遇探索", lose_event: evLoseMap, win_event: evWinMap};
        });
        homeAdvBase.config = {lose_event: evLoseMap, win_event: evWinMap};
        Config.addConfig("HomeAdventureConfig", homeAdvBase);
      }
      if(!map.artifactStoneConfig){
        Config.addConfig("artifactStoneConfig", {
          "1": {id: 1, name: "玄黄晶石", quality: 5, level: 1, attribute: {"1001": 500, "1002": 50}, expend: [[200000002, 1000]]}
        });
      }
      if(!map.artifactElemSuitConfig){
        Config.addConfig("artifactElemSuitConfig", {
          "1": {id: 1, name: "五行共鸣", num: 2, attribute: {"1001": 1000, "1002": 100}}
        });
      }
      if(!map.artifactfetterConfig){
        Config.addConfig("artifactfetterConfig", {
          "1": {id: 1, name: "上古神器阵", artifact_id: [12900000, 12900100], fetter_att_1: {"1001": 1500, "1002": 150}, attribute: {"1001": 1500, "1002": 150}}
        });
      }
      if(!map.artifactfetterposConfig){
        Config.addConfig("artifactfetterposConfig", {
          "1": {id: 1, pos: 1, public_id: 12900000, limit_lv: 1, limit_vip: 0},
          "2": {id: 2, pos: 2, public_id: 12900100, limit_lv: 1, limit_vip: 0}
        });
      }
      if(map.artifactConfig){
        if(!map.artifactConfig["12900001"]) map.artifactConfig["12900001"] = map.artifactConfig["1"] || {id: 12900001, name: "东皇钟", public_id: 12900000, star_level: 1, quality: 5, icon: "12900001"};
        if(!map.artifactConfig["12900101"]) map.artifactConfig["12900101"] = map.artifactConfig["2"] || {id: 12900101, name: "轩辕剑", public_id: 12900100, star_level: 1, quality: 5, icon: "12900101"};
      }
      if(!map.artifactWakConfig){
        Config.addConfig("artifactWakConfig", {
          "1": {id: 1, artifact_id: 1, star: 1, attribute: {"1001": 1000, "1002": 100}, expend: [[200000002, 10000]]}
        });
      }
      if(!map.artifactQuenchingConfig){
        Config.addConfig("artifactQuenchingConfig", {
          "1": {id: 1, level: 1, attribute: {"1001": 300, "1002": 30}, expend: [[200000002, 2000]]}
        });
      }
      if(!map.artifactcalledConfig || !map.artifactcalledConfig["101"]){
        var _artCallTier = {
          integral_max: 1000,
          integral_limit: 0,
          summon_1: {cost: [200000003, 100]},
          summon_5: {cost: [200000003, 450]},
          radio_item: [200000002, 200000003]
        };
        Config.addConfig("artifactcalledConfig", {
          "1": {id: 1, name: "神器之主", desc: "神器觉醒称号", attribute: {"1001": 800, "1002": 80}, integral_max: 1000, integral_limit: 0, summon_1: _artCallTier.summon_1, summon_5: _artCallTier.summon_5, radio_item: _artCallTier.radio_item},
          "101": {"0": _artCallTier, "1": _artCallTier, "2": _artCallTier, "3": _artCallTier}
        });
      }
      if(!map.nowcoupleTalentSkillConfig || !map.nowcoupleTalentSkillConfig["1"] || !Array.isArray(map.nowcoupleTalentSkillConfig["1"].skill_id)){
        Config.addConfig("nowcoupleTalentSkillConfig", {
          "1": {
            id: 1,
            skill_id: [301811111],
            skill_level: 10,
            name: "同心共鸣",
            attribute: [{"1001": 500, "1002": 50}],
            father_id: [],
            next_id: []
          }
        });
      }
      if(map.partnerTalentSkillConfig){
        var _ptRows = (map.partnerTalentSkillConfig.config && map.partnerTalentSkillConfig.config.data) ? map.partnerTalentSkillConfig.config.data : map.partnerTalentSkillConfig;
        Object.keys(_ptRows).forEach(function(ptk){
          var ptsr = _ptRows[ptk];
          if(ptsr && typeof ptsr === "object" && ptsr.skill_id && !ptsr.skill_id_c){
            ptsr.skill_id_c = ptsr.skill_id;
          }
        });
      }
      ["HomeFormulaConfig", "HomeGiftConfig",
       "HomeMaterialsConfig", "HomeSubproConfig", "HomeWeaponPoolConfig",
       "HomedropConfig", "HomegameConfig", "HomegameModelConfig",
       "BrawlConfig", "equipmentRefiningConfig",
       "dianFenaskConfig",
       "shanhaiFlagConfig", "shanhaiRankConfig", "shanhaiTaskConfig",
       "shanhaiachievementConfig", "shanhaieventConfig",
       "godstoneCurConfig",
       "treasureLevelConfig", "treasurestarConfig", "treasureItmeConfig",
       "SteleLevelConfig", "StelePokeConfig", "SteleSpokeConfig",
       "coupleBreakConfig", "coupleLvUpConfig", "coupleStarUpConfig",
       "coupleWeaponLvConfig", "coupleWeaponStarConfig", "coupleGodevilSkillConfig",
       "couplessCalledConfig",
       "activityRecruitConfig"].forEach(function(tbl){
        if(!map[tbl]) Config.addConfig(tbl, {});
      });
      if(!map.dianFenaskConfig || !map.dianFenaskConfig["1"]){
        Config.addConfig("dianFenaskConfig", _buildRangeObj(1, 20, function(qid){
          return {id: qid, question: "本轮巅峰对决哪一方将取得胜利？", target: 3};
        }));
      }
      if(!map.shanhaiachievementConfig || !map.shanhaiachievementConfig["1"] || !map.shanhaiachievementConfig["1"].detail){
        Config.addConfig("shanhaiachievementConfig", _buildRangeObj(1, 10, function(said){
          return {
            id: said, season: 1, type: 4,
            name: "山海里程碑" + said,
            desc: "山海历练里程碑成就" + said,
            detail: "完成山海历练目标第" + said + "阶",
            target_numer: said,
            award: [[200000003, 100 * said], [200000002, 20000 * said]]
          };
        }));
      }
      if(!map.HomegameConfig || !map.HomegameConfig.all || !map.HomegameConfig.all["101"]){
        var hgAll = {};
        for(var hgi = 1; hgi <= 10; hgi++){
          var hgid = 100 + hgi;
          hgAll[String(hgid)] = {
            id: hgid, type: 1, num_layers: hgi,
            reward: [[200000002, 10000 * hgi]],
            reward2: [[200000003, 50 * hgi]]
          };
        }
        Config.addConfig("HomegameConfig", {all: hgAll});
      }
      if(!map.HomegameModelConfig || !map.HomegameModelConfig["1001"] || !Array.isArray(map.HomegameModelConfig["1001"].advance_1)){
        Config.addConfig("HomegameModelConfig", {
          "1001": {id: 1001, res: "12010205", scale: 1, num: 1, initial_id: 12010205, advance_1: [[100, 12010205]]},
          "1003": {id: 1003, res: "12010205", scale: 1, num: 1, initial_id: 12010205, advance_1: [[100, 12010205]]}
        });
      }
      if(!map.act45007XXConfig || !map.act45007XXConfig.config || !map.act45007XXConfig.config.send_num){
        Config.addConfig("act45007XXConfig", {
          config: {activity_id: 4500701, pl_recover_cost: [200000003, 50], pl_initial: 100, send_num: [3, 2]},
          act4500701_config: {activity_id: 4500701, ranking_id: 1, ranking_limit_3: 10},
          act4500702_config: {activity_id: 4500702, ranking_id: 1, ranking_limit_3: 10}
        });
      }
      if(!map.HomeWeaponConfig || !Object.keys(map.HomeWeaponConfig).length){
        Config.addConfig("HomeWeaponConfig", _buildRangeObj(1, 50, function(hwid){
          return {id: hwid, quality: 5, name: "仙器"};
        }));
      }
      if(!map.DianFengMatchConfig || !map.DianFengMatchConfig.participant_num){
        var dfRank = {
          "1": [[200000003, 1000], [200000022, 50]],
          "2": [[200000003, 600], [200000022, 30]],
          "3-10": [[200000003, 300], [200000022, 10]]
        };
        Config.addConfig("DianFengMatchConfig", {
          participant_num: 256,
          vote_picture: "ui_fire_guess_top_png",
          vote_dec: "投票支持您心仪的选手，每轮可投一次。",
          vote_award: {"1": [[200000002, 50000]], "2": [[200000003, 100]], "3": [[200000003, 200]]},
          award_rank_new: dfRank,
          award_rank_new_fs: dfRank
        });
      }
      if(map.equipmentRefiningConfig && map.equipmentRefiningConfig.refining_limit === undefined){
        map.equipmentRefiningConfig.refining_limit = 15;
      }
      if(!map.couplessConfig || !map.couplessConfig["1"] || !map.couplessConfig["2"] || !map.couplessConfig["3"] || !map.couplessConfig["4"]){
        var cplDef = {};
        for(var ci=1; ci<=10; ci++){
          cplDef[String(ci)] = {
            id: ci, skin_id: ci, same_id: 1, quality_id: 5, star: ci,
            name: "青丘仙侣", action: "12010205", resource: "12010205", res_id: "12010205", icon: "12010205",
            text_xy: [0, 200], text: ["青丘仙侣与你同行"], voice: ["award_sound"], bust: "",
            skill_id: 300101411, skill_list: [300101411], skill_list2_c: [],
            skill_lv: [300101411], skill3_lv: [],
            rising_star: [[200000002, 1000]], unlock_cost: [[200000002, 1000]],
            exhibition: ci === 1 ? 0 : 1, dlc: 0, dlc_fly: 0,
            attribute: {"1001": 500 + ci * 500, "1002": 50 + ci * 50, "1003": 30 + ci * 30, "1004": 10 + ci * 5}
          };
        }
        Config.addConfig("couplessConfig", cplDef);
      }
      if(!map.steleCurrConfig || !map.steleCurrConfig.camp_tab){
        Config.addConfig("steleCurrConfig", {camp_tab: [1, 2, 3, 4], sp_poke: 1, exp: {}, cost: []});
      }
      if(!map.steleConfig || !map.steleConfig["101010100"]){
        Config.addConfig("steleConfig", {
          "101010100": {id: 101010100, quality: 1, camp: 1, same_id: 101010100, star: 1, name: "古文神碑", skill_id: 0, resource: "12010205", rising_star: [[200000002, 1000]], unlock_cost: [[200000002, 1000]], unloc_cost: [[200000002, 1000]], next_id: 0, attribute: {"1001": 500, "1002": 50}},
          "101020100": {id: 101020100, quality: 2, camp: 2, same_id: 101020100, star: 1, name: "玄武神碑", skill_id: 0, resource: "12010205", rising_star: [[200000002, 1000]], unlock_cost: [[200000002, 1000]], unloc_cost: [[200000002, 1000]], next_id: 0, attribute: {"1001": 500, "1002": 50}},
          "101030100": {id: 101030100, quality: 3, camp: 3, same_id: 101030100, star: 1, name: "朱雀神碑", skill_id: 0, resource: "12010205", rising_star: [[200000002, 1000]], unlock_cost: [[200000002, 1000]], unloc_cost: [[200000002, 1000]], next_id: 0, attribute: {"1001": 500, "1002": 50}},
          "101040100": {id: 101040100, quality: 4, camp: 4, same_id: 101040100, star: 1, name: "青龙神碑", skill_id: 0, resource: "12010205", rising_star: [[200000002, 1000]], unlock_cost: [[200000002, 1000]], unloc_cost: [[200000002, 1000]], next_id: 0, attribute: {"1001": 500, "1002": 50}}
        });
      }
      if(!map.coupleConfig || !map.coupleConfig["1"]){
        Config.addConfig("coupleConfig", {
          "1": {id: 1, cid: 1, skin_id: 1, same_id: 1, quality: 5, star: 1, show: 1, name: "青丘仙侣", action: "12010205", resource: "12010205", unlock_cost: [[200000002, 1000]], attribute: {"1001": 1000, "1002": 100}}
        });
      }
      if(!map.CoupleEclosionConfig){
        var ecStages = {"0": {"0": {exp: 100}}, "1": {"0": {exp: 100}, "1": {exp: 200}}};
        Config.addConfig("CoupleEclosionConfig", {
          config: {
            link: [1], open_dlc: 999, open_star: 99, guide: 0,
            dec: ["", "羽化一重", "羽化二重", "羽化三重"],
            skill_lock: {"1": 1, "2": 2, "3": 3},
            skill_contact: {"1": 1, "2": 2, "3": 3},
            effect_2: "", effect_3: ""
          },
          combo_skill: {"1": {"1": {skill_c: 300101411}}},
          eclosion_1: ecStages
        });
      }
      if(!map.HomeForgeConfig || !map.HomeForgeConfig["1"]){
        Config.addConfig("HomeForgeConfig", {
          "1": {id: 1, cost_limit: [1, 3], cost_num: 1},
          "2": {id: 2, cost_limit: [1, 3], cost_num: 1},
          "3": {id: 3, cost_limit: [1, 3], cost_num: 1}
        });
      }
      if(!map.godstoneConfig){
        Config.addConfig("godstoneConfig", {stone: {}, special: {}, potential: {}});
      }else{
        map.godstoneConfig.stone = map.godstoneConfig.stone || {};
        map.godstoneConfig.special = map.godstoneConfig.special || {};
        map.godstoneConfig.potential = map.godstoneConfig.potential || {};
      }
      if(!map.superartifactConfig){
        Config.addConfig("superartifactConfig", {config: {main_link_unlock: [], deputy_link_unlock: [], link_skill_unlock: []}, awaken: {}});
      }else{
        map.superartifactConfig.config = map.superartifactConfig.config || {main_link_unlock: [], deputy_link_unlock: [], link_skill_unlock: []};
        map.superartifactConfig.awaken = map.superartifactConfig.awaken || {};
      }
      var soulStarDef = {};
      var soulGrpDef = {};
      var soulStarTypeDef = {};
      var soulSeeds = [
        {same: 1000, name: "天枢星魂", grpName: "天枢星系", res: "12010205", quality: 6, nodes: ["天枢", "天璇", "天玑"]},
        {same: 1100, name: "摇光星魂", grpName: "摇光星系", res: "12010805", quality: 5, nodes: ["天权", "玉衡", "开阳"]},
        {same: 1200, name: "紫微星魂", grpName: "紫微星系", res: "12020205", quality: 5, nodes: ["紫微", "勾陈", "天皇"]}
      ];
      soulSeeds.forEach(function(seed){
        var same = seed.same;
        for(var st=1; st<=5; st++){
          var cid = same + st;
          soulStarDef[String(cid)] = {
            id: cid, cid: cid, same_id: same, quality: seed.quality, star: st,
            star_soul: st * 100, score: st * 1000, name: seed.name,
            resource: seed.res, action: seed.res, bust_effect: [],
            auxiliary_skill: [], main_skill: 300101411,
            main_skill_group: 1, gift_skill_show: 0,
            next_id: st < 5 ? (cid + 1) : 0,
            unlock_cost: [200000002, 1000],
            rising_star: [200000002, st * 2000],
            attribute: {"1001": st * 1000, "1002": st * 100, "1003": st * 60}
          };
        }
        var bases = [same * 100 + 100, same * 100 + 200, same * 100 + 300];
        soulGrpDef[String(same)] = {
          id: same, same_id: same, name: seed.grpName,
          skill_effect_type: String(same), star: 1,
          group: bases,
          position: [[180, 380], [360, 290], [540, 380]]
        };
        bases.forEach(function(base, bIdx){
          for(var nl=1; nl<=5; nl++){
            var nid = base + nl;
            soulStarTypeDef[String(nid)] = {
              id: nid, same_id: base, next_id: nl < 5 ? (nid + 1) : 0,
              name: seed.nodes[bIdx] || ("星节点" + (bIdx + 1)),
              resource: "200000002", quality: seed.quality,
              unlock_cost: [200000002, 1000],
              rising_star: [200000002, nl * 1500],
              attribute: {"1001": nl * 300, "1002": nl * 30}
            };
          }
        });
      });
      var soulLvDef = {};
      for(var sl=0; sl<=20; sl++){
        soulLvDef[String(sl)] = {
          id: sl, level: sl, exp: (sl + 1) * 100, coef: Number((sl * 0.1).toFixed(2)),
          expend: [[200000002, (sl + 1) * 1000]],
          cost: [[200000002, (sl + 1) * 1000]],
          attribute: {"1001": sl * 500, "1002": sl * 50}
        };
      }
      var soulCfgDef = {
        auxiliary_bit: 2,
        tips: "星魂共鸣可激活强力属性",
        reset_level_expend: [[200000002, 1000]],
        reset_group_expend: [[200000002, 1000]]
      };
      var soulVibesDef = {
        "1": {id: 1, level: 1, limit_lv: 1, attribute: {"5": {"1001": 500}, "6": {"1001": 600}}, effect_2: ""}
      };
      var soulIllustDef = {};
      for(var si=1; si<=6; si++){
        soulIllustDef[String(si)] = {
          id: si,
          level: si,
          name: "星宿图鉴" + si + "阶",
          star: 1,
          star_all: Math.max(1, si - 1),
          attribute: {"1001": si * 500, "1002": si * 50},
          total_attribute: {"1001": si * 1000, "1002": si * 100},
          cost: [[200000002, si * 1000]]
        };
      }
      if(!map.SoulStarConfig){
        Config.addConfig("SoulStarConfig", {
          config: soulCfgDef,
          group: soulGrpDef,
          star: soulStarDef,
          level: soulLvDef,
          starType: soulStarTypeDef,
          levelvibes: soulVibesDef,
          illustrated: soulIllustDef
        });
      }else{
        map.SoulStarConfig.config = map.SoulStarConfig.config || soulCfgDef;
        if(!map.SoulStarConfig.group || !Object.keys(map.SoulStarConfig.group).length) map.SoulStarConfig.group = soulGrpDef;
        map.SoulStarConfig.star = map.SoulStarConfig.star || {};
        if(!Object.keys(map.SoulStarConfig.star).length){
          map.SoulStarConfig.star = soulStarDef;
        }
        map.SoulStarConfig.level = map.SoulStarConfig.level || {};
        if(!map.SoulStarConfig.level["1"] || !map.SoulStarConfig.level["1"].expend) map.SoulStarConfig.level = soulLvDef;
        if(!map.SoulStarConfig.starType || !Object.keys(map.SoulStarConfig.starType).length || !map.SoulStarConfig.starType["100101"]) map.SoulStarConfig.starType = soulStarTypeDef;
        if(!map.SoulStarConfig.levelvibes || !Object.keys(map.SoulStarConfig.levelvibes).length) map.SoulStarConfig.levelvibes = soulVibesDef;
        if(!map.SoulStarConfig.illustrated || !Object.keys(map.SoulStarConfig.illustrated).length) map.SoulStarConfig.illustrated = soulIllustDef;
      }
      if(!map.Draw100Config){
        Config.addConfig("Draw100Config", {draw_100: {cost: [], max_num: 100}});
      }else if(!map.Draw100Config.draw_100){
        map.Draw100Config.draw_100 = {cost: [], max_num: 100};
      }
      if(!map.ManoraltarConfig || !map.ManoraltarConfig.altar || !map.ManoraltarConfig.altar["1"]){
        var altarSkills = {};
        var altarNames = {"1": "玄灵诀", "2": "太古诀", "3": "破军诀", "4": "御守诀"};
        ["1", "2", "3", "4"].forEach(function(sk){
          altarSkills[sk] = {};
          var nm = altarNames[sk] || ("灵诀" + sk);
          for(var al=0; al<=30; al++){
            var attrAdd = al * 100;
            var dmgAdd = al * 5;
            altarSkills[sk]["" + al] = {
              name: nm,
              desc: nm + "蕴含洪荒灵力，可大幅增强守护灵兽战力。",
              attr_desc: "全属性 +" + attrAdd,
              add_desc: "灵兽伤害 +" + dmgAdd + "%",
              attr_add: attrAdd,
              dmg_add: dmgAdd,
              unlock: 0,
              icon: 311001
            };
            if(al < 30) altarSkills[sk]["" + al].use = [[200000002, (al + 1) * 3000]];
          }
        });
        var altarCol1 = {}, altarCol2 = {};
        for(var cl=1; cl<=20; cl++){
          altarCol1["" + cl] = {skill_id: [1, 2], lv: cl, name: "初阶灵诀阵", add_desc: "全属性+" + (cl * 5) + "%"};
          altarCol2["" + cl] = {skill_id: [3, 4], lv: cl, name: "太古灵诀阵", add_desc: "伤害+" + (cl * 5) + "%"};
        }
        Config.addConfig("ManoraltarConfig", {
          altar: altarSkills,
          collection: {
            "1": altarCol1,
            "2": altarCol2
          },
          config: {}
        });
      }
      if(!map.ManorCopyConfig || !map.ManorCopyConfig.copy || !map.ManorCopyConfig.copy["1"]){
        Config.addConfig("ManorCopyConfig", {
          config: {picture_chapter: {"1": "第一章", "2": "第二章"}, red_dot: {"1": 250306011, "2": 250306012}, energy_max: 5},
          stage: {
            "1": {
              "1": {copy_id: 1, award: [[200000002, 20000]]},
              "2": {copy_id: 2, award: [[200000002, 30000]]},
              "3": {copy_id: 3, award: [[200000002, 40000]]},
              "4": {copy_id: 4, award: [[200000003, 100]]}
            },
            "2": {
              "1": {copy_id: 1, award: [[200000002, 50000]]},
              "2": {copy_id: 2, award: [[200000002, 60000]]},
              "3": {copy_id: 3, award: [[200000002, 70000]]},
              "4": {copy_id: 4, award: [[200000003, 200]]}
            }
          },
          copy: {
            "1": {
              "1": {name: "山海初关", desc: "守卫灵脉", award: [[200000002, 20000]], repeat: [[200000002, 10000]], fight_id: 401},
              "2": {name: "山海二关", desc: "守卫灵脉", award: [[200000002, 30000]], repeat: [[200000002, 15000]], fight_id: 401},
              "3": {name: "山海三关", desc: "守卫灵脉", award: [[200000002, 40000]], repeat: [[200000002, 20000]], fight_id: 401},
              "4": {name: "山海四关", desc: "守卫灵脉", award: [[200000003, 100]], repeat: [[200000002, 25000]], fight_id: 401}
            },
            "2": {
              "1": {name: "洪荒初关", desc: "守卫灵脉", award: [[200000002, 50000]], repeat: [[200000002, 20000]], fight_id: 401},
              "2": {name: "洪荒二关", desc: "守卫灵脉", award: [[200000002, 60000]], repeat: [[200000002, 25000]], fight_id: 401},
              "3": {name: "洪荒三关", desc: "守卫灵脉", award: [[200000002, 70000]], repeat: [[200000002, 30000]], fight_id: 401},
              "4": {name: "洪荒四关", desc: "守卫灵脉", award: [[200000003, 200]], repeat: [[200000002, 35000]], fight_id: 401}
            }
          }
        });
      }
      if(!map.ManorGuardConfig) Config.addConfig("ManorGuardConfig", {config: {}, skill: {}, buff: {}, update: {}});
      if(!map.ContendHeavensConfig || !map.ContendHeavensConfig.config || !map.ContendHeavensConfig.config.coins){
        Config.addConfig("ContendHeavensConfig", {
          config: {
            shop_id: "1010", nvelope_award: [], guess_time: [0, 0], fight_time: [0, 86400],
            guess_ready: 0, guess: 0, guess_play: 0, fight_ready: 0, fight_play: 86400,
            picture: "common_bg1", coins: [200000002, 100], award_dec: "赛季结束后按排名发放奖励",
            server_dec: "本服-1服"
          },
          nvelope: {},
          building: {"1": {id: 1, name: "问鼎主殿", pos: [360, 640]}},
          group: {"1": {id: 1, name: "人界"}, "2": {id: 2, name: "天界"}},
          rank: {"1": {"1": {id: 1, cid: "1-1", ranking: [1, 1], award: [[200000003, 200]]}, "2": {id: 2, cid: "2-10", ranking: [2, 10], award: [[200000003, 100]]}}}
        });
      }
      if(window.GameCache && GameCache.WenDingCache){
        var _wdNow = Math.floor(Date.now() / 1000);
        var _wdDate = (_wdNow - 86400) + "-" + (_wdNow + 6 * 86400);
        if(!GameCache.WenDingCache.open_info){
          GameCache.WenDingCache.open_info = {group: 1, group_small: 1, state: 1, season: 1, timer: 86400, is_sign: 1, attend: 1, season_date: _wdDate};
        }else if(!GameCache.WenDingCache.open_info.season_date || String(GameCache.WenDingCache.open_info.season_date).indexOf("-") === -1){
          GameCache.WenDingCache.open_info.season_date = _wdDate;
        }
      }
      var owArenaDef = {
        dec_icon: "",
        star_max: 50,
        daily_time: 5,
        partner_unlock: {},
        big_activity_id: 0,
        small_activity_id: 0,
        activity_icon: "",
        icon: "bullring_rank_1",
        preview_picture: "bullring_rank_1",
        rank_effect: "",
        refresh_time: 43200,
        comment_show: 10,
        battle_library: {partner_benming: {limit: 1}, couples: [], guard_beast: [], pet: [], array: [], soulstar: [], magic_skill_id: []},
        battle_library_show: {},
        rank_award: {
          "1": {show_picture: "zj_figure_1", show_name: "zj_name_1", name: "初阶奖"},
          "2": {show_picture: "zj_figure_1", show_name: "zj_name_1", name: "巅峰奖"}
        },
        ranking_award: {"1": {ranking: [1, 1], award: [[200000002, 10000]]}},
        troop_num_control: _buildRangeObj(1, 6, function(){
          return {"0": {num: 1}, "1": {num: 1}, "10": {num: 2}, "20": {num: 3}};
        }),
        bg: {"0": "otherworld_bg_1_jpg", "1": "otherworld_bg_1_jpg"},
        bg_effect: {},
        pass_effect: ""
      };
      if(!map.otherWorldArenaConfig){
        Config.addConfig("otherWorldArenaConfig", owArenaDef);
      }else{
        Object.keys(owArenaDef).forEach(function(owk){
          if(map.otherWorldArenaConfig[owk] === undefined) map.otherWorldArenaConfig[owk] = owArenaDef[owk];
        });
        if(map.otherWorldArenaConfig.battle_library){
          ["couples", "guard_beast", "pet", "array", "soulstar", "magic_skill_id"].forEach(function(bk){
            if(map.otherWorldArenaConfig.battle_library[bk] === undefined){
              map.otherWorldArenaConfig.battle_library[bk] = [];
            }
          });
        }
      }
      if(!map.otherWorldArenaRankConfig || !map.otherWorldArenaRankConfig["1"] || String(map.otherWorldArenaRankConfig["1"].rank_name || "").indexOf("段位") !== -1){
        var romans = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X"];
        var owRankBase = _buildRangeObj(0, 50, function(ori){
          var rName = "初入";
          var rTier = 1;
          var rAward = [[200000002, 5000]];
          if(ori >= 1 && ori <= 5){
            rName = "青铜" + romans[ori - 1];
            rTier = 1;
            rAward = [[200000002, 8000]];
          }else if(ori >= 6 && ori <= 10){
            rName = "白银" + romans[ori - 6];
            rTier = 2;
            rAward = [[200000002, 12000]];
          }else if(ori >= 11 && ori <= 15){
            rName = "黄金" + romans[ori - 11];
            rTier = 3;
            rAward = [[200000002, 18000], [200000003, 50]];
          }else if(ori >= 16 && ori <= 20){
            rName = "铂金" + romans[ori - 16];
            rTier = 4;
            rAward = [[200000002, 25000], [200000003, 100]];
          }else if(ori >= 21 && ori <= 30){
            rName = "钻石" + romans[ori - 21];
            rTier = 5;
            rAward = [[200000002, 35000], [200000003, 150]];
          }else if(ori >= 31){
            rName = "王者" + (ori - 30) + "星";
            rTier = 6;
            rAward = [[200000002, 50000], [200000003, 250]];
          }
          return {
            rank_integral: ori * 100,
            rank_name: rName,
            rank: rTier,
            star: [0, 3],
            rank_award: rAward
          };
        });
        Config.addConfig("otherWorldArenaRankConfig", owRankBase);
      }
      if(!map.shanhaiHistoricalConfig){
        Config.addConfig("shanhaiHistoricalConfig", {
          config: {"1": {season: 1}, "2": {season: 1}, "3": {season: 1}},
          season: {"1": {story_desc: "洪荒山海世界开启"}, "2": {story_desc: "山海新赛季"}, "3": {story_desc: "鸿蒙远征"}}
        });
      }
      if(!map.shanhaiBascicConfig || !map.shanhaiBascicConfig.map){
        var _shBase = map.shanhaiBascicConfig || {};
        _shBase.map = _shBase.map || {gw: 2400, gh: 1800, cw: 120, ch: 120};
        _shBase.power = _shBase.power || {power_cost: 10, max_power: 100};
        _shBase.show_time = _shBase.show_time || 86400;
        _shBase.game_time = _shBase.game_time || 86400;
        _shBase.set_day = _shBase.set_day || 0;
        _shBase.test_time = _shBase.test_time || {};
        Config.addConfig("shanhaiBascicConfig", _shBase);
      }
      ["shanhaiBascicConfig", "shanhaiGreeceBascicConfig"].forEach(function(sbk){
        var sb = map[sbk];
        if(!sb || typeof sb !== "object"){ sb = {}; Config.addConfig(sbk, sb); }
        sb.power = sb.power || {power_cost: 10, max_power: 100};
        sb.troop_restrict = sb.troop_restrict || [1, 1, 1, 1, 1];
        sb.on_hook = sb.on_hook || {limit: 10};
        if(!sb.energy_gift || !sb.energy_gift["1"]){
          sb.energy_gift = {
            "1": {id: 1, dec: "初级精力", picture: "act_3001301", recharge_id: 302},
            "2": {id: 2, dec: "中级精力", picture: "act_3001301", recharge_id: 302},
            "3": {id: 3, dec: "高级精力", picture: "act_3001301", recharge_id: 303}
          };
        }
        if(!sb.force_intro || !sb.force_intro["1"]){
          sb.force_intro = {
            "1": "天荒古域：上古神兽栖息之地，万族争锋。",
            "2": "沧海仙洲：东海灵脉汇聚之境，物华天宝。",
            "3": "幽冥玄渊：暗影星辉交织之域，奇遇频现。",
            "4": "太初昆仑：众神问道封神之巅，霸业所归。"
          };
        }
      });
      var _shArcDefault = _buildRangeObj(1, 20, function(bid){
        var _pos = [2 + (bid % 5) * 3, 2 + Math.floor(bid / 5) * 3];
        return {id: bid, name: "山海灵域" + bid, level: 1, x: 200 + (bid % 5) * 300, y: 200 + Math.floor(bid / 5) * 300, grid: _pos, position: _pos, position_fly: _pos, connection: [], type: bid === 1 ? 1 : 2, earnings: [[200000002, 1000], [200000003, 10], [201000002, 5]], first: bid === 1 ? 1 : 0};
      });
      var _shArcRoot = map.shanhaiArcConfig || {};
      ["shanhai", "fly", "god", "all_worlds"].forEach(function(ak){
        if(!_shArcRoot[ak] || !Object.keys(_shArcRoot[ak]).length) _shArcRoot[ak] = _shArcDefault;
        else {
          Object.keys(_shArcRoot[ak]).forEach(function(bk){
            var b = _shArcRoot[ak][bk];
            if(b && typeof b === "object"){
              if(!b.earnings) b.earnings = [[200000002, 1000], [200000003, 10], [201000002, 5]];
              if(!b.position) b.position = b.grid || [4, 4];
            }
          });
        }
      });
      Config.addConfig("shanhaiArcConfig", _shArcRoot);
      var _shRankEntry = {
        kill_rank: [{"1": [[200000003, 500], [200000002, 50000]]}],
        zongzu_rank: [{"1": [[200000003, 500], [200000002, 50000]]}],
        personal_rank: [{"1": [[200000003, 500], [200000002, 50000]]}],
        force_rank: [{"1": [[200000003, 500], [200000002, 50000]]}],
        world_rank: [{"1": [[200000003, 500], [200000002, 50000]]}],
        sd_rank: [{"1": [[200000003, 500], [200000002, 50000]]}],
        zz_rank: [{"1": [[200000003, 500], [200000002, 50000]]}]
      };
      var _shRankRoot = map.shanhaiRankConfig || {};
      ["planes_initial", "planes_fs1001", "planes_fs1002", "planes_fs1003", "planes_fs1004", "planes_fs1005", "planes_fly", "planes_fly_prelim", "planes_fly_god_high", "planes_fly_god_low", "planes_all_worlds"].forEach(function(rk){
        if(!_shRankRoot[rk] || !_shRankRoot[rk].kill_rank) _shRankRoot[rk] = _shRankEntry;
      });
      Config.addConfig("shanhaiRankConfig", _shRankRoot);
      if(!map.shanhaieventConfig || !Object.keys(map.shanhaieventConfig).length){
        var _shEv = {};
        for(var _ei = 1; _ei <= 20; _ei++){
          var _shBox = ((_ei - 1) % 3) + 1;
          var _shDesc = _ei <= 3 ? ("洪荒山海纪元待开启（卷" + _shBox + "）") : ("洪荒异兽初现，探索山海大世界第" + _ei + "章。");
          _shEv[String(_ei)] = {
            id: _ei,
            boxType: _shBox,
            title: "山海纪元·第" + _ei + "章",
            name: "山海纪元·第" + _ei + "章",
            desc: _shDesc,
            detail: _shDesc,
            priority: _ei <= 3 ? 0 : _ei
          };
        }
        Config.addConfig("shanhaieventConfig", _shEv);
      }
      if(!map.shanhaiFlagConfig || !map.shanhaiFlagConfig.lexicon){
        Config.addConfig("shanhaiFlagConfig", {
          lexicon: {"1": "山", "2": "海", "3": "仙", "4": "道"},
          random_lexicon: {"1": "山", "2": "海", "3": "仙", "4": "道"},
          fixed: "宗"
        });
      }
      if(!map.shanhaiTaskConfig || !map.shanhaiTaskConfig.shanhai || !map.shanhaiTaskConfig.shanhai["6"]){
        var _shTasks = {
          "1": {id: 1, type: 3, season_open_day: 1, target_numer: 1, name: "初入山海", dec: "踏入山海世界", detail: "踏入山海世界并完成首次历练", award: [[200000003, 180], [200000002, 40000], [203000002, 1]], icon: "200000003"},
          "2": {id: 2, type: 3, season_open_day: 1, target_numer: 1, name: "山海探秘", dec: "探索山海洞府1处", detail: "探索山海世界洞府1处", award: [[200000003, 200], [200000002, 50000], [205000500, 10]], icon: "200000003"},
          "3": {id: 3, type: 3, season_open_day: 1, target_numer: 3, name: "遍览八荒", dec: "探索山海洞府3处", detail: "探索山海世界洞府3处", award: [[200000003, 300], [200000002, 80000], [203000002, 2]], icon: "200000003"},
          "4": {id: 4, type: 1, season_open_day: 1, target_numer: 3, name: "仙域筑基", dec: "山海建筑总等级达到3级", detail: "山海建筑总等级达到3级", award: [[200000003, 260], [201000002, 40], [205000500, 15]], icon: "200000003"},
          "5": {id: 5, type: 1, season_open_day: 1, target_numer: 1, name: "灵脉丰饶", dec: "领取山海产出1次", detail: "领取山海世界累计产出1次", award: [[200000003, 220], [200000002, 60000], [201000004, 20]], icon: "200000003"},
          "6": {id: 6, type: 1, season_open_day: 1, target_numer: 5, name: "山海宗师", dec: "探索山海洞府5处", detail: "探索山海世界洞府5处", award: [[200000003, 500], [203000002, 3], [205000500, 25]], icon: "200000003"}
        };
        Config.addConfig("shanhaiTaskConfig", {shanhai: _shTasks, god: _shTasks, all_worlds: _shTasks});
      }
      if(!map.ConflictWarConfig || !map.ConflictWarConfig.config || !map.ConflictWarConfig.config.picture || !map.ConflictWarConfig.unit){
        Config.addConfig("ConflictWarConfig", {
          rank: {},
          show: {},
          skill: {},
          chat: {},
          unit: {"1": {id: 1, injure: 10, scale: 1}},
          config: {
            totalwin_reward: [], reward_tips: "",
            name1: "神族", name2: "魔族",
            picture: ["common_bg1", 1280],
            picture_map1: ["common_bg1", 1280],
            picture_map2: ["common_bg1", 1280],
            picture_map1_loop: ["common_bg1", 1280],
            picture_map2_loop: ["common_bg1", 1280],
            maploop: 1,
            times: 10,
            win_condition1: 100000,
            win_eff: [10000, "500000060"],
            lose_eff: [10000, "500000060"],
            use_item: [200000003, 50],
            fight_bgm: ""
          }
        });
      }
      if(map.prophetConfig){
        ["1", "2", "3", "101", "fly_1"].forEach(function(pk){
          if(!map.prophetConfig[pk]) map.prophetConfig[pk] = {};
          if(!map.prophetConfig[pk].integral) map.prophetConfig[pk].integral = {integral_max: 1000};
        });
        Object.keys(map.prophetConfig).forEach(function(pk){
          var row = map.prophetConfig[pk];
          if(row && typeof row === "object" && !row.integral){
            row.integral = {integral_max: 1000};
          }
        });
      }
      if(!map.shanhaiBascicConfig){
        Config.addConfig("shanhaiBascicConfig", {power: {power_cost: 1}, troop_restrict: [1, 1, 1, 1, 1]});
      }
      if(!map.shanhaiArcConfig){
        Config.addConfig("shanhaiArcConfig", {all_worlds: {}, god: {}});
      }
      if(!map.fateTalentConfig){
        Config.addConfig("fateTalentConfig", {talent_tree: {}});
      }
      if(!map.fateTalentSkillConfig){
        Config.addConfig("fateTalentSkillConfig", {"1": {id: 1, skill_id: 301811111, name: "狂暴天赋"}});
      }
      if(!map.abyssConfig || !map.abyssConfig.first){
        var abyssObj = _buildRangeObj(1, 10, function(ai){
          return {id: ai, name: "无尽深渊" + ai + "层", fight: 100000 * ai, reward: [[200000002, 5000 * ai]]};
        });
        abyssObj.first = {
          "0": {
            picture: "zj_figure_1.jpg",
            news: {
              "0": {award: [[200000002, 5000]], desc: "深渊初章奖励"},
              "1": {award: [[200000003, 50]], desc: "深渊觉醒奖励"}
            }
          }
        };
        Config.addConfig("abyssConfig", abyssObj);
      }
      if(!map.abyssBossConfig || !map.abyssBossConfig.force_rank || Array.isArray(map.abyssBossConfig.force_rank["1"]) || !map.abyssBossConfig.support || !map.abyssBossConfig.picture_2){
        Config.addConfig("abyssBossConfig", {
          force_rank: {
            "1": {rank: [[200000003, 200]], kill: [[200000002, 20000]]},
            "2-10": {rank: [[200000002, 10000]], kill: [[200000002, 5000]]}
          },
          person_rank: {"1": [[200000003, 200]], "2-10": [[200000002, 10000]]},
          picture_1: {"1": "zj_figure_1", "2": "zj_figure_1"},
          picture_2: {"0": "common_bg1", "1": "common_bg1", "2": "common_bg1"},
          boss_effec: {"0": "500000060", "1": "500000060", "2": "500000060"},
          effec: {"0": "500000060", "1": "500000060", "2": "500000060"},
          audio: {"1": "battle_bgm", "2": "battle_bgm"},
          support: {"1": 300000101, "2": 300000102},
          support_cost: [[200000003, 50]],
          support_addition: [1002, 100],
          fight_cost: [[200000003, 100]],
          fight_id: {"0": 401010001, "1": 401010001, "2": 401010001}
        });
      }
      if(!map.abysspromoteCurrencyConfig){
        Config.addConfig("abysspromoteCurrencyConfig", {hide: [], promote_overview: {picture: "zj_figure_1"}});
      }
      if(!map.ruleConfig || !map.ruleConfig["10000010"] || !map.ruleConfig["10000010"].show || !map.ruleConfig["10000010"].skill){
        Config.addConfig("ruleConfig", {
          "1": {id: 1, same_id: 1, show: 1, sort: 1, name: "混沌法则", icon: "300101411", quality: 5, star: 1, camp: 1, skill: 300000101, bust: "12010205", bust_effect: [], rising_star: [[200000002, 5000]], attribute: {"1001": 1000, "1002": 100}},
          "10000010": {id: 10000010, same_id: 1000001, show: 1, sort: 1, name: "太初法则", icon: "300101411", quality: 5, star: 0, camp: 1, skill: 300000101, bust: "12010205", bust_effect: [], rising_star: [[200000002, 5000]], attribute: {"1001": 1000, "1002": 100}},
          "10000020": {id: 10000020, same_id: 1000002, show: 1, sort: 2, name: "九天法则", icon: "300101411", quality: 5, star: 0, camp: 2, skill: 300000102, bust: "12010105", bust_effect: [], rising_star: [[200000002, 5000]], attribute: {"1001": 1000, "1002": 100}},
          "10000030": {id: 10000030, same_id: 1000003, show: 1, sort: 3, name: "鸿蒙法则", icon: "300101411", quality: 5, star: 0, camp: 3, skill: 300000103, bust: "12010305", bust_effect: [], rising_star: [[200000002, 5000]], attribute: {"1001": 1000, "1002": 100}}
        });
      }
      if(!map.ruleKarmaConfig){
        Config.addConfig("ruleKarmaConfig", {
          "1": {id: 1, same_id: 1, name: "法则缘分", cost: [[200000002, 1000]]}
        });
      }
      if(!map.ruleLevelConfig){
        Config.addConfig("ruleLevelConfig", _buildRangeObj(0, 200, function(rlv){
          return {id: rlv, level: rlv, exp: Math.max(100, rlv * 100), attribute: {"1001": rlv * 500, "1002": rlv * 50}};
        }));
      }
      if(!map.rulePowerConfig){
        Config.addConfig("rulePowerConfig", _buildRangeObj(0, 10, function(rpi){
          return {id: rpi, point_num_1: 10 * (rpi + 1), material: [[200000002, 1000 * (rpi + 1)]]};
        }));
      }
      if(!map.treasuremapConfig){
        Config.addConfig("treasuremapConfig", {
          "1": {id: 1, name: "秘境寻宝", grid: 20, dice_cost: [200000003, 50]}
        });
      }
      if(!map.treasureeventConfig){
        Config.addConfig("treasureeventConfig", {
          "101": {id: 101, award: [200000002, 1000], desc: "发现秘境宝箱"}
        });
      }
      if(!map.treasureawardConfig){
        Config.addConfig("treasureawardConfig", {
          "1": {id: 1, award: [[200000002, 5000]]}
        });
      }
      if(!map.treasureDrawConfig){
        var tdEntry = {
          id: 1, name: "秘宝祈愿",
          prob_show: [["200000002", 50]], award_num: 1,
          cost: [[200000003, 100]], cost_10: [[200000003, 900]],
          radio_name_2: "#6de349", radio_txt_2: " 获得了 ",
          radio_color: {"1": {color_2: "#ffe040"}, "5": {color_2: "#ff8800"}, "6": {color_2: "#ff3333"}}
        };
        Config.addConfig("treasureDrawConfig", {"1": tdEntry, "2": tdEntry, "3": tdEntry});
      }
      if(!map.treasureAtlasLevelConfig){
        Config.addConfig("treasureAtlasLevelConfig", _buildRangeObj(0, 20, function(alv){
          return {id: alv, lv: alv, score_total: alv * 100, attribute: {"1001": alv * 500, "1002": alv * 50}};
        }));
      }
      if(!map.fateActiveConfig || !map.fateActiveConfig.position){
        Config.addConfig("fateActiveConfig", {
          position: {"1": [12010205], "2": [12010105], "3": [12010305]},
          dlc: {},
          active_cost: [[200000002, 10000]],
          active_cost_greece: [[200000002, 10000]],
          deactive_cost: [[200000003, 100]],
          fateExtraSkill_open_lv: 1,
          benm_st: {"1": {"1": {id: 1, round: {type: 1}, line: {}, desc: "灵脉初开"}}}
        });
      }
      if(!map.fateEvolutionClassConfig){
        Config.addConfig("fateEvolutionClassConfig", {"1": {id: 1, name: "初阶化形"}});
      }
      if(!map.fateEvolutionConfig){
        Config.addConfig("fateEvolutionConfig", _buildRangeObj(0, 10, function(elv){
          return {id: elv, evolution_class: 1, evolution_level: elv, materials_cost: [[200000002, 5000]], materials_cost_greece: [[200000002, 5000]], attribute: {"1001": 500 * elv}};
        }));
      }
      if(!map.fateLvUpConfig){
        Config.addConfig("fateLvUpConfig", _buildRangeObj(0, 20, function(flv){
          return {id: flv, level: flv, realm: 1, phase: (flv % 10) + 1, exp: Math.max(100, flv * 100), attribute: {"1001": 500 * flv}};
        }));
      }
      if(!map.fateLvUpRealmConfig){
        Config.addConfig("fateLvUpRealmConfig", {"1": {id: 1, realm: 1, name: "灵境"}});
      }
      ["fateExtraSkillConfig", "fateFetterCombinConfig", "fateFetterConfig",
       "fateSpiritConfig", "fateStoryConfig",
       "MinecontestTerrainConfig",
       "bitplaneWarConfig",
       "zhuanjiConfig",
       "campbattleConfig",
       "otherworldConfig", "shanhaiArcGreekConfig",
       "shanhaiGodBascicConfig", "shanhaiGreeceFlagConfig",
       "shanhaiGreeceRankConfig", "shanhaiGreeceTreasuryConfig", "shanhaiNewThemeConfig",
       "shanhaiTaskGreeceConfig"].forEach(function(tbl){
        if(!map[tbl]) Config.addConfig(tbl, {});
      });
      if(!map.bitplaneAwardConfig || !map.bitplaneAwardConfig.initial_award || !map.bitplaneAwardConfig.fly_award){
        var bpAwDef = {
          rank_limit: 0,
          faction_rank: {
            "1": {all_award: [[200000003, 500], [200000002, 50000]], shaikh_award: [[200000003, 300]]},
            "2": {all_award: [[200000003, 300], [200000002, 30000]], shaikh_award: [[200000003, 200]]},
            "3": {all_award: [[200000003, 200], [200000002, 20000]], shaikh_award: [[200000003, 100]]},
            "4": {all_award: [[200000003, 100], [200000002, 10000]], shaikh_award: [[200000003, 50]]}
          },
          personal_rank: {
            "1-1": [[200000003, 500], [200000002, 50000]],
            "2-5": [[200000003, 300], [200000002, 30000]],
            "6-20": [[200000003, 150], [200000002, 15000]],
            "21-50": [[200000002, 10000]]
          }
        };
        Config.addConfig("bitplaneAwardConfig", {rank_limit: 0, initial_award: bpAwDef, fly_award: bpAwDef});
      }else{
        if(map.bitplaneAwardConfig.rank_limit === undefined) map.bitplaneAwardConfig.rank_limit = 0;
        if(map.bitplaneAwardConfig.initial_award && map.bitplaneAwardConfig.initial_award.rank_limit === undefined) map.bitplaneAwardConfig.initial_award.rank_limit = 0;
        if(map.bitplaneAwardConfig.fly_award && map.bitplaneAwardConfig.fly_award.rank_limit === undefined) map.bitplaneAwardConfig.fly_award.rank_limit = 0;
      }
      if(!map.kingsConfig || !map.kingsConfig.chapter || !map.kingsConfig.chapter["10"]){
        var kgCh = {};
        for(var kci = 1; kci <= 10; kci++){
          kgCh[String(kci)] = {
            id: kci, day: 1, map: kci,
            top: "第" + kci + "章",
            title: "山海王者第" + kci + "章",
            dec: "探索洪荒秘境，收集灵宝并击败章节守卫。",
            conditions: "通关上一章节解锁",
            award: [[200000002, 5000 * kci], [200000003, 50]]
          };
        }
        Config.addConfig("kingsConfig", {
          chapter: kgCh,
          player: {scale: {"1": 1, "2": 1, "3": 1}},
          limit_dec: {"1": "完成前置任务解锁"}
        });
      }
      if(!map.systemxianmaizhengduoConfig || !map.systemxianmaizhengduoConfig.main_interface_dec){
        var xmOrder = {
          "1": {award: [[200000002, 100]], p_num: 10, area: [1, 1]},
          "2": {award: [[200000002, 200]], p_num: 20, area: [2, 5]},
          "3": {award: [[200000003, 50]], p_num: 30, area: [6, 10]}
        };
        var xmCfg = {
          main_interface_dec: "占领山海灵脉，获取宗族与个人灵石加成！",
          help: "山海灵脉争夺玩法说明：占领灵脉产出积分与灵石奖励。",
          joinfactor: {familylvl: 1, personpower: 0},
          card_use: 1,
          battle: {battlebuy: [[100, 1]]},
          p_awardshow: [200000002],
          person_orderaward: xmOrder,
          family_orderaward: xmOrder
        };
        for(var xmi=1001; xmi<=1005; xmi++){
          xmCfg["person_orderaward_fs" + xmi] = xmOrder;
          xmCfg["family_orderaward_fs" + xmi] = xmOrder;
        }
        Config.addConfig("systemxianmaizhengduoConfig", xmCfg);
      }
      if(!map.campTrialCurrencyConfig){
        Config.addConfig("campTrialCurrencyConfig", {
          open_lv: 95, time: 10, gift_time: 2, sweep: 2, sweep_vip: 3,
          fight: 402, fight_1: 421, fight_2: 422, fight_3: 423, fight_4: 424, fight_5: 425,
          limit_max_piles: 10, number_limit: {"1_150": 5},
          autopass_open_1: 1, autopass_open_2: 1, autopass_open_3: 1, autopass_open_4: 1, autopass_open_5: 1
        });
      }else{
        var ctc = map.campTrialCurrencyConfig;
        if(ctc.sweep === undefined || ctc.sweep === null) ctc.sweep = 2;
        if(ctc.sweep_vip === undefined || ctc.sweep_vip === null) ctc.sweep_vip = 3;
        if(ctc.time === undefined || ctc.time === null) ctc.time = 10;
        if(ctc.gift_time === undefined || ctc.gift_time === null) ctc.gift_time = 2;
        if(ctc.limit_max_piles === undefined || ctc.limit_max_piles === null) ctc.limit_max_piles = 10;
        for(var ctci=1; ctci<=5; ctci++){
          if(ctc["autopass_open_" + ctci] === undefined) ctc["autopass_open_" + ctci] = 1;
        }
      }
      if(!map.treasureBaseConfig || !map.treasureBaseConfig.base || map.treasureBaseConfig.dis_picture !== "act_mibao_main_bg.jpg" || !map.treasureBaseConfig.base.treasure || !map.treasureBaseConfig.base.treasure.name){
        var tbLim = _buildRangeObj(0, 20, function(){ return 10; });
        Config.addConfig("treasureBaseConfig", {
          base: {
            treasure: {name: "秘宝", desc: "上古秘宝可大幅提升全队战力", bg: "act_mibao_main_bg.jpg", red_id: 0},
            exotic: {name: "奇珍", desc: "山海奇珍蕴含天地灵气", bg: "act_mibao_main_bg.jpg", red_id: 0},
            gem: {name: "灵珠", desc: "五行灵珠激活共鸣加成", bg: "act_mibao_main_bg.jpg", red_id: 0}
          },
          treasure_limit: tbLim,
          exotic_limit: tbLim,
          gem_limit: tbLim,
          dis_picture: "act_mibao_main_bg.jpg",
          dis_desc: "分解多余的秘宝碎片可获得秘宝灵晶，用于秘宝商店兑换",
          show: {treasure: {}, exotic: {}, gem: {}}
        });
      }
      if(!map.shanhaiTreasuryConfig || !map.shanhaiTreasuryConfig.luckdraw_expend){
        Config.addConfig("shanhaiTreasuryConfig", {
          luckdraw_expend: [200000003, 100],
          supply_time: 12,
          treasure_box: {
            "1": {id: 1, cid: 200000003, name: "玄铁宝箱", show: [[200000002, 50000], [201000002, 5]]},
            "2": {id: 2, cid: 200000003, name: "灵玉宝箱", show: [[200000002, 100000], [201000002, 10]]},
            "3": {id: 3, cid: 200000003, name: "鸿蒙宝箱", show: [[200000002, 200000], [201000002, 20]]}
          }
        });
      }
      if(!map.mistMapConfig || !map.mistMapConfig["1"] || !map.mistMapConfig["2"]){
        Config.addConfig("mistMapConfig", _buildRangeObj(1, 5, function(mid){
          return {id: mid, map: mid, name: "迷雾第" + mid + "层", level: 1, pass: 0, link: Math.min(5, mid + 1)};
        }));
      }
      if(!map.kingsMapConfig || !map.kingsMapConfig["1"] || !map.kingsMapConfig["2"]){
        Config.addConfig("kingsMapConfig", _buildRangeObj(1, 5, function(kid){
          return {id: kid, map: kid, name: "王者战域第" + kid + "层", level: 1, pass: 0, link: Math.min(5, kid + 1)};
        }));
      }
      if(!map.mistTaskConfig || !map.mistTaskConfig["1"] || !map.mistTaskConfig["2"] || !map.mistTaskConfig["3"]){
        Config.addConfig("mistTaskConfig", {
          "1": {id: 1, name: "迷雾试炼1", task_type: 1, object_id: 1, type: 1, diff: 1, des: "击败%"},
          "2": {id: 2, name: "迷雾试炼2", task_type: 1, object_id: 2, type: 1, diff: 1, des: "击败%"},
          "3": {id: 3, name: "迷雾试炼3", task_type: 1, object_id: 3, type: 1, diff: 1, des: "击败%"}
        });
      }
      if(!map.mistObjectConfig || !map.mistObjectConfig["1"] || !Array.isArray(map.mistObjectConfig["1"].placeholder)){
        Config.addConfig("mistObjectConfig", {
          "1": {id: 1, type: 1, position: [1, 1], position2: [1, 1], context: "1", direction: 1, placeholder: [0]},
          "2": {id: 2, type: 1, position: [2, 1], position2: [2, 1], context: "1", direction: 1, placeholder: [0]},
          "3": {id: 3, type: 1, position: [3, 1], position2: [3, 1], context: "1", direction: 1, placeholder: [0]}
        });
      }
      if(!map.mistObjectTypeConfig || !map.mistObjectTypeConfig["1"]){
        Config.addConfig("mistObjectTypeConfig", {"1": {id: 1, name: "迷雾守卫"}});
      }
      if(!map.MinecontestNatureConfig || !map.MinecontestNatureConfig["1"]){
        var mcNat = {};
        for(var mni=1; mni<=10; mni++){
          mcNat[String(mni)] = {id: mni, name: "灵泉特性" + mni, award_up: [[200000002, 100]]};
        }
        Config.addConfig("MinecontestNatureConfig", mcNat);
      }
      if(!map.kingsTaskConfig || !map.kingsTaskConfig.task || !map.kingsTaskConfig.task["2"]){
        var ktItems = {
          "1": {id: 1, name: "迷雾试炼1", task_type: 1, object_id: 1, type: 1, diff: 1, des: "击败%"},
          "2": {id: 2, name: "迷雾试炼2", task_type: 1, object_id: 2, type: 1, diff: 1, des: "击败%"},
          "3": {id: 3, name: "迷雾试炼3", task_type: 1, object_id: 3, type: 1, diff: 1, des: "击败%"}
        };
        Config.addConfig("kingsTaskConfig", Object.assign({task: ktItems}, ktItems));
      }
      if(!map.kingsObjectConfig || !map.kingsObjectConfig["1"] || !Array.isArray(map.kingsObjectConfig["1"].placeholder)){
        Config.addConfig("kingsObjectConfig", {
          "1": {id: 1, type: 1, position: [1, 1], position2: [1, 1], context: "1", direction: 1, placeholder: [0]},
          "2": {id: 2, type: 1, position: [2, 1], position2: [2, 1], context: "1", direction: 1, placeholder: [0]},
          "3": {id: 3, type: 1, position: [3, 1], position2: [3, 1], context: "1", direction: 1, placeholder: [0]}
        });
      }
      if(!map.fateHolyConfig) Config.addConfig("fateHolyConfig", {config: {}});
      if(!map.mistConfig){
        Config.addConfig("mistConfig", {
          energy_max: 100, player_name: "洪荒探索者", player_mod: 12010205, player_scale: 1,
          tips_desc: "探索迷雾秘境，驱散迷雾赢取海量灵石与异兽珍宝",
          first_guide: 0, first_picture: "", plot: {},
          limit_dec: {}, energy_cost: {}, con_cost: {}
        });
      }else{
        if(!map.mistConfig.energy_max) map.mistConfig.energy_max = 100;
        if(!map.mistConfig.player_name) map.mistConfig.player_name = "洪荒探索者";
        if(!map.mistConfig.player_mod) map.mistConfig.player_mod = 12010205;
        if(!map.mistConfig.player_scale) map.mistConfig.player_scale = 1;
        if(!map.mistConfig.tips_desc) map.mistConfig.tips_desc = "探索迷雾秘境，驱散迷雾赢取海量灵石与异兽珍宝";
      }
      if(!map.MinecontestConfig || !map.MinecontestConfig.aura_level_max || !Array.isArray(map.MinecontestConfig.ocupy_buy_cost)){
        var _xmBuyCost = [];
        for(var _xbi=0; _xbi<10; _xbi++){ _xmBuyCost.push([200000003, 50]); }
        Config.addConfig("MinecontestConfig", {
          open_day: 1, guild_level: 1, aura_level_max: 3, aura_exp_max: [100, 300, 600],
          mine_num: 1, ocupy_buy: 10, rob_buy: 10,
          ocupy_buy_cost: _xmBuyCost.slice(), rob_buy_cost: _xmBuyCost.slice(),
          map: {gw: 10, gh: 10, cw: 100, ch: 100}
        });
      }
      if(!map.MinecontestBuildingConfig || !map.MinecontestBuildingConfig["1"]){
        var mcBld = {};
        for(var mbi=1; mbi<=15; mbi++){
          mcBld[String(mbi)] = {id: mbi, name: "灵泉主脉" + mbi, coordinates: [2, 2], type: 1};
        }
        Config.addConfig("MinecontestBuildingConfig", mcBld);
      }
      if(!map.bitplaneBaseConfig){
        Config.addConfig("bitplaneBaseConfig", {open_condition: {open_day: 1, guild_level: 1, guild_number: 1}, attack_number: 5});
      }
      var _nwNvelope = {
        award: [[200000003, 200], [200000002, 50000], [201000002, 10]],
        prize: {"1": [5, 10, 20], "10": [10, 20, 30], "50": [20, 30, 50]}
      };
      if(!map.NewWorldmatchesConfig){
        Config.addConfig("NewWorldmatchesConfig", {prepare_time: 30, quiz_time: 90, match: 150, award_rank: {}, nvelope: _nwNvelope});
      } else if(!map.NewWorldmatchesConfig.nvelope || !map.NewWorldmatchesConfig.nvelope.prize){
        map.NewWorldmatchesConfig.nvelope = _nwNvelope;
      }
      if(!map.livePKConfig){
        Config.addConfig("livePKConfig", {battle_library: {couples: [], guard_beast: [], magic_skill_id: []}});
      }
      var ruleBlessDef = {
        "0": {roleicon: ["12010205", "12010205"], fullbodyicon: "12010205", skill: 301101311, effect: ["0", "0"], rank_award: [[200000003, 200]]},
        "1": {roleicon: ["12010805", "12010805"], fullbodyicon: "12010805", skill: 301101411, effect: ["0", "0"], rank_award: [[200000003, 150]]},
        "2": {roleicon: ["12010205", "12010205"], fullbodyicon: "12010205", skill: 301101311, effect: ["0", "0"], rank_award: [[200000003, 100]]}
      };
      if(!map.ruleCurrConfig || !map.ruleCurrConfig.rule_return || !map.ruleCurrConfig.camp_tab){
        Config.addConfig("ruleCurrConfig", {
          exp: {}, cost: [],
          camp_tab: {"0": 0, "1": 1, "2": 2, "3": 3},
          rule_return: [200000003, 100],
          partner_level: 1,
          formula_tag: {"1": ["全部"], "2": ["攻击"], "3": ["防御"]},
          karma_star: 1,
          karma_max: 10,
          karma_attr: {"1001": 500, "1002": 50},
          power_point: {"1": {star: 1}, "2": {star: 2}},
          point_material: {"1": 200000002, "2": 200000002, "3": 200000002, "4": 200000002, "5": 200000002},
          rule_bless: ruleBlessDef,
          bless_dec: "每日膜拜灵脉守护者可领取丰厚灵石与仙玉奖励。"
        });
      }else{
        if(!map.ruleCurrConfig.rule_bless || !map.ruleCurrConfig.rule_bless["0"]) map.ruleCurrConfig.rule_bless = ruleBlessDef;
        if(!map.ruleCurrConfig.bless_dec) map.ruleCurrConfig.bless_dec = "每日膜拜灵脉守护者可领取丰厚灵石与仙玉奖励。";
      }
      ["greeknoticeConfig", "greekpartnerConfig",
       "xiaoxiaolegameConfig", "newGamesConfig"].forEach(function(tbl){
        if(!map[tbl]) Config.addConfig(tbl, {});
      });
      var greekOverviewDef = {
        picture: "bj_3000000",
        prospect: [
          {name: "诸神纪元", text: "诸神飞升纪元开启，全新神域等你探索。", picture: "act_3001301", name_picture: "act_3001301", desc: "诸神飞升纪元开启"},
          {name: "众神殿堂", text: "挑战众神殿堂守卫，赢取神格与丰厚奖励。", picture: "act_3001301", name_picture: "act_3001301", desc: "众神殿堂探索"},
          {name: "神装觉醒", text: "解锁上古神装并觉醒神技，大幅提升战力。", picture: "act_3001301", name_picture: "act_3001301", desc: "神装觉醒进阶"}
        ],
        award: {
          "1": [[200000003, 100]],
          "2": [[200000003, 200]],
          "3": [[200000003, 300]]
        }
      };
      ["GreecepromoteCurrencyConfig", "AbysspromoteCurrencyConfig"].forEach(function(gpk){
        if(!map[gpk] || !map[gpk].promote_overview){
          var gpObj = map[gpk] || {};
          gpObj.promote_overview = greekOverviewDef;
          Config.addConfig(gpk, gpObj);
        }
      });
      if(!map.godEquipLevelConfig || !map.godEquipLevelConfig["0"]){
        var geLvDef = {};
        for(var gel = 0; gel <= 20; gel++){
          geLvDef[String(gel)] = {
            id: gel, level: gel, coef: Number((gel * 0.1).toFixed(2)),
            expend: [[200000002, (gel + 1) * 1000]],
            attribute: {"1001": gel * 500, "1002": gel * 50}
          };
        }
        Config.addConfig("godEquipLevelConfig", geLvDef);
      }
      var geBases = [
        {prefix: "5001", suffix: "01", name: "雷霆神矛", action: "12010205", skill: 301101311},
        {prefix: "5002", suffix: "01", name: "智慧神盾", action: "12010805", skill: 301101411}
      ];
      if(!map.godEquipConfig || !Object.keys(map.godEquipConfig).length){
        var geStarDef = {};
        geBases.forEach(function(gb){
          for(var gs = 1; gs <= 5; gs++){
            var gid = Number(gb.prefix + (gs < 10 ? "0" : "") + gs + gb.suffix);
            geStarDef[String(gid)] = {
              id: gid, name: gb.name, action: gb.action, star: gs, quality: 6,
              god1_skill_c: gb.skill, expend: [[200000002, gs * 5000]],
              attribute: {"1001": gs * 2000, "1002": gs * 200, "1003": gs * 100}
            };
          }
        });
        Config.addConfig("godEquipConfig", geStarDef);
      }
      if(map.equipmentConfig){
        geBases.forEach(function(gb){
          for(var gs = 1; gs <= 5; gs++){
            var gid = Number(gb.prefix + (gs < 10 ? "0" : "") + gs + gb.suffix);
            var existingEq = map.equipmentConfig[String(gid)];
            if(!existingEq){
              map.equipmentConfig[String(gid)] = {
                id: gid, name: gb.name, icon: "300000001", quality: 6, star: gs, category: 5,
                attribute: {"1001": gs * 2000, "1002": gs * 200, "1003": gs * 100}
              };
            } else if(existingEq.star === undefined){
              existingEq.star = gs;
            }
          }
        });
      }
      if(!map.templeConfig || !map.templeConfig["1"]){
        Config.addConfig("templeConfig", _buildRangeObj(1, 30, function(tlv){
          return {id: tlv, num_layers: "第" + tlv + "层", name: "太初神殿", fight: 100000 * tlv, reward: [[200000002, 50000]], award: [[200000002, 50000]]};
        }));
      }
      if(!map.devilWayConfig || map.devilWayConfig.challenge_free === undefined){
        Config.addConfig("devilWayConfig", {
          boss: _buildRangeObj(1, 10, function(bid){
            return {id: bid, name: "魔尊", picture: "boss_1.png", reward: [200000002, 200000003], produce: [200000002, 200000003], open_day: [1,2,3,4,5,6,7], fight_id: 406, role_image: 12010101, role_head: 1};
          }),
          challenge_free: 3,
          challenge_pay: [[200000003, 50]]
        });
      }
      if(!map.divelWayFightConfig || !map.divelWayFightConfig["101"] || !map.divelWayFightConfig["101"].skill_id){
        var dwfMap = _buildRangeObj(1, 10, function(fid){
          return {id: fid, first_id: 1, name: "魔尊分身" + fid, fight: 500000 * fid, fight_id: 401010001, skill_id: [300101411], first_reward: [[200000002, 50000]], win_reward: [[200000002, 30000]]};
        });
        [1, 2, 3].forEach(function(bi){
          for(var si = 1; si <= 10; si++){
            var fk = String(bi * 100 + si);
            dwfMap[fk] = {id: bi * 100 + si, first_id: bi, name: "魔尊第" + si + "关", fight: 500000 * si, fight_id: 401010001, skill_id: [300101411], first_reward: [[200000002, 50000]], win_reward: [[200000002, 30000]]};
          }
        });
        Config.addConfig("divelWayFightConfig", dwfMap);
      }
      if(!map.divelEndlessConfig || !map.divelEndlessConfig.config || !map.divelEndlessConfig.config.free || !map.divelEndlessConfig.level || ((map.divelEndlessConfig.level["1"] || map.divelEndlessConfig.level["1000"] || {}).skill_id === undefined)){
        var deMap = _buildRangeObj(1, 10, function(eid){
          return {boss_id: eid, endless_cost: [200000003, 50], reward: [[200000002, 50000]]};
        });
        deMap.config = {item: [[200000003, 50]], free: 3, rank_tip: "无尽挑战排行奖励说明"};
        deMap.level = _buildRangeObj(1, 30, function(dlv){
          return {id: dlv, fight: 200000 * dlv, fight_id: 401010001, skill_id: 300000101, name: "无尽第" + dlv + "重"};
        });
        deMap.award = _buildRangeObj(1, 30, function(dlv){
          return {
            "1": {cid: 1, hurt: 10000, award: [[200000002, 20000 * dlv]], award_fly: [[200000002, 20000 * dlv]]},
            "2": {cid: 2, hurt: 50000, award: [[200000003, 50]], award_fly: [[200000003, 50]]}
          };
        });
        deMap.rank = {
          "1": {id: 1, ranking: [1, 1], reward: [[200000003, 200]]},
          "2": {id: 2, ranking: [2, 10], reward: [[200000003, 100]]}
        };
        Config.addConfig("divelEndlessConfig", deMap);
      }
      var promoteLaunchDef = {"1001": {id: 1001, picture: "bj_3000000", effect: [], effect_into: ""}};
      var promoteOverviewDef = {
        "1001": {
          id: 1001, picture: "bj_3000000",
          prospect: [
            {effect: "", picture: "act_3001301", name_picture: "act_3001301"},
            {effect: "", picture: "act_3001301", name_picture: "act_3001301"},
            {effect: "", picture: "act_3001301", name_picture: "act_3001301"},
            {effect: "", picture: "act_3001301", name_picture: "act_3001301"},
            {effect: "", picture: "act_3001301", name_picture: "act_3001301"},
            {effect: "", picture: "act_3001301", name_picture: "act_3001301"},
            {effect: "", picture: "act_3001301", name_picture: "act_3001301"},
            {effect: "", picture: "act_3001301", name_picture: "act_3001301"}
          ]
        }
      };
      var promoteForceDef = {
        prep_phase: "当前处于飞升势力准备阶段",
        prequel: "请选择您的飞升阵营势力",
        promote_dec_ai: {title: "飞升势力说明", message: "系统将在报名结束后根据宗族与个人选择分配飞升势力。"},
        dec: {
          "0": "未选择势力",
          "1": "九霄神域：汇聚仙界精英，共征鸿蒙。",
          "2": "玄冥魔域：以战养战，所向披靡。",
          "3": "太虚灵境：洞察天机，奇谋制胜。",
          "4": "洪荒古族：血脉觉醒，万兽臣服。"
        }
      };
      var promoteDestinyDef = {dec: "听天由命随机分配飞升势力并领取奖励", award: [[200000003, 100]]};
      if(!map.promoteCurrencyConfig){
        var promoteDef = {number_chall: 5, promote_launch: promoteLaunchDef, promote_overview: promoteOverviewDef, promote_force: promoteForceDef, destiny: promoteDestinyDef};
        for(var pli=1; pli<=10; pli++){
          promoteDef["limit_" + pli] = {limit: 1, lv: 1};
        }
        Config.addConfig("promoteCurrencyConfig", promoteDef);
      }else{
        if(!map.promoteCurrencyConfig.promote_launch) map.promoteCurrencyConfig.promote_launch = promoteLaunchDef;
        if(!map.promoteCurrencyConfig.promote_overview || !map.promoteCurrencyConfig.promote_overview["1001"]) map.promoteCurrencyConfig.promote_overview = promoteOverviewDef;
        if(!map.promoteCurrencyConfig.promote_force){
          map.promoteCurrencyConfig.promote_force = promoteForceDef;
        }else{
          if(!map.promoteCurrencyConfig.promote_force.prep_phase) map.promoteCurrencyConfig.promote_force.prep_phase = promoteForceDef.prep_phase;
          if(!map.promoteCurrencyConfig.promote_force.prequel) map.promoteCurrencyConfig.promote_force.prequel = promoteForceDef.prequel;
          if(!map.promoteCurrencyConfig.promote_force.promote_dec_ai) map.promoteCurrencyConfig.promote_force.promote_dec_ai = promoteForceDef.promote_dec_ai;
          if(!map.promoteCurrencyConfig.promote_force.dec) map.promoteCurrencyConfig.promote_force.dec = promoteForceDef.dec;
        }
        if(!map.promoteCurrencyConfig.destiny) map.promoteCurrencyConfig.destiny = promoteDestinyDef;
      }
      if(!map.BattleTestConfig || !map.BattleTestConfig.vip_time){
        Config.addConfig("BattleTestConfig", {
          couples: [], array: {star: 1}, guard_beast: [], magic_skill_id: [],
          vip_time: {"0_99": 10}
        });
      }
      if(!map.greekNormalConfig || !map.greekNormalConfig.scene || !map.greekNormalConfig.first || !map.greekNormalConfig.first["0"]){
        Config.addConfig("greekNormalConfig", {
          scene: {
            "0": {show_effect: "ui_eff_1"}, "1": {show_effect: "ui_eff_1"},
            "2": {show_effect: "ui_eff_1"}, "3": {show_effect: "ui_eff_1"}
          },
          first: {
            "0": {
              picture: "home1.jpg",
              news: {
                "0": {award: [[200000002, 5000]], desc: "众神殿初章奖励"},
                "1": {award: [[200000003, 50]], desc: "神格觉醒奖励"}
              }
            }
          }
        });
      }
      if(!map.godGamePvpConfig || !map.godGamePvpConfig.game_1 || !map.godGamePvpConfig.game_1.challenge_time || typeof map.godGamePvpConfig.game_1.challenge_time !== "object"){
        Config.addConfig("godGamePvpConfig", {
          game_1: {
            challenge_time: {
              free: 5,
              buy_time: {"1": [200000003, 50], "2": [200000003, 100], "3": [200000003, 150]}
            }
          }
        });
      }
      if(!map.godTempleConfig || !map.godTempleConfig.chapter || !map.godTempleConfig.max_point){
        Config.addConfig("godTempleConfig", {
          max_point: [10, 10],
          bg: "greek_bg",
          bg_initial: [0, 0],
          chapter: {
            "1": {
              name: "序章神殿",
              message: "探索诸神遗迹，通关赢取神赐奖励",
              picture: "",
              game: {"1": {name: "神殿入口", message: "击败神殿守卫开启探索", set: {}}}
            }
          }
        });
      }
      if(!map.tofightConfig || !map.tofightConfig.props || !map.tofightConfig.task || !map.tofightConfig.reward){
        var tfTask = {
          "1": {num: 5, award: [[200000002, 5000]], effect: ""},
          "2": {num: 10, award: [[200000002, 10000]], effect: ""},
          "3": {num: 20, award: [[200000002, 20000]], effect: ""}
        };
        var tfReward = {
          "1": {reward: [[200000003, 200]]},
          "2": {reward: [[200000003, 100]]},
          "3": {reward: [[200000002, 50000]]},
          "1_10": {reward: [[200000002, 20000]]}
        };
        Config.addConfig("tofightConfig", {
          props: [200000003, 100], skip: 10, open_DLC: 1, open_DLC_new: 1,
          calculation: [7, "22:00:00"],
          open_week: [1, 2, 3, 4, 5, 6, 7],
          reward: tfReward,
          reward_fs1001: tfReward,
          task: tfTask, task_fs1001: tfTask
        });
      }
      var _gwRankRows = [
        [1, 1, [[200000003, 500], [200000002, 100000]]],
        [2, 3, [[200000003, 300], [200000002, 60000]]],
        [4, 10, [[200000003, 150], [200000002, 30000]]]
      ];
      if(!map.guildWarCurConfig){
        Config.addConfig("guildWarCurConfig", {});
      }
      var _gwc = map.guildWarCurConfig;
      if(_gwc.days_spe === undefined) _gwc.days_spe = 7;
      if(_gwc.explain === undefined) _gwc.explain = 2;
      if(_gwc.explain_p === undefined) _gwc.explain_p = 2;
      if(_gwc.lord_point === undefined) _gwc.lord_point = 500;
      if(_gwc.arena_award_win_point === undefined) _gwc.arena_award_win_point = 100;
      if(_gwc.arena_award_lose_point === undefined) _gwc.arena_award_lose_point = 50;
      if(!Array.isArray(_gwc.arena_award_win)) _gwc.arena_award_win = [[200000003, 100], [200000002, 20000]];
      if(!Array.isArray(_gwc.arena_award_lose)) _gwc.arena_award_lose = [[200000002, 10000]];
      if(_gwc.recover_item === undefined) _gwc.recover_item = 201000002;
      if(!Array.isArray(_gwc.recover_item_cost) || !_gwc.recover_item_cost.length) _gwc.recover_item_cost = [1, 1, 2, 2, 3];
      if(_gwc.recover_buy_max === undefined) _gwc.recover_buy_max = 5;
      if(_gwc.energy_icon === undefined) _gwc.energy_icon = 200000003;
      if(_gwc.energy_item === undefined) _gwc.energy_item = 203000002;
      if(!Array.isArray(_gwc.energy_item_cost) || !_gwc.energy_item_cost.length) _gwc.energy_item_cost = [1, 1, 2, 2, 3];
      if(_gwc.energy_item_grow === undefined) _gwc.energy_item_grow = 20;
      if(_gwc.energy_max === undefined) _gwc.energy_max = 100;
      if(_gwc.energy_buy_max === undefined) _gwc.energy_buy_max = 10;
      if(_gwc.team_life === undefined) _gwc.team_life = 3;
      if(!_gwc.buff_dec) _gwc.buff_dec = "占领仙脉可激活宗族仙脉共鸣增益，大幅提升全队战力。";
      if(_gwc.kill_limit === undefined) _gwc.kill_limit = 10;
      ["explore_rank","explore_rank_new","explore_rank_guild","explore_rank_guild_new","explore_rank_guild_master","explore_rank_guild_master_new"].forEach(function(rk){
        if(!Array.isArray(_gwc[rk])) _gwc[rk] = _gwRankRows;
      });
      if(!map.guildWarConfig){
        Config.addConfig("guildWarConfig", {});
      }
      var _gw = map.guildWarConfig;
      var gwSched = {
        "3": {time: [7, "23:59:59"]}, "5": {time: [7, "23:59:59"]}, "7": {time: [7, "23:59:59"]},
        "101": {time: [7, "23:59:59"]}, "103": {time: [7, "23:59:59"]},
        "105": {time: [7, "23:59:59"]}, "107": {time: [7, "23:59:59"]}
      };
      ["signupFirst", "signup", "signupFirst_new", "signup_new"].forEach(function(sk){
        if(!_gw[sk] || typeof _gw[sk] !== "object") _gw[sk] = gwSched;
      });
      _gw.explore = _gw.explore || {};
      for(var gex = 1; gex <= 19; gex++){
        var gexK = String(gex);
        if(!_gw.explore[gexK]){
          _gw.explore[gexK] = {id: gex, name: "灵脉" + gex + "区", des: "探索灵脉" + gex + "区可获得丰厚宗族秘宝与积分", pic: "vein_block_" + (((gex - 1) % 3) + 1), dis_0: 1, dis_1: 1, dis_2: 1, dis_3: 1};
        } else {
          if(!_gw.explore[gexK].des) _gw.explore[gexK].des = "探索灵脉" + gex + "区可获得丰厚宗族秘宝与积分";
          if(!_gw.explore[gexK].pic) _gw.explore[gexK].pic = "vein_block_" + (((gex - 1) % 3) + 1);
          if(_gw.explore[gexK].dis_0 === undefined) _gw.explore[gexK].dis_0 = 1;
          if(_gw.explore[gexK].dis_1 === undefined) _gw.explore[gexK].dis_1 = 1;
          if(_gw.explore[gexK].dis_2 === undefined) _gw.explore[gexK].dis_2 = 1;
          if(_gw.explore[gexK].dis_3 === undefined) _gw.explore[gexK].dis_3 = 1;
        }
      }
      var _gwChestDef = {
        "1": {name: "初探宝箱", name2: "初探宝箱", desc: "探索灵脉获得", icon: "202000001", time: 300, award_num: 2, point: 100, award: [[200000002, 2000]], award_rand: [[200000002, 2000], [201000002, 5]]},
        "2": {name: "深探宝箱", name2: "深探宝箱", desc: "深入灵脉获得", icon: "202000001", time: 600, award_num: 2, point: 200, award: [[200000003, 50]], award_rand: [[200000003, 50], [205000300, 5]]}
      };
      ["exploreChest", "exploreChest_new"].forEach(function(ck){
        _gw[ck] = _gw[ck] || {};
        ["1", "2"].forEach(function(cid){
          var cRow = _gw[ck][cid];
          var dRow = _gwChestDef[cid];
          if(!cRow){
            _gw[ck][cid] = Object.assign({}, dRow);
          } else {
            Object.keys(dRow).forEach(function(fk){
              if(cRow[fk] === undefined) cRow[fk] = dRow[fk];
            });
          }
        });
      });
      var _gwLordDef = {
        id: 1, name: "宗族守护", action_id: 12010205,
        award_rand: [[200000003, 100], [200000002, 50000]],
        award_last_hit: [[200000003, 200]]
      };
      ["lord", "lord_new"].forEach(function(lk){
        _gw[lk] = _gw[lk] || {};
        if(!_gw[lk]["1"]){
          _gw[lk]["1"] = Object.assign({}, _gwLordDef);
        } else {
          Object.keys(_gwLordDef).forEach(function(fk){
            if(_gw[lk]["1"][fk] === undefined) _gw[lk]["1"][fk] = _gwLordDef[fk];
          });
        }
      });
      var _hwRankReward = {
        "1": [[200000003, 1000], [200000002, 200000]],
        "2-3": [[200000003, 600], [200000002, 120000]],
        "4-10": [[200000003, 300], [200000002, 80000]],
        "11-100": [[200000003, 150], [200000002, 50000]]
      };
      if(!map.huiwuConfig || !map.huiwuConfig.time || !map.huiwuConfig.time["1"] || !map.huiwuConfig.time["1"].pre || !map.huiwuConfig.time["1"].sign || !map.huiwuConfig.guess_reward){
        var hwTimeRow = {sign: [1, "08:00:00"], pre_fight: [6, "20:00:00"], pre: [7, "20:00:00"], final_pre: [7, "20:00:00"]};
        Config.addConfig("huiwuConfig", {
          open_day: 1,
          time: {
            "1": hwTimeRow,
            "3600": hwTimeRow
          },
          guess_reward: {
            win: [[200000002, 50000], [200000003, 50]],
            lose: [[200000002, 20000]]
          },
          rank_reward: _hwRankReward
        });
      } else if(!map.huiwuConfig.rank_reward){
        map.huiwuConfig.rank_reward = _hwRankReward;
      }
      if(!map.PantheonCurConfig || !map.PantheonCurConfig.effect || !map.PantheonCurConfig.building || !map.PantheonCurConfig.building_up){
        Config.addConfig("PantheonCurConfig", {
          battle_library: {couples: [], guard_beast: [], magic_skill_id: []},
          map: {gw: 10, gh: 10, cw: 100, ch: 100},
          effect: "500000060",
          effect_1: "500000060",
          building_up: "500000060",
          cost: [[200000003, 50]],
          building: {
            "1": {id: 1, name: "猛士神殿", effect: "500000060"},
            "2": {id: 2, name: "刺客神殿", effect: "500000060"},
            "3": {id: 3, name: "法师神殿", effect: "500000060"},
            "4": {id: 4, name: "游侠神殿", effect: "500000060"},
            "5": {id: 5, name: "辅助神殿", effect: "500000060"}
          }
        });
      }
      if(!map.PantheonConfig || !map.PantheonConfig.customs || !map.PantheonConfig.prayer || !map.PantheonConfig.prayer["3"] || !map.PantheonConfig.temple || !map.PantheonConfig.temple["101"] || !map.PantheonConfig.temple["101"].skill_buff){
        var _pTemple = {};
        for(var pt = 1; pt <= 5; pt++){
          for(var pl = 1; pl <= 10; pl++){
            var pk = String(pt * 100 + pl);
            _pTemple[pk] = {
              id: Number(pk), type: pt, level: pl,
              attribute: {"1001": pl * 500, "1002": pl * 50},
              cost: [[200000002, pl * 1000]],
              skill_buff: 301101311,
              dec: "提升对应职业全体异兽属性"
            };
          }
        }
        Config.addConfig("PantheonConfig", {
          customs: {
            "1": {id: 1, location: [200, 200], name: "神域初殿"},
            "2": {id: 2, location: [400, 300], name: "神域二殿"}
          },
          prayer: {
            "1": {exp: 100, attribute: {"1001": 0.05}, special_buff: 10, special_buff2: 10},
            "2": {exp: 200, attribute: {"1001": 0.10}, special_buff: 20, special_buff2: 20},
            "3": {exp: 0, attribute: {"1001": 0.15}, special_buff: 30, special_buff2: 30}
          },
          temple: _pTemple,
          supply: {
            "1": {id: 1, name: "通关1次万神殿", num: 1, award: [[200000002, 10000]]},
            "2": {id: 2, name: "通关2次万神殿", num: 2, award: [[200000003, 50]]},
            "3": {id: 3, name: "通关3次万神殿", num: 3, award: [[200000003, 100]]}
          },
          contribute: {
            "1": {id: 1, name: "神殿祈福1次", num: 1, award: [[200000002, 10000]]},
            "2": {id: 2, name: "神殿祈福2次", num: 2, award: [[200000003, 50]]},
            "3": {id: 3, name: "神殿祈福3次", num: 3, award: [[200000003, 100]]}
          }
        });
      }
      if(!map.FlyArena || !map.FlyArena.config || !map.FlyArena.config.explain || !map.FlyArena.step1 || !map.FlyArena.step1.ticket || !map.FlyArena.step1_rank || !map.FlyArena.step2_final || !map.FlyArena.step2_final["1"] || !map.FlyArena.step2_final["1"].reward || !map.FlyArena.privilege || !map.FlyArena.privilege["1"] || !map.FlyArena.privilege["1"].diamond || !map.FlyArena.config.main_tips){
        Config.addConfig("FlyArena", {
          config: {
            fight_time: [0, 86400], ticket: [200000002, 100], open_lv: 1, task_reddot: [],
            rank_tips: "九界争锋", name_1: "初阶", name_2: "二阶", name_1_stop: "已休战",
            fight_tips: "激斗中", fight_tips_stop: "未开战",
            main_tips: {"0": "未开启", "1": "第一阶段", "2": "第二阶段", "3": "决赛阶段", "4": "已结束"},
            explain: []
          },
          reward_desc: "九界飞升奖励说明",
          task_reddot: [],
          ticket: [200000002, 100],
          privilege: {
            "1": {id: 1, name: "灵石礼包", diamond: [200000002, 1000], num: 5, cost: 0, reward: [200000002, 1000], show: "", guess_reward: [[200000002, 1000]]},
            "2": {id: 2, name: "仙玉礼包", diamond: [200000003, 50], num: 5, cost: 0, reward: [200000003, 50], show: "", guess_reward: [[200000003, 50]]}
          },
          step1: {
            ticket: [200000002, 100], ticket_lose: 3, max: 5,
            streak_desc: "连胜可获得额外积分加成", record_tips: "赛季战绩统计",
            final_tips: "冲刺九界巅峰", none_tips: "暂无修士",
            reward_desc: "九界初赛排行奖励", explain: []
          },
          step2: {
            reward_desc: "九界巅峰排行奖励", explain: [],
            power_max: 20, power: 10, record_tips: "九界巅峰战绩", debuff: [], fight_eff: ""
          },
          step1_rank: {
            "1": {
              "1": {id: 1, name: "第1名", rank_name: "青铜一阶", unlock: 1, rank_point: 0, award_daily: [[200000002, 500], [200000003, 50]], award_rank: [[200000002, 1000]], award_end: [[200000002, 1000]]},
              "2": {id: 2, name: "第2-3名", rank_name: "青铜二阶", unlock: 1, rank_point: 100, award_daily: [[200000002, 300], [200000003, 30]], award_rank: [[200000002, 500]], award_end: [[200000002, 500]]}
            },
            "2": {
              "1": {id: 3, name: "第4-10名", rank_name: "白银一阶", unlock: 1, rank_point: 200, award_daily: [[200000002, 200], [200000003, 20]], award_rank: [[200000002, 300]], award_end: [[200000002, 300]]}
            }
          },
          step2_final: {
            "1": {id: 1, name: "第1名", award_end: [[200000002, 2000]], reward: [200000002, 1000], guess_reward: [[200000002, 1000]], show: ""},
            "2": {id: 2, name: "第2-3名", award_end: [[200000002, 1000]], reward: [200000002, 500], guess_reward: [[200000002, 500]], show: ""}
          },
          task: {"1": {id: 1, name: "参与九界飞升", award: [[200000002, 100]]}},
          gift: {"1": {id: 1, name: "飞升礼包", cost: [[200000002, 100]], award: [[200000003, 50]]}},
          fame: {"1": {id: 1, name: "初入九界", fame: 100, award: [[200000002, 100]]}}
        });
      }
      if(!map.AllWorldsConfig){
        Config.addConfig("AllWorldsConfig", {
          login: {dec: "万界激斗已开启{0}", picture: "", effect: "", effect_2: "", jump: "WANJIE_TASK_WINDOW"}
        });
      }else if(!map.AllWorldsConfig.login){
        map.AllWorldsConfig.login = {dec: "万界激斗已开启{0}", picture: "", effect: "", effect_2: "", jump: "WANJIE_TASK_WINDOW"};
      }
      if(!map.chatConfig) Config.addConfig("chatConfig", {});
      if(!map.chatConfig["1"]){
        map.chatConfig["1"] = {id: 1, message_type: 6, content: "{1}在万界激斗中击败了{2}，获得了{3}积分"};
      }
      if(!map.fiercepkConfig || !map.fiercepkConfig.config || !map.fiercepkConfig.config.match_up || !map.fiercepkConfig.config.jidou_tips || !map.fiercepkConfig.buff || !map.fiercepkConfig.buff["1"] || map.fiercepkConfig.buff["1"].buff === undefined || !map.fiercepkConfig.exchange_item || !map.fiercepkConfig.taskpro || !map.fiercepkConfig.wjtask || !map.fiercepkConfig.exchange){
        Config.addConfig("fiercepkConfig", {
          config: {
            regCondition1: 1,
            dare_con: [200000002, 100],
            match_up: 10,
            chee_con: 100,
            jidou_tips: {"0": 1},
            channel_open: [],
            exchange_item: 200000002,
            skill_ded: 100,
            skill_exgian: [],
            score: 0
          },
          buff: {
            "1": {id: 1, buff_id: 1, buff: 10, name: "战意", dec: "基础属性+10%"},
            "2": {id: 2, buff_id: 2, buff: 20, con: [200000002, 50], name: "骁勇", dec: "基础属性+20%"},
            "3": {id: 3, buff_id: 3, buff: 30, con: [200000003, 10], name: "无双", dec: "基础属性+30%"}
          },
          debuff: {"1": {id: 1, buff_id: 1, name: "疲惫", dec: "防御降低5%", des: "防御降低5%"}},
          cheer: {"1": {id: 1, cheerNum: 10, cheerBuff: 10}},
          exchange_item: {"1": {id: 1, item: [200000002, 100], cost: [200000003, 10]}},
          exchange: {"1": {id: 1, award: [[200000002, 10000]], cost: [[200000003, 10]], limit: 5, limitType: 1}},
          jdgift: {"1": {id: 1, rechargeId: 1}},
          rank: {
            "1": {"1": {id: 1, ranking: [1, 10], reward: [[200000003, 200]]}},
            "2": {"1": {id: 1, ranking: [1, 10], reward: [[200000002, 20000]]}}
          },
          rankup: {"1": {id: 1, clan_rank: [1, 10], rankNum: [1, 10], rankUp: [[200000003, 100]]}},
          taskpro: {"1": {id: 1, reward: [[200000002, 1000]]}, "2": {id: 2, reward: [[200000003, 50]]}},
          wjtask: {
            "1": {id: 1, taskName: "参与1次万界激斗", taskNum: 1, taskReward: [[200000002, 1000]], teskPro: 10},
            "2": {id: 2, taskName: "完成1次万界助威", taskNum: 1, taskReward: [[200000002, 2000]], teskPro: 10},
            "3": {id: 3, taskName: "获得1场万界胜利", taskNum: 1, taskReward: [[200000003, 50]], teskPro: 10}
          }
        });
      }
      if(!map.tournamentConfig || !map.tournamentConfig.config || !map.tournamentConfig.config.fight_id || !map.tournamentConfig.dan || !map.tournamentConfig.dan["6"] || !map.tournamentConfig.zone || !map.tournamentConfig.zone["1"] || !map.tournamentConfig.zone["1"].id || !map.tournamentConfig.config.dec_2 || !map.tournamentConfig.shop || !map.tournamentConfig.shop["1"] || !Array.isArray(map.tournamentConfig.shop["1"].item && map.tournamentConfig.shop["1"].item[0])){
        Config.addConfig("tournamentConfig", {
          config: {
            fight_id: 468016806,
            fight_id_1: 468016807,
            shop_item: 200000003,
            dan_show: [1, 2, 3, 4, 5, 6],
            icon: "1",
            nvelope_award: [[200000002, 100]],
            picture_1: "",
            picture_2: "",
            picture_4: "",
            picture_6: "",
            dec_1: "巅峰仙道会",
            dec_2: "跨服巅峰对决",
            advance_award: [[200000002, 500]],
            refresh_cost: [[200000002, 50]]
          },
          zone: {
            "1": {id: 1, dec: "天界战区"},
            "2": {id: 2, dec: "九天战区"},
            "3": {id: 3, dec: "四海战区"},
            "4": {id: 4, dec: "八荒战区"}
          },
          dan: {
            "1": {id: 1, name: "初入仙途", icon: "1"},
            "2": {id: 2, name: "小有所成", icon: "2"},
            "3": {id: 3, name: "登峰造极", icon: "3"},
            "4": {id: 4, name: "大道至简", icon: "4"},
            "5": {id: 5, name: "天人合一", icon: "5"},
            "6": {id: 6, name: "仙尊无双", icon: "6"}
          },
          task: {"1": {id: 1, name: "参与1场仙道会", award: [[200000002, 100]]}},
          nvelope: {"1": {id: 1, award: [[200000002, 100]]}},
          shop: {"1": {id: 1, item: [[200000002, 100]], cost: [[200000003, 10]], limit: 10}}
        });
      }
      var _kwTeamIdsByDiv = {
        1: [54],
        2: [54],
        3: [55, 56],
        4: [55, 56],
        5: [57, 58, 59],
        6: [57, 58, 59]
      };
      var kwDiv = function(d){
        var tids = _kwTeamIdsByDiv[d] || [54];
        var stg2 = {};
        tids.forEach(function(tid){ stg2[String(tid)] = 5; });
        return {
          stage_1: {free_time: 5, pay_time: 5, team_id: tids.slice(), team: {"0": 5, "1000": 5}},
          stage_2: stg2,
          reward: {guess_award: [[200000002, 100], [200000003, 20]]}
        };
      };
      if(!map.kingwarConfig){
        Config.addConfig("kingwarConfig", {});
      }
      var _kw = map.kingwarConfig;
      for(var kdi = 1; kdi <= 6; kdi++){
        var dKey = "division" + kdi;
        var dDef = kwDiv(kdi);
        if(!_kw[dKey] || typeof _kw[dKey] !== "object"){
          _kw[dKey] = dDef;
        } else {
          var divObj = _kw[dKey];
          if(!divObj.stage_1 || typeof divObj.stage_1 !== "object"){
            divObj.stage_1 = dDef.stage_1;
          } else {
            if(divObj.stage_1.free_time === undefined) divObj.stage_1.free_time = 5;
            if(divObj.stage_1.pay_time === undefined) divObj.stage_1.pay_time = 5;
            if(!Array.isArray(divObj.stage_1.team_id) || !divObj.stage_1.team_id.length) divObj.stage_1.team_id = dDef.stage_1.team_id;
            if(!divObj.stage_1.team || Array.isArray(divObj.stage_1.team)) divObj.stage_1.team = {"0": 5, "1000": 5};
          }
          if(!divObj.stage_2 || typeof divObj.stage_2 !== "object" || Array.isArray(divObj.stage_2)){
            divObj.stage_2 = dDef.stage_2;
          }
          if(!divObj.reward) divObj.reward = dDef.reward;
        }
      }
      if(!_kw.show_title){
        _kw.show_title = {
          "1": {id: 1, name: "封王至尊"},
          "2": {id: 2, name: "无双亚军"},
          "3": {id: 3, name: "凌云季军"}
        };
      }
      if(!_kw.stage_1 || _kw.stage_1.free_time === undefined || Array.isArray(_kw.stage_1.team)){
        _kw.stage_1 = {free_time: 5, pay_time: 5, team_id: [54], team: {"0": 5, "1000": 5}};
      }
      if(!_kw.tips_point || typeof _kw.tips_point !== "object"){
        _kw.tips_point = {"1": {point: [0, 10000], tips: "封王竞猜说明"}};
      }
      if(!map.kingRewardConfig || !map.kingRewardConfig["1"]){
        Config.addConfig("kingRewardConfig", {
          "1": {id: 1, name: "第1名", award: [[200000002, 1000]]},
          "2": {id: 2, name: "第2-3名", award: [[200000002, 500]]}
        });
      }
      if(!map.MagicWeaponCollectionConfig || !map.MagicWeaponCollectionConfig.attribute){
        Config.addConfig("MagicWeaponCollectionConfig", {
          attribute: {"0": {"1001": 500, "1002": 50}}
        });
      }
      if(!map.godRankTitleConfig || !map.godRankTitleConfig["10"] || !map.godRankTitleConfig["0"] || map.godRankTitleConfig["1"].prestige === undefined){
        Config.addConfig("godRankTitleConfig", _buildRangeObj(0, 10, function(gid){
          return {
            id: gid, level: gid, step: gid || 1, pic: String(Math.max(1, gid)),
            name: (gid || 1) + "阶神将",
            prestige: gid < 10 ? (gid + 1) * 100 : 0,
            attribute: {"1001": (gid + 1) * 500, "1002": (gid + 1) * 50, "2227": (gid + 1) * 10}
          };
        }));
      }
      if(!map.godbattlefieldConfig || !map.godbattlefieldConfig.stronghold || !map.godbattlefieldConfig.endlessBattle_stagelist || !map.godbattlefieldConfig.map || typeof map.godbattlefieldConfig.map !== "object" || !map.godbattlefieldConfig.name_salary){
        var fsNameSal = {}, fsItemSal = {};
        for(var fsi=1; fsi<=10; fsi++){
          fsNameSal[String(fsi)] = ["神将PVE加成", "神将PVP加成"];
          fsItemSal[String(fsi)] = [200000002, fsi * 5000];
        }
        Config.addConfig("godbattlefieldConfig", {
          area_city_num: 10,
          area_set: {"1": {id: 1, name: "东荒战场"}},
          basis_stronghold: {"1": {id: 1, name: "主城"}},
          endlessBattle_daily: {
            "101": [[200000002, 5000]],
            "102": [[200000002, 10000]],
            "103": [[200000002, 20000]]
          },
          endlessBattle_first: {
            "101": {rewards_wave_5: [[200000002, 5000]], rewards_wave_10: [[200000003, 100]]},
            "102": {rewards_wave_5: [[200000002, 10000]], rewards_wave_10: [[200000003, 150]]},
            "103": {rewards_wave_5: [[200000002, 20000]], rewards_wave_10: [[200000003, 200]]}
          },
          endlessBattle_stagelist: [101, 102, 103],
          endlessBattle_tips: "封神台试炼",
          endurance: 10,
          game_time: [0, 86400],
          harvest_ceiling: 100,
          hp: 100,
          map: {gw: 10, gh: 10, cw: 100, ch: 100},
          red_time: 60,
          prestige: 200000002,
          fsq_max: 10,
          stronghold: {"1": {id: 1, img_name: "1", name: "灵城", unlock_fight: 1}},
          title: {"1": "1"},
          name_salary: fsNameSal,
          item_salary: fsItemSal,
          tip_salary: {"1": "晋升神将阶位即可每日领取丰厚俸禄"},
          pve_effect_des: {"1": "封神PVE攻击加成+"},
          pvp_effect_des: {"1": "封神PVP攻击加成+"},
          pve_effect: {"1": [0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5]},
          pvp_effect: {"1": [0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5]}
        });
      }else{
        var _gbf = map.godbattlefieldConfig;
        if(!_gbf.tip_salary) _gbf.tip_salary = {"1": "晋升神将阶位即可每日领取丰厚俸禄"};
        if(!_gbf.item_salary){
          var _fsItemSal = {};
          for(var _fsi=1; _fsi<=10; _fsi++){ _fsItemSal[String(_fsi)] = [200000002, _fsi * 5000]; }
          _gbf.item_salary = _fsItemSal;
        }
        if(!_gbf.name_salary) _gbf.name_salary = {};
        for(var _nsi=1; _nsi<=10; _nsi++){
          var _nsk = String(_nsi);
          if(!Array.isArray(_gbf.name_salary[_nsk]) || _gbf.name_salary[_nsk].length < 2){
            _gbf.name_salary[_nsk] = ["神将PVE加成", "神将PVP加成"];
          }
        }
        if(!_gbf.pve_effect_des || !_gbf.pve_effect_des["1"]){
          _gbf.pve_effect_des = _gbf.pve_effect_des || {};
          _gbf.pve_effect_des["1"] = "封神PVE攻击加成+";
        }
        if(!_gbf.pvp_effect_des || !_gbf.pvp_effect_des["1"]){
          _gbf.pvp_effect_des = _gbf.pvp_effect_des || {};
          _gbf.pvp_effect_des["1"] = "封神PVP攻击加成+";
        }
        if(!_gbf.pve_effect || !Array.isArray(_gbf.pve_effect["1"]) || _gbf.pve_effect["1"].length < 10){
          _gbf.pve_effect = _gbf.pve_effect || {};
          _gbf.pve_effect["1"] = [0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5];
        }
        if(!_gbf.pvp_effect || !Array.isArray(_gbf.pvp_effect["1"]) || _gbf.pvp_effect["1"].length < 10){
          _gbf.pvp_effect = _gbf.pvp_effect || {};
          _gbf.pvp_effect["1"] = [0.05, 0.1, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.45, 0.5];
        }
      }
      if(!map.godbattlefieldbulidConfig || !map.godbattlefieldbulidConfig["1_1"]){
        var fsCities = {};
        for(var fci=1; fci<=10; fci++){
          fsCities["1_" + fci] = {id: "1_" + fci, level: 1, name: "灵城" + fci};
        }
        Config.addConfig("godbattlefieldbulidConfig", fsCities);
      }
      if(!map.godbattlefieldbulidassociatedConfig || !map.godbattlefieldbulidassociatedConfig["1"]){
        var fsBinds = {};
        for(var fbi=1; fbi<=10; fbi++){
          fsBinds[String(fbi)] = {id: fbi, coordinates: [1 + (fbi % 5), 1 + Math.floor(fbi / 5)]};
        }
        Config.addConfig("godbattlefieldbulidassociatedConfig", fsBinds);
      }
      if(!map.heavenlyConfig || !map.heavenlyConfig.skill || !map.heavenlyConfig.skill["12010201"] || !map.heavenlyConfig.skill["12010201"].skill_show || !map.heavenlyConfig.skill["12010201"].skill_show.next || !map.heavenlyConfig.cultivate || !map.heavenlyConfig.cultivate["0"] || !map.heavenlyConfig.cultivate["0"].heavenly_attr){
        var heavCult = {};
        for(var hlv = 0; hlv <= 10; hlv++){
          heavCult[String(hlv)] = {
            id: hlv,
            layer: Math.min(5, 1 + Math.floor(hlv / 2)),
            level: hlv,
            heavenly: hlv * 10,
            heavenly_attr: {"2001": 0.05 * Math.max(1, hlv)},
            cost: [[200000002, 1000]],
            attribute: {"1001": Math.max(100, hlv * 200)}
          };
        }
        var validSkillNext = (map.skillConfig && map.skillConfig["300102511"]) ? 300102511 : 300102311;
        var heavSkill = (map.heavenlyConfig && map.heavenlyConfig.skill) ? map.heavenlyConfig.skill : {};
        heavSkill["1"] = {id: 1, name: "天机秘术", level: 1, skill_id: 300102311, skill_show: {current: 300102311, next: validSkillNext, demand: 2}, heavenly_skill: 300102311, cost: [[200000002, 1000]], attribute: {"1001": 100}};
        var heavSeeds = {};
        if(map.partnerConfig){
          for(var hpk in map.partnerConfig){
            var hpr = map.partnerConfig[hpk];
            if(!hpr) continue;
            if(hpr.same_id !== undefined && hpr.same_id !== null) heavSeeds[String(hpr.same_id)] = Number(hpr.same_id) || 0;
            var hpNum = Number(hpk) || 0;
            if(hpNum >= 12000000){
              heavSeeds[String(Math.floor(hpNum / 100) * 100)] = Math.floor(hpNum / 100) * 100;
              heavSeeds[String(Math.floor(hpNum / 100))] = Math.floor(hpNum / 100);
            }
          }
        }
        heavSeeds["12010200"] = 12010200;
        heavSeeds["12010100"] = 12010100;
        for(var hsKey in heavSeeds){
          var hsNum = heavSeeds[hsKey];
          for(var hl = 1; hl <= 5; hl++){
            var numKey = String(hsNum + hl);
            var strKey = hsKey + String(hl);
            var skShow = {current: 300102311, next: validSkillNext, demand: hl + 1};
            heavSkill[numKey] = {id: Number(numKey) || hl, name: "天道秘术", skill_id: 300102311, skill_show: skShow, heavenly_skill: 300102311};
            heavSkill[strKey] = {id: Number(strKey) || hl, name: "天道秘术", skill_id: 300102311, skill_show: skShow, heavenly_skill: 300102311};
          }
        }
        Config.addConfig("heavenlyConfig", {
          skill: heavSkill,
          cultivate: heavCult
        });
      }
      if(!map.taleDlcConfig || !map.taleDlcConfig["101"] || !map.taleDlcConfig["1"]){
        Config.addConfig("taleDlcConfig", {
          "1": {id: 1, dlc_id: 1, dlc: 1, name: "山海初章", pic: "shanggu_dlc_bg_1.jpg"},
          "101": {id: 101, dlc_id: 101, dlc: 101, name: "太古洪荒", pic: "shanggu_dlc_bg_1.jpg"},
          "102": {id: 102, dlc_id: 102, dlc: 102, name: "山海初篇", pic: "shanggu_dlc_bg_1.jpg"},
          "103": {id: 103, dlc_id: 103, dlc: 103, name: "洪荒纪元", pic: "shanggu_dlc_bg_1.jpg"}
        });
      }
      if(!map.taleBigBarrierConfig || !map.taleBigBarrierConfig["1"]){
        Config.addConfig("taleBigBarrierConfig", {
          "1": {id: 1, dlc: 101, special: 0, open_day: 1, name: "太古传记", relation_small_id: [1001], center_role_small_id: 1001, hidden_small_id: 0}
        });
      }
      if(!map.taleSmallBarrierConfig || !map.taleSmallBarrierConfig["1001"]){
        Config.addConfig("taleSmallBarrierConfig", {
          "1001": {id: 1001, big_id: 1, open_day: 1, node_count: 1, node_pos: [[100, 100]], award: [[200000002, 1000]], name: "初遇山海"}
        });
      }
      if(!map.taleWinConditionConfig || !map.taleWinConditionConfig["1"]){
        Config.addConfig("taleWinConditionConfig", {"1": {id: 1, dec: "击败全部敌人"}});
      }
      if(!map.taleStoryConfig || !map.taleStoryConfig["1"]){
        Config.addConfig("taleStoryConfig", {"1": {id: 1, dec: "太古传记故事"}});
      }
      if(!map.partnerWeaponConfig || !Object.keys(map.partnerWeaponConfig).length){
        var pwMap = {};
        var pCfg = map.partnerConfig || {};
        var pwAttrLv = {};
        for(var plv=1; plv<=20; plv++){
          pwAttrLv[String(plv)] = {"1001": plv * 300, "1002": plv * 30};
        }
        var mkPw = function(sid){
          return {
            id: Number(sid), name: "本命魂器", name_icon: "", icon: "206115100",
            effect: [[500000003, 1], [500000003, 1], [500000003, 1], [500000003, 1]],
            attribute_c: {"1001": 500, "1002": 50, "1003": 30},
            attribute_multi_c: {"1001": 1, "1002": 1, "1003": 1},
            attribute_level: pwAttrLv
          };
        };
        Object.keys(pCfg).forEach(function(pk){
          var row = pCfg[pk];
          if(row && row.same_id){
            var sKey = String(row.same_id);
            if(!pwMap[sKey]) pwMap[sKey] = mkPw(sKey);
          }
        });
        ["12010200","12010800","12020200","12021500","12020800","12050400"].forEach(function(sKey){
          if(!pwMap[sKey]) pwMap[sKey] = mkPw(sKey);
        });
        Config.addConfig("partnerWeaponConfig", pwMap);
      }
      if(map.partnerCurrencyConfig && (!map.partnerCurrencyConfig.weapon_upgrade_cost || !Object.keys(map.partnerCurrencyConfig.weapon_upgrade_cost).length)){
        var wCost = {};
        for(var wi=0; wi<=20; wi++){
          wCost[String(wi)] = [[200000002, (wi + 1) * 1000]];
        }
        map.partnerCurrencyConfig.weapon_upgrade_cost = wCost;
        if(map.partnerCurrencyConfig.weapon_unlock === undefined) map.partnerCurrencyConfig.weapon_unlock = 5;
      }
      if(!map.DivineSoldiersConfig || !map.DivineSoldiersConfig.star || !Object.keys(map.DivineSoldiersConfig.star).length || !map.DivineSoldiersConfig.illustrated){
        var dsStar = {};
        var dsSeeds = [
          {pub: 100000, type: 1, name: "轩辕剑", icon: "206115100"},
          {pub: 200000, type: 2, name: "昆仑甲", icon: "206125100"},
          {pub: 300000, type: 3, name: "应龙辇", icon: "206135100"},
          {pub: 400000, type: 4, name: "乾坤鼎", icon: "206145100"}
        ];
        dsSeeds.forEach(function(sd){
          for(var st=1; st<=5; st++){
            var cid = sd.pub + st;
            dsStar[String(cid)] = {
              id: cid, cid: cid, public_id: sd.pub, type: sd.type, quality: 5, star: st, star_level: st,
              enable: st === 1 ? 1 : 0, max_level: 20, card: sd.icon, item: sd.icon,
              name: sd.name, icon: sd.icon, apparel_num: 1,
              next_id: st < 5 ? (cid + 1) : 0,
              cost: [[200000002, 1000]], expend: [[200000002, 1000]],
              rising_star: [[200000002, 2000]],
              base_att: {"1001": 800 * st, "1002": 80 * st, "1003": 50 * st, "1004": 10 * st},
              attribute: {"1001": 800 * st, "1002": 80 * st, "1003": 50 * st, "1004": 10 * st}
            };
            if(map.propConfig && !map.propConfig[String(cid)]){
              map.propConfig[String(cid)] = {id: cid, name: sd.name, icon: sd.icon, quality: 5, type: 1, dec: sd.name};
            }
          }
        });
        var dsLevel = {};
        for(var dl=0; dl<=20; dl++){
          dsLevel[String(dl)] = {
            id: dl, level: dl, coef: Number((dl * 0.1).toFixed(2)), coef_2: Number((dl * 0.05).toFixed(2)),
            cost: [[200000002, (dl + 1) * 1000]], expend: [[200000002, (dl + 1) * 1000]]
          };
        }
        var dsIllust = {};
        for(var di=1; di<=5; di++){
          dsIllust[String(di)] = {
            id: di, level: di, star: 2, star_all: Math.max(0, (di - 1) * 2),
            attribute: JSON.stringify({"1001": di * 1000, "1002": di * 100, "1003": di * 60}),
            total_attribute: {"1001": di * 1000, "1002": di * 100, "1003": di * 60}
          };
        }
        var dsFetters = {
          "1": {id: 1, name: "轩辕四象", dec: "轩辕四象", combo: [100000, 200000, 300000, 400000], attribute: {"1": {"1001": 2000, "1002": 200}}}
        };
        var dsLvVibes = {
          "1": {id: 1, limit_lv: 1, effect: 0.05, effect_2: 0.02},
          "2": {id: 2, limit_lv: 5, effect: 0.1, effect_2: 0.05}
        };
        var dsStarVibes = {
          "1": {id: 1, limit_star: 1, effect: 0.05, effect_2: 0.02},
          "2": {id: 2, limit_star: 3, effect: 0.1, effect_2: 0.05}
        };
        Config.addConfig("DivineSoldiersConfig", {
          star: dsStar,
          config: Object.assign({
            max_lv: 20, decree_pictrue: "",
            illustrated_type: {"1": 1, "2": 1, "3": 1, "4": 1, "5": 2, "6": 3},
            fetters_level: {"1": [[1, 4]]},
            unlock_conditions: {"1": 1, "2": 1, "3": 1, "4": 1},
            effect: {}, effect_1: {}, effect_2: {}, effect_3: {}, effect_4: {}
          }, (map.DivineSoldiersConfig && map.DivineSoldiersConfig.config) || {}),
          level: dsLevel,
          illustrated: dsIllust,
          fetters: dsFetters,
          levelvibes: dsLvVibes,
          starvibes: dsStarVibes
        });
      }
      if(window.GlobalUtils && typeof GlobalUtils.getIdType === "function" && !GlobalUtils.__shjSbIdTypeWrapped){
        GlobalUtils.__shjSbIdTypeWrapped = true;
        var _origGetIdType = GlobalUtils.getIdType;
        GlobalUtils.getIdType = function(cid){
          var sCid = cid != null ? String(cid) : "";
          if(sCid.length === 6 && window.ID_TYPE && ID_TYPE.SHENBING){
            var dsMap = Config && Config.configMap && Config.configMap.DivineSoldiersConfig && Config.configMap.DivineSoldiersConfig.star;
            if(dsMap && dsMap[sCid]){
              return ID_TYPE.SHENBING;
            }
          }
          return _origGetIdType.call(this, cid);
        };
      }
      if(!map.magicalpowerConfig || !map.magicalpowerConfig.power){
        Config.addConfig("magicalpowerConfig", {
          power: {"1": {id: 1, addition: 100}},
          "1": {id: 1, name: "法宝神通", addition: 100}
        });
      }
      if(!map.powercurrencyConfig || !map.powercurrencyConfig.config || !map.powercurrencyConfig.effect_2){
        Config.addConfig("powercurrencyConfig", {
          config: {cost: [200000002, 1000]},
          effect_2: ["500000001", "500000001"],
          open_star: 1,
          sift: [3, 4, 5, 6]
        });
      }
      if(!map.partnerEvolveConfig || !map.partnerEvolveConfig["101"]){
        Config.addConfig("partnerEvolveConfig", {
          "101": {id: 101, evolve_type: 0, phase_limit: 1, next_id: 0, cost: [[200000002, 1000]]}
        });
      }
      if(!map.partnerEvolveCurrencyConfig){
        Config.addConfig("partnerEvolveCurrencyConfig", {evolve_reset_cost: [[200000003, 50]]});
      }
      if(!map.PartnerAssistConfig || !map.PartnerAssistConfig.attribute){
        Config.addConfig("PartnerAssistConfig", {
          attribute_star: {"5": {"1001": 100}},
          attribute: {"1": {rate: {"1001": 100}}}
        });
      }
      if(!map.normalArraylvlimitConfig || typeof map.normalArraylvlimitConfig.partner_name !== 'object' || !map.normalArraylvlimitConfig.reset_expend){
        var arrCampNames = {"1": "炎灵", "2": "青羽", "3": "玄妖", "4": "圣灵", "5": "天魔", "6": "太古"};
        var arrJobNames = {"1": "强攻", "2": "肉盾", "3": "控制", "4": "辅助", "5": "全能"};
        Config.addConfig("normalArraylvlimitConfig", {
          dlc_open: 101,
          reset_expend: [[200000003, 50]],
          partner_name: {"1": arrCampNames, "2": arrJobNames, "3": arrCampNames, "4": arrJobNames}
        });
      }
      if(!map.normalArraylvConfig || !map.normalArraylvConfig["2"] || !map.normalArraylvConfig["1"].attribute_plus){
        var arrLvObj = {};
        for(var alv = 1; alv <= 20; alv++){
          arrLvObj[String(alv)] = {
            lv: alv,
            attribute_overall: {"1001": alv * 100},
            attribute_eye: {"1001": alv * 50},
            attribute_other: {"1001": alv * 50},
            attribute_plus: {"1001": 0.1, "1002": 0.1},
            cost: [[200000002, alv * 1000]]
          };
        }
        Config.addConfig("normalArraylvConfig", arrLvObj);
      }
      if(!map.normalArraystarConfig || !map.normalArraystarConfig["1"] || !map.normalArraystarConfig["2"] || !Array.isArray(map.normalArraystarConfig["1"].attribute_overall)){
        var arrStarObj = {};
        var arrStarNames = ["初阶阵眼", "二阶阵眼", "三阶阵眼", "四阶阵眼", "五阶阵眼"];
        for(var aslv = 1; aslv <= 5; aslv++){
          var ovArr = [], eyeArr = [], othArr = [];
          for(var stg = 0; stg < 10; stg++){
            ovArr.push({"1001": (stg + 1) * 100 * aslv, "1002": (stg + 1) * 10 * aslv});
            eyeArr.push({"1001": (stg + 1) * 80 * aslv, "1002": (stg + 1) * 8 * aslv});
            othArr.push({"1001": (stg + 1) * 50 * aslv, "1002": (stg + 1) * 5 * aslv});
          }
          arrStarObj[String(aslv)] = {
            id: aslv,
            name: arrStarNames[aslv - 1],
            star_level: aslv,
            card: "101",
            partner_id1: [[1, 1]],
            partner_id2: [[2, 1]],
            unlock_cost: [[200000002, 1000]],
            skill_show: 300102311,
            quality: Math.min(7, 2 + aslv),
            effect_id: "500000890_db",
            attribute_overall: ovArr,
            attribute_eye: eyeArr,
            attribute_other: othArr,
            special_attribute_eye: {"2001": 0.05 * aslv},
            special_attribute_other: {"2002": 0.05 * aslv}
          };
        }
        Config.addConfig("normalArraystarConfig", arrStarObj);
      }
      if(map.mafiatrialchapterConfig){
        for(var mck in map.mafiatrialchapterConfig){
          var mcRow = map.mafiatrialchapterConfig[mck];
          if(mcRow && typeof mcRow === 'object' && !mcRow.chapter_img){
            mcRow.chapter_img = ((Math.max(1, Number(mck) || 1) - 1) % 6) + 1;
          }
        }
      }
      if(!map.shenweitiaozhangeneralConfig || !map.shenweitiaozhangeneralConfig.main_name){
        Config.addConfig("shenweitiaozhangeneralConfig", {main_name: {"1": "第一重天", "2": "第二重天"}, "1": "第一重天", "2": "第二重天"});
      }
      if(!map.shenweitiaozhanConfig || !map.shenweitiaozhanConfig["10001"] || map.shenweitiaozhanConfig["10001"].name === "一"){
        Config.addConfig("shenweitiaozhanConfig", {
          "10001": {id: 10001, main_name: 1, name: "1", unlock: "", award: [[200000002, 5000]]},
          "10002": {id: 10002, main_name: 1, name: "2", unlock: "", award: [[200000002, 8000]]},
          "10003": {id: 10003, main_name: 1, name: "3", unlock: "玄仙", award: [[200000003, 50]]},
          "20001": {id: 20001, main_name: 2, name: "1", unlock: "", award: [[200000002, 10000]]}
        });
      }
      if(!map.SyntheticDragonConfig || !map.SyntheticDragonConfig.config || !map.SyntheticDragonConfig.level || !map.SyntheticDragonConfig.checkpoint || !map.SyntheticDragonConfig.config.map || !map.SyntheticDragonConfig.config.angle || !map.SyntheticDragonConfig.config.composite){
        Config.addConfig("SyntheticDragonConfig", {
          config: {
            walk: [800, 600], map: [1200, 900], bg: {"1": ["101", 0, 0]},
            coordinate: [[100, 100]], first_point: [400, 300],
            angle: [360, 1000], speed: [100, 200], distance: [100, 200],
            composite: 3
          },
          level: {
            "1": {id: 1, num: 1, point: 1, moster: [[1, 2]], speed: 120, action: ["12010205", 30, 1]},
            "2": {id: 2, num: 2, point: 5, moster: [[1, 2]], speed: 120, action: ["12010205", 35, 1]},
            "3": {id: 3, num: 3, point: 15, moster: [[1, 2]], speed: 120, action: ["12010205", 40, 1]}
          },
          checkpoint: {"1": {points: 100}, "2": {points: 200}}
        });
      }
      if(!map.newGamesConfig || !map.newGamesConfig.walk || !map.newGamesConfig.screen || !map.newGamesConfig.map || !map.newGamesConfig.angle || !map.newGamesConfig.composite){
        Config.addConfig("newGamesConfig", {
          walk: [800, 600],
          map: [1200, 900],
          first_point: [400, 300],
          angle: [360, 1000],
          speed: [100, 200],
          distance: [100, 200],
          time: 60000,
          composite: 3,
          lv: {
            "1": {id: 1, num: 1, point: 1, speed: 120, moster: [[1, 2]]},
            "2": {id: 2, num: 2, point: 5, speed: 120, moster: [[1, 2]]},
            "3": {id: 3, num: 3, point: 15, speed: 120, moster: [[1, 2]]}
          },
          action: {
            wx5mini: {
              "1": ["12010205", 30, 1],
              "2": ["12010205", 35, 1],
              "3": ["12010205", 40, 1]
            }
          },
          bg: {wx5mini: {"1": ["101", 0, 0]}},
          screen: {wx5mini: {max_screen: 0, picture: [], coordinate: []}}
        });
      }
      if(!map.ReturnSelfConfig || !map.ReturnSelfConfig.config){
        Config.addConfig("ReturnSelfConfig", {config: {shouyi_dec: "化形返璞归真加成"}, exp: {"0": {ratio: 100}, "1": {ratio: 150}}});
      }
      ["partnerListConfig", "partnerStarStageConfig", "partnerAbilityConfig", "partnerAbilityPropConfig",
       "partnerWeaponConfig", "partnerBodyConfig", "longtermplan", "activitytrialConfig",
       "actSignConfig", "actMonopolyConfig", "activityserverConfig", "yuanshenreturnConfig",
       "rechargeQQConfig", "damageCorrectConfig",
       "onhookbubbleConfig", "prevueConfig", "breakthroughConfig", "SeasonGroupingConfig",
       "shopShowConfig"].forEach(function(tbl){
        if(!map[tbl]) Config.addConfig(tbl, {});
      });
      if(!map.effectEnlargeConfig || !Object.keys(map.effectEnlargeConfig).length){
        Config.addConfig("effectEnlargeConfig", {"_default": 1});
      }
      if(!map.actionEnlargeConfig || !Object.keys(map.actionEnlargeConfig).length){
        Config.addConfig("actionEnlargeConfig", {"_default": 1});
      }
      if(map.partnerConfig && map.partnerListConfig){
        for(var plCid in map.partnerConfig){
          var plRow = map.partnerConfig[plCid];
          if(!plRow) continue;
          var plName = plRow.name || "";
          if(plRow.same_id){
            var sKey = String(plRow.same_id);
            if(!map.partnerListConfig[sKey]){
              map.partnerListConfig[sKey] = {same_id: plRow.same_id, name: plName, icon_id: plRow.icon || Number(plCid) || 12010105, show: 0, fly: 0};
            }else if(!map.partnerListConfig[sKey].name && plName){
              map.partnerListConfig[sKey].name = plName;
            }
          }
          var cKey = String(plCid);
          if(!map.partnerListConfig[cKey]){
            map.partnerListConfig[cKey] = {same_id: plRow.same_id || Number(plCid), name: plName, icon_id: plRow.icon || Number(plCid) || 12010105, show: 0, fly: 0};
          }else if(!map.partnerListConfig[cKey].name && plName){
            map.partnerListConfig[cKey].name = plName;
          }
        }
      }
      if(!map.chatbonusConfig || !map.chatbonusConfig.bonus){
        Config.addConfig("chatbonusConfig", {
          bonus: {
            "1": {id: 1, diamond: [200000003, 50], total_num: 5, picture: ""},
            "2": {id: 2, diamond: [200000003, 100], total_num: 10, picture: ""},
            "3": {id: 3, diamond: [200000002, 5000], total_num: 5, picture: ""}
          }
        });
      }
      if(!map.gameComposeConfig || !map.gameComposeConfig["1"]){
        Config.addConfig("gameComposeConfig", {
          "1": {id: 1, reward_all: [[200000002, 1000]], reward_first: [[200000002, 2000]], reward: [[200000002, 500]]},
          "2": {id: 2, reward_all: [[200000002, 1500]], reward_first: [[200000002, 3000]], reward: [[200000002, 800]]}
        });
      }
      if(!map.guildfrightConfig || !map.guildfrightConfig.award_rank || !map.guildfrightConfig.enroll_open){
        Config.addConfig("guildfrightConfig", {
          macth_dlc: 101,
          enroll_open: [1, 0],
          enroll_end: [7, 23],
          game_role: "宗族争霸赛每周开启，报名布阵后参与对决。",
          award_rank: {"1-1": [[200000002, 5000]], "2-3": [[200000002, 3000]], "4-5": [[200000002, 1500]]},
          award_rank_dlc: {"1-1": [[200000002, 5000]], "2-3": [[200000002, 3000]], "4-5": [[200000002, 1500]]}
        });
      }

      if(map.fightCurrencyConfig){
        map.fightCurrencyConfig.modelspecial = map.fightCurrencyConfig.modelspecial || {};
        map.fightCurrencyConfig.fight_client = map.fightCurrencyConfig.fight_client || {};
        var _mkFc = function(name, endOpen, skipName, roundMax, voice){
          return {
            id_type: name, name: name, skip_fight: {dec: ""},
            round: 5, round_max: roundMax || 15, skip_fight_item: 500000055,
            replace: 1, win: 0, monster_path: "monsterConfig",
            dec: "灵石、仙玉", voice: voice || "bg_fight1", scene_map: "map_03",
            end_open: endOpen || [], return_skip_name: skipName || "返回"
          };
        };
        var _fcPatch = {
          "430": _mkFc("仙脉争夺战", ["FAMILY_XIANMAI_MAIN_WINDOW"], "返回仙脉", 15, "bg_boxing"),
          "433": _mkFc("好友切磋", ["FRIEND_WINDOW"], "返回好友", 15, "bg_boxing"),
          "435": _mkFc("节日首领", [], "返回活动", 15, "bg_fight1"),
          "450": _mkFc("八荒会武", ["KUAFU_WINDOW"], "返回会武", 30, "bg_boxing"),
          "451": _mkFc("上古遗迹", ["SHANGGU_BIG_WINDOW"], "返回遗迹", 15, "bg_fight1"),
          "452": _mkFc("太初凶兽", ["TAICHU_MAIN_WINDOW"], "返回太初", 15, "bg_fight1"),
          "455": _mkFc("位面进攻", ["WEIMIAN_BATTLE_WINDOW"], "返回征战", 30, "bg_boxing"),
          "456": _mkFc("位面妖塔", ["FAMILY_TOWER_CHAPTER"], "返回妖塔", 15, "bg_fight1"),
          "457": _mkFc("王者争霸", ["KINGWAR_WINDOW"], "返回争霸", 30, "bg_boxing"),
          "458": _mkFc("全服争霸", ["KINGWAR_WINDOW"], "返回争霸", 30, "bg_boxing"),
          "460": _mkFc("众神争霸", ["GREEK_PVP_WINDOW"], "返回神域", 30, "bg_boxing"),
          "461": _mkFc("诸神殿", ["GREEK_MAIN_WINDOW"], "返回神殿", 15, "greekmain"),
          "463": _mkFc("斗兽场", ["BULLRING_WINDOW"], "返回斗兽场", 30, "bg_boxing"),
          "465": _mkFc("神魔争霸", ["TOURNAMENT_WINDOW"], "返回争霸", 30, "bg_boxing"),
          "468": _mkFc("仙界大会", ["TOURNAMENT_WINDOW"], "返回仙道会", 30, "bg_boxing"),
          "470": _mkFc("灵脉探索", ["VEIN_MAIN_WINDOW"], "返回灵脉", 15, "bg_fight1"),
          "471": _mkFc("灵脉领主", ["VEIN_MAIN_WINDOW"], "返回灵脉", 15, "bg_fight1"),
          "472": _mkFc("灵脉竞技", ["VEIN_MAIN_WINDOW"], "返回灵脉", 30, "bg_boxing"),
          "473": _mkFc("位面征战", ["WEIMIAN_BATTLE_WINDOW"], "返回位面", 30, "bg_boxing"),
          "474": _mkFc("问鼎中原", ["WENDING_WEIMIAN_WINDOW"], "返回问鼎", 30, "bg_boxing"),
          "481": _mkFc("神魔道", ["SHEN_MO_DAO_WINDOW"], "返回神魔道", 15, "bg_fight1"),
          "482": _mkFc("神魔道", ["SHEN_MO_DAO_WINDOW"], "返回神魔道", 15, "bg_fight1"),
          "483": _mkFc("神魔道", ["SHEN_MO_DAO_WINDOW"], "返回神魔道", 15, "bg_fight1"),
          "484": _mkFc("万神殿", ["GREEK_MAIN_WINDOW"], "返回万神殿", 15, "greekmain"),
          "488": _mkFc("神魔道无尽", ["SHEN_MO_DAO_WINDOW"], "返回神魔道", 15, "bg_fight1"),
          "519": _mkFc("活动上古遗迹", ["ACTSHANGGU_BIG_WINDOW"], "返回遗迹", 15, "bg_fight1"),
          "522": _mkFc("好友切磋", ["FRIEND_WINDOW"], "返回好友", 15, "bg_boxing"),
          "590": _mkFc("深渊首领", ["ABYSM_MAIN_WINDOW"], "返回深渊", 15, "bg_fight1"),
          "600": _mkFc("万界激斗", ["WJJD_MAIN_WINDOW"], "返回激斗", 30, "bg_boxing"),
          "701": _mkFc("九界飞升", ["JIUJIE_MAIN_WONDOW"], "返回九界", 30, "bg_boxing"),
          "702": _mkFc("九界二阶", ["JIUJIE_MAIN_WONDOW"], "返回九界", 30, "bg_boxing"),
          "703": _mkFc("九界之战", ["JIUJIE_MAIN_WONDOW"], "返回九界", 30, "bg_boxing")
        };
        for(var _ab = 436; _ab <= 449; _ab++){
          _fcPatch[String(_ab)] = _mkFc("节日首领", [], "返回活动", 15, "bg_fight1");
        }
        Object.keys(_fcPatch).forEach(function(fk){
          if(!map.fightCurrencyConfig.fight_client[fk]){
            map.fightCurrencyConfig.fight_client[fk] = _fcPatch[fk];
          }
        });
      }
      if(window.DaoGuanCache && DaoGuanCache.prototype && DaoGuanCache.prototype.isJump && !DaoGuanCache.prototype.__isJumpPatched){
        DaoGuanCache.prototype.__isJumpPatched = true;
        var _origDGIsJump = DaoGuanCache.prototype.isJump;
        DaoGuanCache.prototype.isJump = function(){
          if(!this._daoGuanData) return false;
          try { return _origDGIsJump.apply(this, arguments); } catch(e) { return false; }
        };
      }
      if(map.partnerFetterConfig){
        var pf = map.partnerFetterConfig;
        for(var pk in pf){
          if(pf[pk] && !pf[pk].fetter_common){
            pf[pk].fetter_common = pf[pk].fetter || [];
          }
        }
      }
      if(map.onhookbaseConfig && !map.onhookbaseConfig.guaji_road){
        map.onhookbaseConfig.guaji_road = {
          pos: [
            [115, 67], [237, 28], [360, 46], [482, 28], [605, 28],
            [728, 40], [850, 38], [973, 43], [1096, 28], [1218, 50],
            [1341, 45], [1463, 36], [1586, 45], [1709, 37], [1831, 52],
            [1954, 59], [2077, 29], [2199, 38], [2322, 54], [2445, 44]
          ]
        };
      }
      if(map.currencyConfig){
        map.currencyConfig.teamTypeList = map.currencyConfig.teamTypeList || [1];
        map.currencyConfig.teamTab = map.currencyConfig.teamTab || [{text: "主线剧情"}];
        map.currencyConfig.onekey_openlv = map.currencyConfig.onekey_openlv || 1;
        map.currencyConfig.capacity = map.currencyConfig.capacity || {"210": 300, "215": 300, "216": 300, "270": 300, "280": 300};
        map.currencyConfig.black_market_dispark = map.currencyConfig.black_market_dispark || [1, 1, 1, 1, 1];
        if(!map.currencyConfig.lucky_turnplate){
          map.currencyConfig.lucky_turnplate = {
            award: [200000003, 200000002, 201000002, 205000300, 200000003, 200000002, 201000002, 205000300],
            num: [100, 10000, 10, 5, 200, 20000, 20, 10]
          };
        }
      }
      if(map.guildConfig && map.guildConfig.active){
        map.guildConfig.active.boss = map.guildConfig.active.boss || {};
        map.guildConfig.active.boss.chapter = map.guildConfig.active.boss.chapter || {};
        for(var gci = 1; gci <= 21; gci++){
          var gck = String(gci);
          if(!map.guildConfig.active.boss.chapter[gck]){
            map.guildConfig.active.boss.chapter[gck] = {
              id: gci, chapter: gci, name: "位面妖塔第" + gci + "章",
              chapter_describe: "挑战位面妖塔第" + gci + "章镇守妖王",
              chapter_boss: [12010205], award: [[200000002, 10000 * gci]]
            };
          }
        }
      }
      if(map.guildConfig && map.guildConfig.active && map.guildConfig.active.redenvelope){
        var reCfg = map.guildConfig.active.redenvelope;
        ["9", "10", "11"].forEach(function(rk){
          if(!reCfg[rk]){
            reCfg[rk] = {
              id: rk, name: "宗族红包", title: "宗族红包",
              dec: "全宗族共享福利", num: 5, amount: [200000003, 100],
              sendout_award: [[200000003, 50]], topup: 0, value: 10, sendout_day: 10, button: "发送"
            };
          }
        });
      }
      if(window.ETabItemView && ETabItemView.prototype && ETabItemView.prototype.dataChanged && !ETabItemView.prototype.__dataChangedPatched){
        ETabItemView.prototype.__dataChangedPatched = true;
        var _origETabItemDC = ETabItemView.prototype.dataChanged;
        ETabItemView.prototype.dataChanged = function(){
          if(!this.imgUp || !this.imgDown || !this.data) return;
          return _origETabItemDC.apply(this, arguments);
        };
      }
      if(window.HomelandAdventureView && HomelandAdventureView.prototype && HomelandAdventureView.prototype.dispose && !HomelandAdventureView.prototype.__disposePatched){
        HomelandAdventureView.prototype.__disposePatched = true;
        var _origHomeAdvDispose = HomelandAdventureView.prototype.dispose;
        HomelandAdventureView.prototype.dispose = function(){
          try{ return _origHomeAdvDispose.apply(this, arguments); }catch(e){}
        };
      }
      if(window.ThemeRecruitView && ThemeRecruitView.prototype && ThemeRecruitView.prototype.initShow && !ThemeRecruitView.prototype.__trInitPatched){
        ThemeRecruitView.prototype.__trInitPatched = true;
        var _origTRInitShow = ThemeRecruitView.prototype.initShow;
        ThemeRecruitView.prototype.initShow = function(){
          if(!this.config && this.data && this.data.config) this.config = this.data.config;
          var r = _origTRInitShow.apply(this, arguments);
          var patchBtnBg = function(btn, targetSrc){
            if(!btn || !btn.numChildren) return;
            for(var i = 0; i < btn.numChildren; i++){
              var c = btn.getChildAt(i);
              if(c && (c.source === "activity_recruit_b_png" || c.source === "activity_recruit_y_png")){
                c.source = targetSrc;
                c.width = 202;
                c.height = 74;
                c.horizontalCenter = 0;
                c.verticalCenter = 0;
                break;
              }
            }
          };
          patchBtnBg(this.btnRecruit, "main2_json.btn_main2");
          patchBtnBg(this.btnRecruit10, "main2_json.btn_main1");
          return r;
        };
      }
      if(window.RecruitResultWindow && RecruitResultWindow.prototype && RecruitResultWindow.prototype.showCards && !RecruitResultWindow.prototype.__rrPatched){
        RecruitResultWindow.prototype.__rrPatched = true;
        RecruitResultWindow.prototype.showCards = function(){
          this.imgGet && (this.imgGet.visible = true);
          return this.showResult();
        };
        RecruitResultWindow.prototype.showOneCard = function(){
          this.imgGet && (this.imgGet.visible = true);
          return this.showResult();
        };
      }
      if(window.TowerBattleCache && TowerBattleCache.prototype && TowerBattleCache.prototype.getGameCfg && !TowerBattleCache.prototype.__getGameCfgPatched){
        TowerBattleCache.prototype.__getGameCfgPatched = true;
        var _origGetGameCfg = TowerBattleCache.prototype.getGameCfg;
        TowerBattleCache.prototype.getGameCfg = function(ch){
          var arr = _origGetGameCfg.apply(this, arguments);
          if(Array.isArray(arr) && arr.length > 10){
            var primary = arr.filter(function(item){ return item && (+item.id) < 100; });
            return primary.length > 0 ? primary.slice(0, 10) : arr.slice(0, 10);
          }
          return arr;
        };
      }
      if(map.shopCurrencyConfig){
        map.shopCurrencyConfig.shop = map.shopCurrencyConfig.shop || {};
        if(!map.shopCurrencyConfig.shop["1034"]){
          map.shopCurrencyConfig.shop["1034"] = {
            label_big: 6, name: "观星商城", label_name: "观星",
            commodity_num: 8, reset_type: 1, reset_cost: [200000014, 50],
            reset_num_limit: 30, reset_num_free: 1, reset_time: 86400, consume_id: 67
          };
        }
        if(!map.shopCurrencyConfig.shop_page){
          map.shopCurrencyConfig.shop_page = [["1010","1021","1031","1032","1033","1034"],["2001","3001","5001","6001","7001","8001","8002"]];
        } else {
          var _has8002 = map.shopCurrencyConfig.shop_page.some(function(pg){ return Array.isArray(pg) && pg.indexOf("8002") >= 0; });
          if(!_has8002){
            var _lastPg = map.shopCurrencyConfig.shop_page[map.shopCurrencyConfig.shop_page.length - 1];
            if(Array.isArray(_lastPg)) _lastPg.push("8002");
            else map.shopCurrencyConfig.shop_page.push(["8002"]);
          }
        }
        var _shopLabelBigDefaults = {
          "8002": [13, "山海宝库商店", "山海宝库", 1, 200000003],
          "9006": [14, "飞升商店", "飞升", 1, 200000003],
          "2010": [15, "异界商城", "异界", 1, 200000003],
          "2011": [16, "异界秘宝", "秘宝", 1, 200000003],
          "4001": [17, "天道商城", "天道", 1, 200000020]
        };
        ["4001","8002","9001","9002","9006","9008","9010","9011","2010","2011"].forEach(function(sid){
          var def = _shopLabelBigDefaults[sid];
          if(!map.shopCurrencyConfig.shop[sid]){
            map.shopCurrencyConfig.shop[sid] = {
              open_day: def ? def[3] : 9999,
              name: def ? def[1] : "黑市",
              label_big: def ? def[0] : undefined,
              label_name: def ? def[2] : undefined,
              reset_type: 1, refresh_time: 1, consume_id: 67,
              cost_record: def ? def[4] : 200000003
            };
          } else {
            var entry = map.shopCurrencyConfig.shop[sid];
            if(!entry.cost_record) entry.cost_record = def ? def[4] : 200000003;
            if(def && !entry.label_big) entry.label_big = def[0];
            if(def && !entry.label_name) entry.label_name = def[2];
          }
        });
        var _specialShopIds = {"9001": 1, "9002": 1, "9008": 1, "9010": 1, "9011": 1};
        var _usedBig = {};
        Object.keys(map.shopCurrencyConfig.shop).forEach(function(sid){
          var se = map.shopCurrencyConfig.shop[sid];
          if(se && se.label_big != null) _usedBig[String(se.label_big)] = true;
        });
        var _nextBig = 18;
        Object.keys(map.shopCurrencyConfig.shop).sort().forEach(function(sid){
          if(_specialShopIds[sid]) return;
          var se = map.shopCurrencyConfig.shop[sid];
          if(se && typeof se === "object" && !se.label_big){
            while(_usedBig[String(_nextBig)]) _nextBig++;
            se.label_big = _nextBig;
            _usedBig[String(_nextBig)] = true;
            _nextBig++;
          }
        });
        if(map.shopCurrencyConfig.shop["9002"]){
          var s9002 = map.shopCurrencyConfig.shop["9002"];
          if(!s9002.activity_main_id) s9002.activity_main_id = [9920001];
          if(!s9002.activity_son_id) s9002.activity_son_id = [9011001];
          if(!s9002.new_activity_id) s9002.new_activity_id = s9002.activity_main_id.slice();
          if(!s9002.old_activity_id) s9002.old_activity_id = s9002.activity_main_id.slice();
        }
      }
      ["climbtowerConfig", "violencepassConfig", "mafiatrialpassConfig"].forEach(function(tname){
        var tbl = map[tname];
        if(tbl){
          for(var tk in tbl){
            if(tbl[tk] && typeof tbl[tk] === 'object' && tbl[tk].id === undefined && /^[0-9]+$/.test(tk)){
              tbl[tk].id = Number(tk);
            }
          }
        }
      });
      if(map.pavilionConfig && map.pavilionConfig.point){
        if(!map.pavilionConfig.point.clearance){
          map.pavilionConfig.point.clearance = [20, 20, 20];
        }
        if(!map.pavilionConfig.point.pointaward_show){
          map.pavilionConfig.point.pointaward_show = {
            common: [[200000002, 5000]],
            difficult: [[200000002, 10000]],
            hell: [[200000003, 50]]
          };
        }
      }
      if(!map.demonTrialConfig || !map.demonTrialConfig.achieve || !map.demonTrialConfig.achieve["5"]){
        Config.addConfig("demonTrialConfig", {
          pass: {
            "1": {id: 1, name: "修罗初试", type: 1, difficulty: "1", coordinate: [[140, 880], [200, 830], [260, 780]], "1": [[200000002, 50000], [200000009, 10000]]},
            "2": {id: 2, name: "修罗再战", type: 1, difficulty: "2", coordinate: [[340, 720], [390, 670]], "1": [[200000002, 80000], [200000003, 100]]},
            "3": {id: 3, name: "修罗宝箱", type: 2, difficulty: "2", coordinate: [[460, 600], [410, 540]], "1": [[200000003, 200], [205000300, 10]]},
            "4": {id: 4, name: "修罗炼狱", type: 1, difficulty: "3", coordinate: [[300, 480]], "1": [[200000002, 100000], [200000003, 150]]}
          },
          level: {"1": {effect: "500000890_db"}, "2": {effect: "500000890_db"}, "3": {effect: "500000890_db"}},
          achieve: {
            "1": {id: 1, dec: "通关修罗试炼第1关", num: 1, award: [[200000003, 100]]},
            "2": {id: 2, dec: "通关修罗试炼第2关", num: 2, award: [[200000003, 200]]},
            "3": {id: 3, dec: "通关修罗试炼第3关", num: 3, award: [[200000003, 300]]},
            "4": {id: 4, dec: "通关修罗试炼第4关", num: 4, award: [[200000003, 400]]},
            "5": {id: 5, dec: "通关修罗试炼第5关", num: 5, award: [[200000003, 500]]}
          }
        });
      }
      if(!map.demonTrialCurrencyConfig){
        Config.addConfig("demonTrialCurrencyConfig", {red_dot: 1040202, name_1: "修罗之试", name_2: "全阵上阵异兽出战", skip_lv: 50});
      }
      // ---- Round 12: 补齐全客户端 46 张缺失配置表结构化有限兜底 ----
      if(!map.potentialConfig){
        var potLv = {};
        for(var plv = 1; plv <= 100; plv++){
          potLv[String(plv)] = {lv: plv, exp: plv * 100, add: plv * 120};
        }
        Config.addConfig("potentialConfig", {
          quality: {
            "3": {id: 3, name: "蓝品", color: "#4da6ff", max_lv: 10, exp: 100},
            "4": {id: 4, name: "紫品", color: "#c06eff", max_lv: 15, exp: 200},
            "5": {id: 5, name: "橙品", color: "#ff9933", max_lv: 20, exp: 400},
            "6": {id: 6, name: "红品", color: "#ff4444", max_lv: 25, exp: 800},
            "7": {id: 7, name: "彩品", color: "#ffd700", max_lv: 30, exp: 1600}
          },
          lv: potLv,
          group: {
            "1": [207101, 207102, 207103],
            "2": [207201, 207202, 207203]
          },
          Recast: {
            recast_desc: "消耗重铸石重铸命格副属性",
            use_item: {
              "1": [[200000003, 50]],
              "2": [[200000003, 100]]
            }
          },
          potential: (function(){
            var pMap = {
              "207101": {id: 207101, cid: 207101, name: "破军命格", book_name: "天枢星册", quality: 5, group: 100, hole: 1, icon: "207101", attribute: {"1002": 180}},
              "207102": {id: 207102, cid: 207102, name: "贪狼命格", book_name: "天枢星册", quality: 5, group: 100, hole: 2, icon: "207102", attribute: {"1001": 1800}},
              "207103": {id: 207103, cid: 207103, name: "七杀命格", book_name: "天枢星册", quality: 5, group: 100, hole: 3, icon: "207103", attribute: {"1007": 60}},
              "207201": {id: 207201, cid: 207201, name: "天府命格", book_name: "天璇星册", quality: 5, group: 200, hole: 1, icon: "207201", attribute: {"1003": 140}},
              "207202": {id: 207202, cid: 207202, name: "太阴命格", book_name: "天璇星册", quality: 5, group: 200, hole: 2, icon: "207202", attribute: {"1004": 40}},
              "207203": {id: 207203, cid: 207203, name: "武曲命格", book_name: "天璇星册", quality: 5, group: 200, hole: 3, icon: "207203", attribute: {"1002": 260}}
            };
            var bNames = ["天枢星册", "天璇星册", "天玑星册", "天权星册", "玉衡星册", "开阳星册"];
            for(var gi=1; gi<=6; gi++){
              for(var hi=1; hi<=6; hi++){
                var pcid = 207000 + gi * 100 + hi;
                if(!pMap[String(pcid)]){
                  pMap[String(pcid)] = {id: pcid, cid: pcid, name: bNames[gi-1] + hi, book_name: bNames[gi-1], quality: 5, group: gi * 100, hole: hi, icon: "207101", attribute: {"1001": 1000 + gi * 100}};
                }
              }
            }
            return pMap;
          })()
        });
      }
      var potHandbookDef = {"100": [5], "200": [5], "300": [5], "400": [5], "500": [5], "600": [5]};
      if(!map.potentialcurrencyConfig){
        Config.addConfig("potentialcurrencyConfig", {
          decompose: {dec: "分解未穿戴命格返还经验与碎片", return_item: [[200000002, 5000]]},
          sift: [3, 4, 5, 6, 7],
          exp_cost: {"1": 100},
          lv_cost: [200000002],
          material_exp: {"200000002": 10},
          handbook: potHandbookDef,
          handbook_effect: ""
        });
      }else{
        if(!map.potentialcurrencyConfig.handbook || !Object.keys(map.potentialcurrencyConfig.handbook).length){
          map.potentialcurrencyConfig.handbook = potHandbookDef;
        }
        if(typeof map.potentialcurrencyConfig.handbook_effect !== "string"){
          map.potentialcurrencyConfig.handbook_effect = "";
        }
      }
      if(map.currencyConfig){
        if(!map.currencyConfig.sp_vip){
          map.currencyConfig.sp_vip = {
            initial_vip: {picture_1: "bj_3000000", picture_2: "bj_3000000", picture_QRcode_1: ""},
            local: {picture_1: "bj_3000000", picture_2: "bj_3000000", picture_QRcode_1: ""}
          };
        }
        if(!map.currencyConfig.douyin_entrance){
          map.currencyConfig.douyin_entrance = {picture: "bj_3000000", reward: [[200000003, 200], [200000002, 50000]]};
        }
        if(!map.currencyConfig.taobao_entrance){
          map.currencyConfig.taobao_entrance = {picture: "bj_3000000", reward: [[200000003, 200], [200000002, 50000]]};
        }
        if(!map.currencyConfig.girl_guide){
          map.currencyConfig.girl_guide = {bg: "common_bg1", dec: "点击献花触发奇遇", time: 500, guide1: 0, guide2: 0};
        }
      }
      if(map.activityConfig){
        if(!map.activityConfig["8900101"]){
          map.activityConfig["8900101"] = {name: "分享豪礼", award: [[200000003, 200], [200000002, 50000]]};
        }
        if(!map.activityConfig["8900102"]){
          map.activityConfig["8900102"] = {name: "邀请豪礼", award: [[200000003, 300], [200000002, 80000]]};
        }
        if(!map.activityConfig["8900103"]){
          map.activityConfig["8900103"] = {
            name: "每日分享",
            share: {
              "1": {award: [[200000003, 100]]},
              "2": {award: [[200000003, 200]]},
              "3": {award: [[200000003, 300]]}
            }
          };
        }
        if(!map.activityConfig["8900201"]){
          map.activityConfig["8900201"] = {name: "账号互通", award: [[200000003, 200], [200000002, 50000]]};
        }
      }
      if(!map.guardBeastBloodConfig){
        Config.addConfig("guardBeastBloodConfig", {
          "1": {id: 1, name: "青龙神血", quality: 5, icon: "200000002", passive_skill: [301101311], attribute: {"1001": 5000, "1002": 400}},
          "2": {id: 2, name: "白虎神血", quality: 6, icon: "200000002", passive_skill: [301101311], attribute: {"1002": 600, "1007": 80}},
          "3": {id: 3, name: "朱雀神血", quality: 6, icon: "200000002", passive_skill: [301101311], attribute: {"1001": 6500, "1004": 60}},
          "4": {id: 4, name: "玄武神血", quality: 6, icon: "200000002", passive_skill: [301101311], attribute: {"1001": 8000, "1003": 500}}
        });
      }
      if(!map.FishingMapConfig || !map.FishingMapConfig.config || !map.FishingMapConfig.config["29400000"]){
        Config.addConfig("FishingMapConfig", {
          general_config: {speed_level: [1, 2, 3], max_power: 100, cost: [200000002, 1000], guide_rsrc: ["cbx_01", "cbx_01", "cbx_01"]},
          config: {
            "29400000": {id: 29400001, public_id: 29400001, name: "灵鲤", type: 1, quality: 3, icon: "200000001", attribute: {"1001": 500}},
            "29400010": {id: 29400011, public_id: 29400011, name: "玄鲲", type: 2, quality: 5, icon: "200000002", attribute: {"1002": 120}},
            "29400020": {id: 29400021, public_id: 29400021, name: "赤龙蛟", type: 3, quality: 6, icon: "200000003", attribute: {"1003": 90}},
            "29400030": {id: 29400031, public_id: 29400031, name: "九霄灵鲲", type: 1, quality: 6, icon: "200000003", attribute: {"1001": 2000}}
          }
        });
      }
      if(!map.fishinggroundConfig || !map.fishinggroundConfig["1"] || map.fishinggroundConfig["1"].produce[0] < 29400000 || !map.fishinggroundConfig["1"].lock_types || !map.fishinggroundConfig["1"].picture){
        Config.addConfig("fishinggroundConfig", {
          "1": {id: 1, name: "碧波浅滩", lv: 1, produce: [29400001, 29400011], icon: "1", picture: "1", lock_types: 1, priority: 1, task_list: [1]},
          "2": {id: 2, name: "沧溟深渊", lv: 10, produce: [29400011, 29400021, 29400031], icon: "2", picture: "2", lock_types: 1, priority: 2, task_list: [2]}
        });
      }
      if(!map.noobtrialConfig || !map.noobtrialConfig.bubble_2 || !map.noobtrialConfig.trial_primary){
        Config.addConfig("noobtrialConfig", {
          bubble_2: {time: 5, dec: ["欢迎来到试炼训练场，点击挑战即可提升实力！", "完成初级训练可解锁中级训练"]},
          trial_primary: {
            "1": {id: 1, title: "初级训练一", dec: "熟悉异兽站位与连击机制", award: [[200000002, 5000]], pass_dec: ""},
            "2": {id: 2, title: "初级训练二", dec: "掌握种族克制与阵法加成", award: [[200000003, 50]], pass_dec: "通关上一关解锁"}
          },
          trial_middle: {
            "1": {id: 1, title: "中级训练一", dec: "应对控制与治疗反制阵容", award: [[200000003, 100]], pass_dec: "通关初级训练开启"},
            "2": {id: 2, title: "中级训练二", dec: "极限爆发演武对决", award: [[200000003, 150]], pass_dec: "通关上一关解锁"}
          }
        });
      }
      if(!map.reputationConfig || !map.reputationConfig["20001"]){
        Config.addConfig("reputationConfig", {
          "10000": {id: 10000, type: 1, name: "凡尘散修", res_id: "house_fame_1", term: 0, dec_1: "", att: {"1001": 1000}, award: [[200000002, 5000]]},
          "20001": {id: 20001, type: 1, name: "仙途初阶", res_id: "house_fame_1", term: 100, dec_1: "", att: {"1001": 2000, "1002": 200}, award: [[200000002, 10000]]},
          "20002": {id: 20002, type: 1, name: "仙途进阶", res_id: "house_fame_2", term: 300, dec_1: "", att: {"1001": 4000, "1002": 400}, award: [[200000003, 50]]},
          "30001": {id: 30001, type: 2, name: "魔道初阶", res_id: "house_fame_3", term: 100, dec_1: "", att: {"1001": 2000, "1002": 200}, award: [[200000002, 10000]]},
          "30002": {id: 30002, type: 2, name: "魔道进阶", res_id: "house_fame_4", term: 300, dec_1: "", att: {"1001": 4000, "1002": 400}, award: [[200000003, 50]]}
        });
      }
      if(!map.hangupAssistantConfig){
        Config.addConfig("hangupAssistantConfig", {
          "1": {id: 1, name: "一键挂机巡游", func: [1], des_award: {des: "自动巡游收益+{0}%", des_dif: "巡游加速"}},
          "2": {id: 2, name: "一键宗族捐献", func: [2], des_award: {des: "每日自动完成宗族捐献", des_dif: "宗族协助"}},
          "3": {id: 3, name: "一键竞技挑战", func: [3], des_award: {des: "自动完成演武场挑战", des_dif: "竞技协助"}}
        });
      }
      if(!map.promoteRoadConfig || !map.promoteRoadConfig["3"] || !map.promoteRoadConfig["1"].des){
        Config.addConfig("promoteRoadConfig", {
          "1": {id: 1, day: 1, level: 1, task: [101, 102], name: "初入山海", des: "初入山海飞升之路", pic: "cbx_01"},
          "2": {id: 2, day: 2, level: 20, task: [201], name: "炼气筑基", des: "炼气筑基境界试炼", pic: "cbx_01"},
          "3": {id: 3, day: 3, level: 40, task: [301], name: "金丹大道", des: "金丹大道圆满飞升", pic: "cbx_01"}
        });
      }
      if(!map.promoteRoadTaskConfig || !map.promoteRoadTaskConfig["1"] || !map.promoteRoadTaskConfig["1"].reward){
        Config.addConfig("promoteRoadTaskConfig", {
          "0": {id: 0, name: "飞升试炼任务", dec: "飞升试炼任务", num: 1, reward: [[200000002, 5000]], award: [[200000002, 5000]]},
          "1": {id: 1, name: "飞升初阶目标", dec: "飞升初阶目标", num: 1, reward: [[200000003, 50]], award: [[200000003, 50]]},
          "2": {id: 2, name: "飞升进阶目标", dec: "飞升进阶目标", num: 1, reward: [[200000003, 100]], award: [[200000003, 100]]},
          "3": {id: 3, name: "飞升圆满目标", dec: "飞升圆满目标", num: 1, reward: [[200000003, 150]], award: [[200000003, 150]]},
          "101": {id: 101, name: "通关主线第1关", dec: "通关主线第1关", num: 1, reward: [[200000003, 100]], award: [[200000003, 100]]},
          "102": {id: 102, name: "升级任意异兽至10级", dec: "升级任意异兽至10级", num: 1, reward: [[200000002, 10000]], award: [[200000002, 10000]]},
          "201": {id: 201, name: "异兽战力达到50000", dec: "异兽战力达到50000", num: 1, reward: [[200000003, 200]], award: [[200000003, 200]]},
          "301": {id: 301, name: "参与一次竞技挑战", dec: "参与一次竞技挑战", num: 1, reward: [[200000003, 200]], award: [[200000003, 200]]}
        });
      }
      if(!map.kingsObjectTypeConfig){
        Config.addConfig("kingsObjectTypeConfig", {
          "1": {id: 1, type: 1, name: "上古遗迹", discover_1: "点击探索", discover_2: "已探索完成", story: 1},
          "2": {id: 2, type: 2, name: "妖兽巢穴", discover_1: "点击挑战", discover_2: "已清理巢穴", story: 1}
        });
      }
      if(!map.kingsheroConfig){
        Config.addConfig("kingsheroConfig", {
          "1": {id: 1, role_id: 12010205, level: 60, star: 5, fixed: 1},
          "2": {id: 2, role_id: 12010105, level: 60, star: 5, fixed: 0}
        });
      }
      if(!map.kingsplotConfig){
        Config.addConfig("kingsplotConfig", {
          plot: {
            "1": {id: 1, content: [{name: "山海引导", txt: "前方发现上古遗迹，请道友探索！"}]}
          }
        });
      }
      if(!map.EmojiConfig){
        Config.addConfig("EmojiConfig", {
          "1": {id: 1, group: 1, input: "01", name: "开心", order: 1, icon: "emo_1"},
          "2": {id: 2, group: 1, input: "02", name: "大笑", order: 2, icon: "emo_2"},
          "3": {id: 3, group: 1, input: "03", name: "抱拳", order: 3, icon: "emo_3"},
          "4": {id: 4, group: 1, input: "04", name: "加油", order: 4, icon: "emo_4"}
        });
      }
      if(!map.basicsTextConfig) Config.addConfig("basicsTextConfig", {config: {}});
      if(map.basicsTextConfig){
        map.basicsTextConfig.config = map.basicsTextConfig.config || {};
        if(!map.basicsTextConfig.config.quality_text){
          map.basicsTextConfig.config.quality_text = {"1": "凡品", "2": "良品", "3": "珍品", "4": "极品", "5": "仙品", "6": "神品", "7": "鸿蒙"};
        }
        if(!map.basicsTextConfig.config.text_1){
          map.basicsTextConfig.config.text_1 = {"1": "凡品", "2": "良品", "3": "珍品", "4": "极品", "5": "仙品", "6": "神品", "7": "鸿蒙"};
        }
        if(!map.basicsTextConfig.config.color_1){
          map.basicsTextConfig.config.color_1 = {"1": "ffffff", "2": "62ff62", "3": "54c3ff", "4": "d47bff", "5": "ffb84d", "6": "ff5757", "7": "ffe169"};
        }
        if(!map.basicsTextConfig.config.text_2){
          map.basicsTextConfig.config.text_2 = {"1": "全队", "2": "异兽", "3": "仙侣"};
        }
      }
      if(!map.antiqueConfig || !map.antiqueConfig.config || !map.antiqueConfig.config.show_degree || !map.antiqueConfig.config.limit_dec){
        Config.addConfig("antiqueConfig", {
          coeff: {
            "1": {id: 1, quality: 3, name: "凡品", coeff: 100},
            "2": {id: 2, quality: 5, name: "珍品", coeff: 200}
          },
          config: {cost: [200000003, 50], max_num: 10, open_lv: 1, show_degree: {"1": [1, 0], "2": [2, 1]}, limit_dec: {"1": "凡品古宝", "2": "珍品古宝"}},
          curio: {
            "1": {id: 1, name: "青铜古鼎", quality: 5, limit: 0, icon: "200000002", attribute: {"1001": 2000}},
            "2": {id: 2, name: "神农玉璧", quality: 6, limit: 1, icon: "200000003", attribute: {"1002": 300}},
            "175000100": {id: 175000100, name: "青铜古鼎", quality: 5, limit: 0, icon: "175000100", attribute: {"1001": 2000}},
            "175000200": {id: 175000200, name: "神农玉璧", quality: 6, limit: 1, icon: "175000200", attribute: {"1002": 300}}
          }
        });
      }
      if(!map.skinCalledConfig){
        var skinCallTier = {
          "1": {id: 1, cost: [[200000003, 200]], drop_id: 1, name: "天机寻皮"}
        };
        Config.addConfig("skinCalledConfig", {
          "1": skinCallTier,
          "2": skinCallTier,
          "fs_1": skinCallTier
        });
      }
      if(!map.skinchestConfig){
        var skinChestTier = {
          "1": {id: 1, num: 10, award: [[200000003, 100]]},
          "2": {id: 2, num: 30, award: [[200000003, 300]]},
          "3": {id: 3, num: 60, award: [[200000003, 500]]}
        };
        Config.addConfig("skinchestConfig", {
          "1": skinChestTier,
          "101": skinChestTier
        });
      }
      if(!map.limitpartnerConfig){
        Config.addConfig("limitpartnerConfig", {
          "901": {id: 901, partner_id: 12010205, name: "限定相柳"},
          "902": {id: 902, partner_id: 12010105, name: "限定鬼车"}
        });
      }
      if(!map.onhookmapPromoteConfig){
        Config.addConfig("onhookmapPromoteConfig", {
          head_max_scale: 120,
          head_min_scale: 80,
          open_day: 1,
          player_move_area: [100, 100, 600, 600],
          player_move_speed: 180,
          player_skill: [1]
        });
      }
      if(!map.onhookmapPromoteMonsterConfig){
        Config.addConfig("onhookmapPromoteMonsterConfig", {
          "1": {id: 1, name: "荒原小妖", skill: [1], life: 10000, scale: 100, refresh_time: 5}
        });
      }
      if(!map.onhookmapPromoteSkillConfig){
        Config.addConfig("onhookmapPromoteSkillConfig", {
          "1": {id: 1, name: "灵息斩", distance: 120, cast_time: 500}
        });
      }
      if(!map.serverNameConfig){
        Config.addConfig("serverNameConfig", {
          client: {"1": "本地一区", "001": "本地一区", "101": "本地一区", "2": "本地二区"}
        });
      }
      if(!map.shareConfig){
        Config.addConfig("shareConfig", {
          share_open: {"1": 0, local: 0},
          screenshot_dec: {"12": "山海夜行精彩瞬间", "15": "我的山海异兽录"},
          share_dec: {"1": "一起来玩山海夜行！"},
          share_dec_help: {"1": "请道友助我一臂之力！"},
          share_dec_invite: {"1": "邀你共游山海世界！"},
          share_itme: {"1": [[200000003, 100]]},
          share_itme_open: {"1": 1}
        });
      }
      if(!map.TravelConfig){
        var travelShop = {recharge_1: {"1": {id: 1, award: [[200000003, 100]]}}};
        Config.addConfig("TravelConfig", {
          config: {"1": {id: 1, name: "云游商路", prize_id: "prize_1"}},
          prize: {"1": {id: 1, award: [[200000003, 100]]}},
          shop: {"1": {"1": travelShop, "2": travelShop}},
          point: {"1": {"1": {id: 1, img: "cbx_01", coordinate: [200, 400]}}}
        });
      }
      if(!map.EnlightenConfig){
        var _enlUp = {};
        for(var _el = 1; _el <= 20; _el++){
          _enlUp[String(_el)] = {
            level: _el,
            cost: [[200000002, _el * 1000]],
            base_add: {"1001": _el * 1000, "1002": _el * 200},
            entry_num: 4,
            limit_num: _el * 100,
            limit_star: _el,
            quality: {"2": "40%", "3": "30%", "4": "20%", "5": "10%"},
            attr: {"1001": _el * 1000}
          };
        }
        Config.addConfig("EnlightenConfig", {
          config: {
            color: {"1": 0xffffff, "2": 0x4aef42, "3": 0x4da6ff, "4": 0xc06eff, "5": 0xff9933, "6": 0xff4444},
            auto_quality: {"1": "普通", "2": "精良", "3": "稀有", "4": "史诗", "5": "传说", "6": "神话"},
            auto_attr: ["1001", "1002", "1003", "1004"],
            cond_desc: "需神兵星级达到要求解锁",
            auto_cond: 1,
            use_item: [200000002, 1000],
            lock_item: 200000002,
            lock_item_num: [100, 200, 300],
            lock_lv: 1
          },
          update: _enlUp,
          attr: {
            "1": {id: 1, hole: 1, lock_lv: 1, quality: 2, color: 0x4aef42, attr: "1001", value: 200},
            "2": {id: 2, hole: 2, lock_lv: 1, quality: 3, color: 0x4da6ff, attr: "1002", value: 160},
            "3": {id: 3, hole: 3, lock_lv: 1, quality: 4, color: 0xc06eff, attr: "1003", value: 140},
            "4": {id: 4, hole: 4, lock_lv: 1, quality: 5, color: 0xff9933, attr: "1004", value: 100}
          }
        });
      }
      if(!map.BehaviorConfig){
        Config.addConfig("BehaviorConfig", {ads: {}, gift: {}, order: {}});
      }
      if(!map.newStrategyConfig || !map.newStrategyConfig["1"] || !map.newStrategyConfig["1"]["1"]){
        Config.addConfig("newStrategyConfig", {
          "1": {
            "1": {name: "异兽升级", dec: "提升上阵异兽等级大幅增强基础属性", jump_type: 1, jump: "PARTNER_INFO_PAGE"},
            "2": {name: "装备强化", dec: "穿戴并强化高品质装备提升战力", jump_type: 1, jump: "PARTNER_INFO_PAGE"},
            "3": {name: "神器养成", dec: "解锁与强化山海神器获得全局加成", jump_type: 2, jump: "SHENQI_MAIN_WINDOW"},
            "4": {name: "法阵进阶", dec: "培养战阵等级与星级增强全队属性", jump_type: 2, jump: "FORMATION_MAIN_WINDOW"}
          },
          "2": {
            "1": {name: "灵石", dec: "异兽升级与强化必备基础资源", icon: 200000002, list: []},
            "2": {name: "仙玉", dec: "商城兑换与抽卡通用高级货币", icon: 200000003, list: []},
            "3": {name: "异兽经验", dec: "提升异兽等级的主要经验材料", icon: 200000009, list: []}
          },
          "3": {
            "1": {name: "新手开荒阵容", lv: 1, type: 1}
          },
          "4": {
            "1": {name: "妖族爆发阵容", lv: 1, type: 1}
          },
          "5": {
            "1": {name: "如何快速提升战力？", dec: "优先培养主力异兽等级、星级与装备，并激活神器与法阵加成。"},
            "2": {name: "如何获取更多异兽？", dec: "可通过孵化召唤、主线推进与活动福利免费获取异兽。"}
          }
        });
      }
      if(!map.gameCurrencyConfig){
        Config.addConfig("gameCurrencyConfig", {
          list: {},
          adToMiniGame: {},
          award: {"1": {"1": [[200000003, 50]]}}
        });
      }
      if(!map.itemType55Config){
        Config.addConfig("itemType55Config", {
          general_config: {effect: "500000890_db", icon_id: "500000890_db", open_lv: 1},
          config: {"1": {id: 1, time: 86400}},
          "1_label": {
            "1": {award: 200000003, quantity: 100},
            "2": {award: 200000002, quantity: 20000},
            "3": {award: 201000002, quantity: 20}
          }
        });
      }
      if(!map.resLocalConfig){
        Config.addConfig("resLocalConfig", {});
      }
      // 13 张活动/入口兜底表 + 补充关联表
      var extraSafeConfigs = {
        "ActAnniversaryConfig": {"1": {id: 1, maps: {"1": "map_01"}}},
        "DlcConfig": {"1": {id: 1, name: "山海初境", open_day: 1, son_dlc: {"1": {id: 1, name: "初入山海"}}}},
        "DunhuangConfig": {"1": {"1": {reward_id: 200000003, reward_num: 100}}},
        "DunhuangRukouConfig": {"1": {id: 1, name: "敦煌秘境"}},
        "EventPrizePoolConfig": {"1": {"1": {award_chose: [[200000003, 100]], big_prize: 200000003}}},
        "GuardConfig": {checkpoint: {"1": {id: 1, level: 1, fight: "1"}}},
        "InaugurateConfig": {wish: {"1": {id: 1, name: "新春祈愿"}}, task: {"1": {id: 1, name: "新春任务"}}},
        "LittleRaccoonConfig": {general_config: {dec: "山海盲盒惊喜好礼", tip: "在盲盒中开出了", picture: {}}},
        "ScrapingConfig": {award: {}, info: {}},
        "SgentranceConfig": {picture: "cbx_01", btn_server: false, scene: {}, animation: {stage: {"1": {id: 1, name: "初境"}}}},
        "act4200100Config": {general_config: {effect: "500000890_db"}, config: {}},
        "act9050200Config": {general_config: {effect: "500000890_db"}, config: {}},
        "activityDateConfig": {activity_list: {}},
        "activityLinkSkinConfig": {"1": {id: 1, activity_config: "MonopolyConfig"}},
        "dadianGameConfig": {dot: {}},
        "filterTextXiaoyouxiConfig": {filter: []},
        "trialConfig": {"1": {id: 1, guide: 0, module: []}},
        "xmxbckConfig": {bkck: {"1": {id: 1, name: "仙魔宝库"}}, theme: {}}
      };
      for(var exk in extraSafeConfigs){
        if(!map[exk]) Config.addConfig(exk, extraSafeConfigs[exk]);
      }
      if(map.thegangraceConfig){
        map.thegangraceConfig.open_lv = 1;
        map.thegangraceConfig.world_lv = 1;
        map.thegangraceConfig.first_openday = 0;
        map.thegangraceConfig.notice_day = 0;
        map.thegangraceConfig.challenge_time = ["0", "86400"];
        if((map.thegangraceConfig.free_number || 0) < 5) map.thegangraceConfig.free_number = 5;
      }
      if(map.serviceteampvpConfig){
        map.serviceteampvpConfig.open_lv = 1;
        map.serviceteampvpConfig.team_time = [1, 2, 3, 4, 5, 6, 7];
        map.serviceteampvpConfig.team_opentime = 0;
        map.serviceteampvpConfig.team_continued_time = 86400;
        map.serviceteampvpConfig.battle_time = [1, 2, 3, 4, 5, 6, 7];
        map.serviceteampvpConfig.battle_opentime = 0;
        map.serviceteampvpConfig.battle_continued_time = 86400;
        map.serviceteampvpConfig.join_lv = [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1];
        map.serviceteampvpConfig.join_fighting_capacity = [0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0];
      }
      if(map.guildRallyingConfig){
        map.guildRallyingConfig.open_lv = 1;
        map.guildRallyingConfig.open_week = [1, 2, 3, 4, 5, 6, 7];
        map.guildRallyingConfig.open_time = ["0", "86400"];
        map.guildRallyingConfig.astrict_time = ["0", "86400"];
      }
      if(map.rechargeConfig){
        if(!map.rechargeConfig["102"]) map.rechargeConfig["102"] = {name: "荣耀月卡", goods_name: "荣耀月卡", reckon: 1, money: 30, money_wx: 30, award: 300, goods_count: 1, props: [[200000003, 300]], icon: 25};
        if(!map.rechargeConfig["199"]) map.rechargeConfig["199"] = {name: "至尊月卡", goods_name: "至尊月卡", reckon: 1, money: 68, money_wx: 68, award: 680, goods_count: 1, props: [[200000003, 680]], icon: 25};
        if(!map.rechargeConfig["317"]) map.rechargeConfig["317"] = {name: "每日首充", goods_name: "每日首充", reckon: 1, money: 12, money_wx: 12, award: 120, goods_count: 1, props: [[200000003, 150], [201000005, 1], [203000002, 1], [201000007, 100]], icon: 25};
        Object.keys(map.rechargeConfig).forEach(function(rck){
          var rce = map.rechargeConfig[rck];
          if(rce && typeof rce === 'object'){
            if(!rce.goods_name) rce.goods_name = rce.name || "仙玉";
            if(!rce.goods_count) rce.goods_count = rce.award || 60;
          }
        });
      }
      if(map.activityConfig){
        var ac9002 = map.activityConfig["9000002"];
        if(ac9002 && typeof ac9002 === 'object'){
          var pLen = ac9002.price ? Object.keys(ac9002.price).length : 4;
          if(!Array.isArray(ac9002.jump) || ac9002.jump.length < pLen){
            ac9002.jump = [12041405, 12041005, 12041405, 12041405];
          }
          if(!Array.isArray(ac9002.effect) || ac9002.effect.length < pLen){
            ac9002.effect = [0, 0, 0, 0];
          }
          if(!Array.isArray(ac9002.main_graph) || ac9002.main_graph.length < pLen){
            ac9002.main_graph = [0, 0, 0, 0];
          }
          if(!Array.isArray(ac9002.bubble) || ac9002.bubble.length < pLen){
            ac9002.bubble = ["", "", "", ""];
          }
        }
        var ac9003 = map.activityConfig["9000003"];
        if(ac9003 && typeof ac9003 === 'object' && !Array.isArray(ac9003.label_dec)){
          var origAw = Array.isArray(ac9003.reward) ? ac9003.reward : [[200000003, 150], [201000005, 1], [203000002, 1], [201000007, 100]];
          var origPic = (typeof ac9003.picture === 'string' && ac9003.picture) ? ac9003.picture : "ms_9000003";
          ac9003.label_dec = ["每日首充", "累充30元", "累充68元"];
          ac9003.picture = [origPic, origPic, origPic];
          ac9003.amount = {"1": 12, "2": 30, "3": 68};
          ac9003.reward = {
            "1": origAw,
            "2": [[200000003, 300], [203000002, 3], [201000002, 300]],
            "3": [[200000003, 680], [203000007, 1], [203000002, 5]]
          };
        }
        ["9900105", "9900106"].forEach(function(wk){
          var acw = map.activityConfig[wk];
          if(acw && acw.recharge_grade && acw.recharge_grade["1"] && acw.recharge_grade["1"].recharge_id){
            acw.recharge_grade = {"1": acw.recharge_grade};
          }
        });
      }
      if(map.welfareConfig && map.welfareConfig.prerogative){
        if(!map.welfareConfig.prerogative.meirili){
          map.welfareConfig.prerogative.meirili = {limit_lv: 1, award: [[200000003, 50]]};
        }
        if(!map.welfareConfig.prerogative.shop) map.welfareConfig.prerogative.shop = {};
        if(!map.welfareConfig.prerogative.shop["5"]){
          map.welfareConfig.prerogative.shop["5"] = {
            id: 5, name: "神器天机特权礼包", limit: 1, cost_type: 0,
            cost: [200000003, 30], recharge_id: 302,
            award: [[200000003, 500], [200000002, 50000]]
          };
        }
        if(!map.welfareConfig.prerogative.shop["6"]){
          map.welfareConfig.prerogative.shop["6"] = {
            id: 6, name: "珍宝阁特权礼包", limit: 1, limit_type: 2, day: 30, cost_type: 0,
            cost: [200000003, 30], recharge_id: 624,
            award: [[200000003, 500], [200000002, 50000]]
          };
        }
        if(!Array.isArray(map.welfareConfig.prerogative.sort) || !map.welfareConfig.prerogative.sort.length){
          map.welfareConfig.prerogative.sort = [1, 2, 3];
        }
        if(!Array.isArray(map.welfareConfig.prerogative.sort_open) || !map.welfareConfig.prerogative.sort_open.length){
          map.welfareConfig.prerogative.sort_open = ["0", "0", "0"];
        }
      }
      if(map.guildConfig && map.guildConfig.active && map.guildConfig.active.boss){
        var _gb = map.guildConfig.active.boss;
        if(!_gb.chapter) _gb.chapter = {};
        for(var _ci=1; _ci<=20; _ci++){
          var _ck = String(_ci);
          if(!_gb.chapter[_ck]) _gb.chapter[_ck] = {chapter: _ci, chapter_name: "洪荒秘境" + _ci, chapter_img: "act_3001301", level_limit: 1, chapter_num: 5, chapter_boss: {}};
          var _chObj = _gb.chapter[_ck];
          if(_chObj.chapter === undefined) _chObj.chapter = _ci;
          if(!_chObj.chapter_name) _chObj.chapter_name = "洪荒秘境" + _ci;
          if(!_chObj.chapter_img) _chObj.chapter_img = "act_3001301";
          if(_chObj.level_limit === undefined) _chObj.level_limit = 1;
          if(_chObj.chapter_num === undefined) _chObj.chapter_num = 5;
          if(!_chObj.chapter_boss) _chObj.chapter_boss = {};
          for(var _bi=1; _bi<=5; _bi++){
            if(!_chObj.chapter_boss[String(_bi)] || !_chObj.chapter_boss[String(_bi)].boss_image){
              _chObj.chapter_boss[String(_bi)] = {
                boss_name: "洪荒守卫" + _bi, boss_describe: "宗族位面塔守卫首领",
                boss_image: 12020101, once: [[200000007, 20], [200000002, 20000]],
                kill_award: [200000007, 200], kill_exp: [200000011, 100],
                once_multiple: {"1": 0.2, "2": 0.5}
              };
            }
          }
        }
      }
      if(map.dailyConfig){
        map.dailyConfig.active_cycle_day = map.dailyConfig.active_cycle_day || [[1, 999]];
        map.dailyConfig.active_picture_day = map.dailyConfig.active_picture_day || [""];
        if(!map.dailyConfig.bokwon_task || Object.keys(map.dailyConfig.bokwon_task).length === 0){
          map.dailyConfig.bokwon_task = {
            "1": {dec: "历史最高战力达到5万", maximum: 50000, link: "LEADER_WINDOW", award: [[200000003, 100], [200000002, 50000]]},
            "2": {dec: "历史最高战力达到15万", maximum: 150000, link: "LEADER_WINDOW", award: [[200000003, 150], [201000002, 50]]},
            "3": {dec: "历史最高战力达到30万", maximum: 300000, link: "LEADER_WINDOW", award: [[200000003, 200], [203000002, 1]]},
            "4": {dec: "历史最高战力达到60万", maximum: 600000, link: "LEADER_WINDOW", award: [[200000003, 300], [203000002, 2]]},
            "5": {dec: "历史最高战力达到100万", maximum: 1000000, link: "LEADER_WINDOW", award: [[200000003, 500], [203000002, 3]]},
            "6": {dec: "历史最高战力达到200万", maximum: 2000000, link: "LEADER_WINDOW", award: [[200000003, 800], [203000007, 1]]},
            "7": {dec: "历史最高战力达到500万", maximum: 5000000, link: "LEADER_WINDOW", award: [[200000003, 1200], [203000007, 2]]},
            "8": {dec: "历史最高战力达到1000万", maximum: 10000000, link: "LEADER_WINDOW", award: [[200000003, 2000], [203000007, 3]]}
          };
        }
        if(map.dailyConfig.active){
          if(!map.dailyConfig.active_1) map.dailyConfig.active_1 = map.dailyConfig.active;
          if(!map.dailyConfig.active_2) map.dailyConfig.active_2 = map.dailyConfig.active;
          if(!map.dailyConfig.active_3) map.dailyConfig.active_3 = map.dailyConfig.active;
        }
      }
      if(map.interfacelistConfig){
        map.interfacelistConfig.lilian_environment_effect = map.interfacelistConfig.lilian_environment_effect || {show_effect_1: "500000060", show_effect_2: "500000060"};
        if(map.interfacelistConfig.lilian){
          if(map.interfacelistConfig.lilian["4"]) map.interfacelistConfig.lilian["4"].open = "1";
          if(map.interfacelistConfig.lilian["6"]) map.interfacelistConfig.lilian["6"].open = "1";
          if(map.interfacelistConfig.lilian["7"]){
            map.interfacelistConfig.lilian["7"].open = "1";
            if(!map.interfacelistConfig.lilian["7"].sub){
              map.interfacelistConfig.lilian["7"].sub = {
                "1": {jump: "TAICHU_MAIN_WINDOW", open: "1", dec: "封神试炼", show_award: [201000015, 200000002]},
                "2": {jump: "BLACK_HAND_WINDOW", open: "1", dec: "九重天劫", show_award: [201000015, 200000002]},
                "3": {jump: "ALTAR_CHANGE_WINDOW", open: "1", dec: "神位挑战", show_award: [201000015, 200000002]},
                "4": {jump: "ARMY_GUARD_WINDOW", open: "1", dec: "天兵神卫", show_award: [201000015, 200000002]}
              };
            }
          }
          if(map.interfacelistConfig.lilian["8"]) map.interfacelistConfig.lilian["8"].open = "1";
        }
        if(map.interfacelistConfig.kuafu){
          if(map.interfacelistConfig.kuafu["1"]){
            map.interfacelistConfig.kuafu["1"].open = "1";
            map.interfacelistConfig.kuafu["1"].guild_lv = 1;
          }
          if(map.interfacelistConfig.kuafu["2"]) map.interfacelistConfig.kuafu["2"].open = "1";
          if(map.interfacelistConfig.kuafu["3"]) map.interfacelistConfig.kuafu["3"].open = "1";
          if(map.interfacelistConfig.kuafu["4"]) map.interfacelistConfig.kuafu["4"].open = "1";
        }
      }
      if(map.personAthleticsConfig){
        if(!map.personAthleticsConfig.stage_award){
          map.personAthleticsConfig.stage_award = {"1000":[[200000002,50000]],"1200":[[200000003,100]],"1500":[[200000013,300]],"2000":[[203000003,3]],"2500":[[203000005,1]]};
        }
        if(!map.personAthleticsConfig.stage_award_fly){
          map.personAthleticsConfig.stage_award_fly = map.personAthleticsConfig.stage_award;
        }
      }
      if(map.dailylevelsConfig){
        var dl = map.dailylevelsConfig;
        if(!Array.isArray(dl.fs_daily) || !dl.fs_daily.length){
          dl.fs_daily = ["1", "2", "3"];
        }
        for(var dk in dl){
          if(!dl[dk] || typeof dl[dk] !== 'object' || !dl[dk].list) continue;
          if(!dl[dk].stage_award){
            dl[dk].stage_award = {"2":[[200000002,50000]],"4":[[200000002,100000]],"6":[[200000003,50]],"8":[[200000003,100]]};
          }
          if(!dl[dk].picture) dl[dk].picture = "day_bg_1";
          for(var sk in dl[dk].list){
            if(dl[dk].list[sk] && !dl[dk].list[sk].name) dl[dk].list[sk].name = "第" + sk + "关";
          }
        }
      }
      // ---- Round 14 Track A: 收官补齐活动与传记配置兜底 ----
      if(map.activityConfig){
        if(!Array.isArray(map.activityConfig.czlb_list)){
          map.activityConfig.czlb_list = [9999999];
        }
        if(!Array.isArray(map.activityConfig.hidden_iocn)){
          map.activityConfig.hidden_iocn = [];
        }
        if(!map.activityConfig.activity_hide){
          map.activityConfig.activity_hide = {};
        }
        if(!map.activityConfig.guide){
          map.activityConfig.guide = {};
        }
        if(!map.activityConfig["3001000"]){
          map.activityConfig["3001000"] = {
            id: 3001000, name: "绝世仙尊", picture: "cbx_01",
            dec: ["绝世仙尊限时盛典，豪礼领不停", 201920001], list: []
          };
        }
        if(!map.activityConfig["4220101"]){
          map.activityConfig["4220101"] = {
            id: 4220101, name: "仙魔神殿", picture: "cbx_01", label: {}
          };
        }
        ["8014004", "8014005"].forEach(function(abId){
          if(!map.activityConfig[abId]){
            map.activityConfig[abId] = {
              id: Number(abId), name: "年度助力", picture: "cbx_01",
              share_c: [], label: {"1": {id: 1, name: "助力豪礼", award: [[200000003, 100]]}}
            };
          }else if(!Array.isArray(map.activityConfig[abId].share_c)){
            map.activityConfig[abId].share_c = [];
          }
        });
        if(!map.activityConfig["8800001"]){
          map.activityConfig["8800001"] = {
            id: 8800001, name: "鸿运红包", receive: [1, 2],
            label: {
              "1": {id: 1, name: "初遇红包", dec: "登录即可领取初遇红包", cash: 10, money: 10, award: [[200000003, 100]]},
              "2": {id: 2, name: "进阶红包", dec: "进阶达成领取鸿运红包", cash: 50, money: 50, award: [[200000003, 200]]}
            }
          };
        }else if(!Array.isArray(map.activityConfig["8800001"].receive)){
          map.activityConfig["8800001"].receive = [1, 2];
        }
        if(!map.activityConfig["8010401"]){
          map.activityConfig["8010401"] = {
            id: 8010401, name: "一元夺宝", picture: "cbx_01",
            label: {
              "1": {id: 1, relax_time: 60, award: [[200000003, 200]]},
              "2": {id: 2, relax_time: 60, award: [[200000003, 300]]}
            }
          };
        }
        ["3100304", "3100350"].forEach(function(tmId){
          if(!map.activityConfig[tmId]){
            var _tmCids = [200000002, 200000002, 200000003, 201000002, 200000002, 200000003, 201000002, 200000002, 200000003, 200000002];
            var _tmNums = [50000, 60000, 100, 200, 80000, 150, 300, 100000, 200, 120000];
            map.activityConfig[tmId] = {
              id: Number(tmId), name: "天命宝库", picture: "cbx_01",
              image_left: "", image_right: "", cost_time: 10,
              cost: [200000003, 100], diamond_cost: [200000003, 100],
              outer: {
                big_prize: [200000003], big_prize_num: [500],
                award: _tmCids.slice(), award_num: _tmNums.slice(), big_subscript: 0
              },
              inside: {
                big_prize: [200000003], big_prize_num: [800],
                award: _tmCids.slice(), award_num: _tmNums.slice(), big_subscript: 0
              },
              label: {}
            };
          }
        });
        ["9931002", "9931003"].forEach(function(mbId){
          if(!map.activityConfig[mbId]){
            map.activityConfig[mbId] = {
              id: Number(mbId), name: "成长目标", picture: "cbx_01", picture_di: "cbx_01",
              item: 200000003,
              bonus_points: {
                "20": [[200000002, 20000]],
                "40": [[200000002, 50000]],
                "60": [[200000003, 100]],
                "80": [[200000003, 200]],
                "100": [[200000003, 500]]
              },
              ability: {
                "1": {name: "基础成长", "1": {id: 1, dec: "提升异兽等级", stage: {"1": {dec: "提升异兽等级", reward: [[200000002, 10000]]}}, award: [[200000002, 10000]]}},
                "2": {name: "战力飞升", "1": {id: 1, dec: "提升总战力", stage: {"1": {dec: "提升总战力", reward: [[200000003, 100]]}}, award: [[200000003, 100]]}}
              }
            };
          }
        });
      }
      if(map.titleConfig && map.propConfig){
        Object.keys(map.titleConfig).forEach(function(tk){
          var tr = map.titleConfig[tk];
          if(tr && tr.condition && map.propConfig[String(tr.condition)] && !map.propConfig[String(tr.condition)].title_id){
            map.propConfig[String(tr.condition)].title_id = Number(tk) || tk;
          }
        });
      }
      if(!map.zhuanjiConfig) Config.addConfig("zhuanjiConfig", {});
      if(map.partnerConfig && map.zhuanjiConfig){
        for(var zjCid in map.partnerConfig){
          if(!map.zhuanjiConfig[zjCid]){
            map.zhuanjiConfig[zjCid] = {
              monster_word: "山海洪荒异兽传记，集齐图鉴解锁仙玉豪礼。",
              monster_word2: "",
              pinyin: "",
              reward: [[200000003, 50]]
            };
          }
        }
      }
      if(window.URLManager && URLManager.getFightIconURL && !URLManager.__fightIconPatched){
        URLManager.__fightIconPatched = true;
        var _origFightIcon = URLManager.getFightIconURL.bind(URLManager);
        URLManager.getFightIconURL = function(n){
          if(n == null || String(n).indexOf('undefined') >= 0) n = 'zyzh_g';
          return _origFightIcon(n);
        };
      }
      if(window.HouseWorkWindow && HouseWorkWindow.prototype && HouseWorkWindow.prototype.onClick && !HouseWorkWindow.prototype.__hwPatched){
        HouseWorkWindow.prototype.__hwPatched = true;
        var _origHwClick = HouseWorkWindow.prototype.onClick;
        HouseWorkWindow.prototype.onClick = function(t){
          if(t < 2){
            if(this.count > 0){
              if(window.SoundManager && SoundManager.instance) SoundManager.instance.playEffect("house_work");
              if(window.ProxyManager && ProxyManager.instance && ProxyManager.instance.houseProxy){
                ProxyManager.instance.houseProxy.reqHouseWorkChoose(t);
              }
            }else if(window.TipsManager && TipsManager.instance){
              TipsManager.instance.addTips("暂不可选择事务");
            }
            return;
          }
          return _origHwClick.apply(this, arguments);
        };
      }
      if(window.MainView && MainView.prototype && MainView.prototype.setXLEggShow && !MainView.prototype.__xlEggPatched){
        MainView.prototype.__xlEggPatched = true;
        var _origSetXLEgg = MainView.prototype.setXLEggShow;
        MainView.prototype.setXLEggShow = function(){
          if(!this.modelBtnList || !this.modelBtnList[20003]) return;
          return _origSetXLEgg.apply(this, arguments);
        };
      }
      if(window.StrikeBottomView && StrikeBottomView.prototype && StrikeBottomView.prototype.checkSuperRecharge && !StrikeBottomView.prototype.__superRechargePatched){
        StrikeBottomView.prototype.__superRechargePatched = true;
        var _origCheckSuper = StrikeBottomView.prototype.checkSuperRecharge;
        StrikeBottomView.prototype.checkSuperRecharge = function(){
          try{
            var a = window.Config && window.ACTID ? Config.getActConfigById(ACTID.CHAOZHI_RECHARGE) : null;
            if(!a || !a.server_default || !a[a.server_default] || a[a.server_default].point === undefined) return;
            return _origCheckSuper.apply(this, arguments);
          }catch(e){}
        };
      }
      if(window.JiujieRedbagView && JiujieRedbagView.prototype && JiujieRedbagView.prototype.updateData && !JiujieRedbagView.prototype.__redbagInfoPatched){
        JiujieRedbagView.prototype.__redbagInfoPatched = true;
        var _origRedbagUpdate = JiujieRedbagView.prototype.updateData;
        JiujieRedbagView.prototype.updateData = function(){
          if(this.data && this.data.info){
            var raw = this.data.info;
            this.data.info = {
              redbag_1: Array.isArray(raw.redbag_1) ? raw.redbag_1 : [],
              redbag_2: Array.isArray(raw.redbag_2) ? raw.redbag_2 : [],
              msg: raw.msg
            };
          }
          return _origRedbagUpdate.apply(this, arguments);
        };
      }
      if(window.ZhaoHuanPartnerItem && ZhaoHuanPartnerItem.prototype && ZhaoHuanPartnerItem.prototype.setCircleMask && !ZhaoHuanPartnerItem.prototype.__circleMaskPatched){
        ZhaoHuanPartnerItem.prototype.__circleMaskPatched = true;
        var _origSetCircleMask = ZhaoHuanPartnerItem.prototype.setCircleMask;
        ZhaoHuanPartnerItem.prototype.setCircleMask = function(t, e){
          try{
            var hc = window.Config && Config.getHeadConfigById ? Config.getHeadConfigById(t) : null;
            if(!hc || !hc.icon) t = 60000003;
          }catch(err){ t = 60000003; }
          return _origSetCircleMask.call(this, t, e);
        };
      }
      if(window.MainCityButton && MainCityButton.prototype && MainCityButton.prototype.setData && !MainCityButton.prototype.__noDebugMaskPatched){
        MainCityButton.prototype.__noDebugMaskPatched = true;
        var _origMCBSetData = MainCityButton.prototype.setData;
        MainCityButton.prototype.setData = function(t){
          if(t && t.layout_debug) t.layout_debug = 0;
          var r = _origMCBSetData.apply(this, arguments);
          if(this.btnMask) this.btnMask.alpha = 0;
          return r;
        };
      }
      if(window.LayerManager && LayerManager.instance && LayerManager.instance.mainView && LayerManager.instance.mainView.modelBtnList){
        var mbl = LayerManager.instance.mainView.modelBtnList;
        for(var mbk in mbl){
          if(mbl[mbk] && mbl[mbk].btnMask && mbl[mbk].btnMask.alpha !== 0) mbl[mbk].btnMask.alpha = 0;
        }
      }
      if(window.SoundManager && SoundManager.prototype && SoundManager.prototype.setMusicOn && !SoundManager.prototype.__bgmSetOnPatched){
        SoundManager.prototype.__bgmSetOnPatched = true;
        var _origSetMusicOn = SoundManager.prototype.setMusicOn;
        SoundManager.prototype.setMusicOn = function(on){
          try{
            var ctx = window.egret && egret.web && egret.web.WebAudioDecode ? egret.web.WebAudioDecode.ctx : null;
            if(on && ctx && ctx.state === 'suspended' && ctx.resume) ctx.resume();
          }catch(e){}
          var r = _origSetMusicOn.apply(this, arguments);
          try{
            if(on && !this.currMusicName && window.GlobalUtils && GlobalUtils.playmainbgMusic){
              if(window.GameCache && GameCache.RoleCache) GameCache.RoleCache.isNoSound = null;
              GlobalUtils.playmainbgMusic();
            }
          }catch(e){}
          return r;
        };
      }
      if(!window.__bgmUnlockInstalled){
        window.__bgmUnlockInstalled = true;
        var ensureBgmAfterGesture = function(){
          try{
            if(window.egret && egret.web && egret.web.WebAudioDecode){
              if(!egret.web.WebAudioDecode.ctx && egret.web.WebAudioDecode.initAudioContext){
                try{ egret.web.WebAudioDecode.initAudioContext(); }catch(e){}
              }
              var ctx = egret.web.WebAudioDecode.ctx;
              var startOrReplay = function(){
                try{
                  if(!window.SoundManager || !SoundManager.instance || !SoundManager.instance.soundMusic) return;
                  if(window.GameCache && GameCache.RoleCache && GameCache.RoleCache.musicKG !== 0){
                    GameCache.RoleCache.isNoSound = null;
                  }
                  if(SoundManager.instance.getMusicOn() != 1) return;
                  if(!SoundManager.instance.currMusicName){
                    if(window.GlobalUtils && GlobalUtils.playmainbgMusic) GlobalUtils.playmainbgMusic();
                  }else if(!SoundManager.instance.soundMusic._soundChannel || !window.__bgmStartedAfterUnlock){
                    if(SoundManager.instance.soundMusic._sound){
                      SoundManager.instance.soundMusic._currPlayName = null;
                      SoundManager.instance.playMusic(SoundManager.instance.currMusicName);
                      window.__bgmStartedAfterUnlock = true;
                    }
                  }
                }catch(e){}
              };
              if(ctx && ctx.state === 'suspended' && ctx.resume){
                ctx.resume().then(startOrReplay, startOrReplay);
              }else{
                startOrReplay();
              }
            }
          }catch(e){}
        };
        window.__ensureBgmAfterGesture = ensureBgmAfterGesture;
        ['pointerdown', 'mousedown', 'touchstart', 'click', 'keydown'].forEach(function(evtName){
          window.addEventListener(evtName, ensureBgmAfterGesture, true);
        });
      }
      if(window.AllTuJianItem && AllTuJianItem.prototype && AllTuJianItem.prototype.setItemData && !AllTuJianItem.prototype.__tjBannerPatched){
        AllTuJianItem.prototype.__tjBannerPatched = true;
        var _origAllTJSetData = AllTuJianItem.prototype.setItemData;
        AllTuJianItem.prototype.setItemData = function(t){
          var r = _origAllTJSetData.apply(this, arguments);
          try{
            var cfg = (t && t.config) || {};
            var box = this.btnItem || this;
            if(this.bg){
              this.bg.source = "partner_show_tj_bg_png";
              this.bg.width = 680;
              this.bg.height = 200;
              this.bg.horizontalCenter = 0;
              this.bg.verticalCenter = 0;
            }
            if(!this.__tjTitle){
              var tLbl = new eui.Label();
              tLbl.size = 34;
              tLbl.bold = true;
              tLbl.textColor = 0xFFE8A3;
              tLbl.stroke = 2;
              tLbl.strokeColor = 0x2A1808;
              tLbl.x = 48;
              tLbl.y = 58;
              tLbl.touchEnabled = false;
              box.addChild(tLbl);
              this.__tjTitle = tLbl;
            }
            this.__tjTitle.text = cfg.name || ("图鉴 " + (cfg.id || ""));
            if(!this.__tjSub){
              var sLbl = new eui.Label();
              sLbl.size = 20;
              sLbl.textColor = 0xDCC9A0;
              sLbl.x = 50;
              sLbl.y = 112;
              sLbl.touchEnabled = false;
              box.addChild(sLbl);
              this.__tjSub = sLbl;
            }
            this.__tjSub.text = cfg.desc || "";
            if(cfg.id == 1 && this.labCount && window.GameCache && GameCache.PartnerCache && GameCache.PartnerCache.getTujianList){
              var tjList = GameCache.PartnerCache.getTujianList() || [];
              var haveArr = GameCache.PartnerCache.allHavePatner || [];
              var ownedCnt = 0;
              for(var hi = 0; hi < tjList.length; hi++){
                if(haveArr.indexOf(Number(tjList[hi].cid)) !== -1) ownedCnt++;
              }
              this.labCount.text = ownedCnt + "/" + tjList.length;
              this.labCount.textColor = 0xFFE8A3;
            }
          }catch(e){}
          return r;
        };
      }
      if(window.FetterItem && FetterItem.prototype && FetterItem.prototype.setItemData && !FetterItem.prototype.__fetterBannerPatched){
        FetterItem.prototype.__fetterBannerPatched = true;
        var _origFetterSetData = FetterItem.prototype.setItemData;
        FetterItem.prototype.setItemData = function(t){
          var r = _origFetterSetData.apply(this, arguments);
          try{
            var cfg = (t && t.config) || {};
            var box = this.btnItem || this;
            if(this.bg){
              this.bg.source = "partner_show_tj_bg_png";
              this.bg.width = 680;
              this.bg.height = 156;
            }
            if(!this.__fetterTitle){
              var ftLbl = new eui.Label();
              ftLbl.size = 30;
              ftLbl.bold = true;
              ftLbl.textColor = 0xFFE8A3;
              ftLbl.stroke = 2;
              ftLbl.strokeColor = 0x2A1808;
              ftLbl.x = 48;
              ftLbl.y = 40;
              ftLbl.touchEnabled = false;
              box.addChild(ftLbl);
              this.__fetterTitle = ftLbl;
            }
            this.__fetterTitle.text = String(cfg.name || "异兽因缘").replace(/LV\\.\\d+$/i, "");
            if(!this.__fetterSub){
              var fsLbl = new eui.Label();
              fsLbl.size = 18;
              fsLbl.textColor = 0xDCC9A0;
              fsLbl.x = 50;
              fsLbl.y = 90;
              fsLbl.touchEnabled = false;
              box.addChild(fsLbl);
              this.__fetterSub = fsLbl;
            }
            this.__fetterSub.text = cfg.attribute_dec || "";
          }catch(e){}
          return r;
        };
      }
      if(window.LeaderWindow && LeaderWindow.prototype && LeaderWindow.prototype.choseSoloFetter && !LeaderWindow.prototype.__soloFetterPatched){
        LeaderWindow.prototype.__soloFetterPatched = true;
        var _origChoseSoloFetter = LeaderWindow.prototype.choseSoloFetter;
        LeaderWindow.prototype.choseSoloFetter = function(t){
          if(t && t.serial_number) this.__lastFetterSerial = t.serial_number;
          return _origChoseSoloFetter.apply(this, arguments);
        };
      }
      if(window.LeaderWindow && LeaderWindow.prototype && LeaderWindow.prototype.getFetterData && !LeaderWindow.prototype.__fetterDataPatched){
        LeaderWindow.prototype.__fetterDataPatched = true;
        var _origGetFetterData = LeaderWindow.prototype.getFetterData;
        LeaderWindow.prototype.getFetterData = function(t){
          if(t && this.sortCarIdx && !this.sortCarIdx[t.serial_number] && this.sortCarIdx[t.serial_number] !== 0){
            t.serial_number = this.__lastFetterSerial || 1;
          }
          return _origGetFetterData.apply(this, arguments);
        };
      }
      if(window.BagWindow && BagWindow.prototype && BagWindow.prototype.onClick && !BagWindow.prototype.__bagFilterTogglePatched){
        BagWindow.prototype.__bagFilterTogglePatched = true;
        var _origBagOnClick = BagWindow.prototype.onClick;
        BagWindow.prototype.onClick = function(t){
          if(t === "item1" || t === "item2"){
            var targetType = Number(t.split("item")[1]);
            this.chooseItem = (this.chooseItem === targetType) ? 0 : targetType;
            if(this.btnBox) this.btnBox.alpha = (this.chooseItem === 0 || this.chooseItem === 1) ? 1 : 0.5;
            if(this.btnMart) this.btnMart.alpha = (this.chooseItem === 0 || this.chooseItem === 2) ? 1 : 0.5;
            this.updateItem();
            return;
          }
          return _origBagOnClick.apply(this, arguments);
        };
        if(BagWindow.prototype.updateBag){
          var _origBagUpdateBag = BagWindow.prototype.updateBag;
          BagWindow.prototype.updateBag = function(){
            var r = _origBagUpdateBag.apply(this, arguments);
            if(this.btnBox) this.btnBox.alpha = 1;
            if(this.btnMart) this.btnMart.alpha = 1;
            return r;
          };
        }
      }
      if(window.MuBiaoTaskWindow && MuBiaoTaskWindow.prototype && MuBiaoTaskWindow.prototype.updataInfo && !MuBiaoTaskWindow.prototype.__actIdGuardPatched){
        MuBiaoTaskWindow.prototype.__actIdGuardPatched = true;
        var _origMbUpdataInfo = MuBiaoTaskWindow.prototype.updataInfo;
        MuBiaoTaskWindow.prototype.updataInfo = function(t){
          if(!t || (Number(t.id) !== 9931002 && Number(t.id) !== 9931003)) return;
          return _origMbUpdataInfo.apply(this, arguments);
        };
      }
      if(window.RedBagView && RedBagView.prototype && RedBagView.prototype.setView && !RedBagView.prototype.__actIdGuardPatched){
        RedBagView.prototype.__actIdGuardPatched = true;
        var _origRbSetView = RedBagView.prototype.setView;
        RedBagView.prototype.setView = function(t){
          if(!t || Number(t.id) !== 8800001) return;
          return _origRbSetView.apply(this, arguments);
        };
      }
      if(window.SoundManager && SoundManager.prototype){
        if(SoundManager.prototype.playEffect && !SoundManager.prototype.__playEffPatched){
          SoundManager.prototype.__playEffPatched = true;
          var _origPlayEff = SoundManager.prototype.playEffect;
          SoundManager.prototype.playEffect = function(name){
            if(!name || name === 'undefined' || name === 'null') return;
            try{ return _origPlayEff.apply(this, arguments); }catch(e){}
          };
        }
        if(SoundManager.prototype.playMusic && !SoundManager.prototype.__playMusicPatched){
          SoundManager.prototype.__playMusicPatched = true;
          var _origPlayMusic = SoundManager.prototype.playMusic;
          SoundManager.prototype.playMusic = function(name){
            if(!name || name === 'undefined' || name === 'null') return;
            try{ return _origPlayMusic.apply(this, arguments); }catch(e){}
          };
        }
      }
      if(window.FightCache && FightCache.prototype && FightCache.prototype.getFightCache && !FightCache.prototype.__getFightCachePatched){
        FightCache.prototype.__getFightCachePatched = true;
        var _origGetFightCache = FightCache.prototype.getFightCache;
        FightCache.prototype.getFightCache = function(){
          var res = _origGetFightCache.apply(this, arguments);
          if(res && !res.fightConfig){
            res.fightConfig = {id: 0, id_type: "秘境战斗", name: "秘境战斗", voice: "bg_fight1", scene_bg: "fight_bg_01_jpg", scene_map: "map_03", round: 5, round_max: 15, return_skip_name: "返回", end_open: [], skip_fight: {dec: ""}};
          }
          if(res && String(res.fightType) === "426" && window.GameCache && GameCache.CommonCache && !(GameCache.CommonCache.jidaoFightType > 0)){
            GameCache.CommonCache.jidaoFightType = 1;
          }
          return res;
        };
      }
      if(window.CommonProxy && CommonProxy.prototype && CommonProxy.prototype.openChallgeWindow && !CommonProxy.prototype.__taichuOpenPatched){
        CommonProxy.prototype.__taichuOpenPatched = true;
        var _origOpenChallge = CommonProxy.prototype.openChallgeWindow;
        CommonProxy.prototype.openChallgeWindow = function(){
          if(!this.curChallgeType || isNaN(+this.curChallgeType)) this.curChallgeType = 1;
          return _origOpenChallge.apply(this, arguments);
        };
      }
      if(window.FcmMgr && !FcmMgr.__localBypassPatched){
        FcmMgr.__localBypassPatched = true;
        try{
          FcmMgr.isVerify = true;
          FcmMgr.isTourist = false;
          FcmMgr.age = 28;
          FcmMgr.isKickOff = false;
          FcmMgr.limitRMB = -1;
          FcmMgr.rmbPertime = -1;
          FcmMgr.checkIsVerify = function(cb, obj){ try{ if(cb) cb.call(obj, true); }catch(e){} };
          FcmMgr.checkCanCharge = function(){ return true; };
          FcmMgr.showVerifyView = function(kick, cb, obj){
            try{
              FcmMgr.isVerify = true;
              if(window.YUSDK) YUSDK.certificationState = 1;
              if(cb) cb.call(obj, true);
            }catch(e){}
          };
          FcmMgr.startGame = function(){};
          FcmMgr.getInfoFromServer = function(t, e, cb, obj){
            try{ if(cb) cb.call(obj, {code:0, data:{auth:1, age:28, time:0, server_time:Math.floor(Date.now()/1000)}}); }catch(ex){}
          };
        }catch(e){ L('FcmMgr patch ERR ' + e.message); }
      }
      if(window.SdkUtils && SdkUtils.pay && !SdkUtils.__payPatched){
        SdkUtils.__payPatched = true;
        var _origSdkPay = SdkUtils.pay.bind(SdkUtils);
        SdkUtils.pay = function(t, e, i){
          if(window.GlobalVar){
            GlobalVar.isClosePay = false;
            GlobalVar.useFcm = false;
            GlobalVar.fcmCharge = false;
          }
          try{ if(window.GlobalView && GlobalView.removeLoadingSceneView) GlobalView.removeLoadingSceneView(); }catch(ex){}
          var pid = (t && typeof t === 'object') ? +(t.productId || t.id || 0) : +t;
          if(window.ProxyManager && ProxyManager.instance && ProxyManager.instance.charge && pid > 0){
            L('SdkUtils.pay -> reqChargeBuy ' + pid);
            ProxyManager.instance.charge.reqChargeBuy(pid, (e && e.djq) ? e.djq : undefined);
            return;
          }
          return _origSdkPay.apply(SdkUtils, arguments);
        };
        SdkUtils.wxCheckMobileBind = function(cb, obj){ try{ if(cb) cb.call(obj, {data:{code:1, data:true}}); }catch(e){} };
        SdkUtils.wxSendMobileCaptcha = function(phone, cb){ try{ if(cb) cb({data:{code:1, data:true}}); }catch(e){} };
        SdkUtils.wxBindMobile = function(phone, code, cb){ try{ if(cb) cb({data:{code:1, data:true}}); }catch(e){} };
        SdkUtils.createRewardedVideoAd = function(adId){
          if(window.YUSDK && typeof window.YUSDK.createRewardedVideoAd === 'function'){
            return window.YUSDK.createRewardedVideoAd(adId);
          }
          var closeCbs = [], loadCbs = [], errCbs = [];
          return {
            adUnitId: adId,
            onLoad: function(fn){ if(typeof fn === 'function') loadCbs.push(fn); },
            offLoad: function(fn){ loadCbs = fn ? loadCbs.filter(function(f){ return f !== fn; }) : []; },
            onError: function(fn){ if(typeof fn === 'function') errCbs.push(fn); },
            offError: function(fn){ errCbs = fn ? errCbs.filter(function(f){ return f !== fn; }) : []; },
            onClose: function(fn){ if(typeof fn === 'function') closeCbs.push(fn); },
            offClose: function(fn){ closeCbs = fn ? closeCbs.filter(function(f){ return f !== fn; }) : []; },
            load: function(){
              setTimeout(function(){ loadCbs.forEach(function(fn){ try{ fn(); }catch(e){} }); }, 10);
              return Promise.resolve();
            },
            show: function(){
              setTimeout(function(){ closeCbs.forEach(function(fn){ try{ fn({isEnded: true}); }catch(e){} }); }, 20);
              return Promise.resolve();
            },
            destroy: function(){ closeCbs = []; loadCbs = []; errCbs = []; }
          };
        };
      }
      if(window.WXInterFlowWindow && WXInterFlowWindow.prototype && WXInterFlowWindow.prototype.onClickHandler && !WXInterFlowWindow.prototype.__bindSkipPatched){
        WXInterFlowWindow.prototype.__bindSkipPatched = true;
        WXInterFlowWindow.prototype.onClickHandler = function(act){
          try{
            if(act === 'send'){
              if(this.labCode) this.labCode.text = '888888';
              if(window.TipsManager && TipsManager.instance) TipsManager.instance.addTips('本地直通免验证，直接点击确认提交即可');
              return;
            }
            if(window.TipsManager && TipsManager.instance) TipsManager.instance.addTips('手机绑定成功（本地免绑直通）');
            if(window.ProxyManager && ProxyManager.instance && ProxyManager.instance.activity && window.ACTID){
              ProxyManager.instance.activity.reqGetActAward(ACTID.ZHANGHAOHUTONG, {key:'get', value:'1'}, ACTID.SINGLE_COMMON);
            }
            if(window.EventCentrer && window.EventConst) EventCentrer.dispatchEvent(EventConst.RES_BIND_PHONE, true);
          }catch(e){ L('WXInterFlowWindow bypass ERR ' + e.message); }
        };
      }
      if(window.QQYqsWindow && QQYqsWindow.prototype && QQYqsWindow.prototype.onClickSure && !QQYqsWindow.prototype.__qqSkipPatched){
        QQYqsWindow.prototype.__qqSkipPatched = true;
        QQYqsWindow.prototype.onClickSure = function(){
          try{
            if(this.hasQQ){ this['return'] && this['return'](); return; }
            var rawQq = (this.labQQ && this.labQQ.text ? this.labQQ.text.trim() : '');
            var digits = rawQq.replace(/[^0-9]/g, '');
            var qq = (digits.length >= 5 && digits.length <= 20) ? digits : '10000001';
            this.qqEnter = qq;
            if(window.GameCache && GameCache.RoleCache) GameCache.RoleCache.yqsQQ = qq;
            try{
              fetch('/api/local/bind_qq?uid=' + encodeURIComponent(__UID) + '&qq=' + encodeURIComponent(qq), {method: 'POST'}).catch(function(){});
            }catch(fe){}
            if(window.TipsManager && TipsManager.instance) TipsManager.instance.addTips('绑定成功（本地免绑直通）');
            if(typeof this.updateView === 'function') this.updateView();
          }catch(e){ L('QQYqsWindow bypass ERR ' + e.message); }
        };
      }
      if(window.StrikeShanHaiItemView && StrikeShanHaiItemView.prototype){
        var shp = StrikeShanHaiItemView.prototype;
        if(shp.setState && !shp.__shanhaiSetStatePatched){
          shp.__shanhaiSetStatePatched = true;
          var _origShanHaiState = shp.setState;
          shp.setState = function(st){
            var r = _origShanHaiState.apply(this, arguments);
            try{
              if(this.groupBg){
                this.groupBg.filters = null;
                this.groupBg.alpha = (st === 0 ? 0.55 : 1);
              }
            }catch(e){}
            return r;
          };
        }
        if(shp.onDataChanged && !shp.__shanhaiDataPatched){
          shp.__shanhaiDataPatched = true;
          var _origShanHaiData = shp.onDataChanged;
          shp.onDataChanged = function(){
            try{
              return _origShanHaiData.apply(this, arguments);
            }catch(e){ L('StrikeShanHaiItemView onDataChanged ERR ' + e.message); }
          };
        }
      }
      if(window.StrikeShanHaiWindow && StrikeShanHaiWindow.prototype && StrikeShanHaiWindow.prototype.initView && !StrikeShanHaiWindow.prototype.__shanhaiWinPatched){
        StrikeShanHaiWindow.prototype.__shanhaiWinPatched = true;
        var _origShanHaiInit = StrikeShanHaiWindow.prototype.initView;
        StrikeShanHaiWindow.prototype.initView = function(){
          var r = _origShanHaiInit.apply(this, arguments);
          try{
            if(this.eList) this.eList.height = NaN;
            if(this.eScroller) this.eScroller.scrollPolicyV = "auto";
          }catch(e){}
          return r;
        };
      }
      if(window.LeaderWindow && LeaderWindow.prototype && LeaderWindow.prototype.onChangeShow && !LeaderWindow.prototype.__leaderOnChangePatched){
        LeaderWindow.prototype.__leaderOnChangePatched = true;
        var _origLeaderOnChange = LeaderWindow.prototype.onChangeShow;
        LeaderWindow.prototype.onChangeShow = function(t){
          var r = _origLeaderOnChange.apply(this, arguments);
          try{
            if(t && t.itemIndex === 1){
              if(this.rootNode) this.rootNode.visible = true;
              if(this.eScroller1) this.eScroller1.visible = true;
              if(this.groupCampBtn) this.groupCampBtn.visible = true;
              if(this.teamBtn) this.teamBtn.visible = false;
              if(this.lvNode) this.lvNode.visible = false;
              if(this.allTuJianGroup) this.allTuJianGroup.visible = false;
            } else if(t && t.itemIndex === 0){
              if(this.teamBtn) this.teamBtn.visible = true;
              if(this.lvNode) this.lvNode.visible = true;
            }
          }catch(e){}
          return r;
        };
      }
      if(window.TuJianListItemView && TuJianListItemView.prototype){
        var tj = TuJianListItemView.prototype;
        var forceTuJianChildrenVisible = function(view){
          try{
            if(view.contentCollection && view.contentCollection.source){
              for(var ti=0; ti<view.contentCollection.source.length; ti++){
                if(view.contentCollection.source[ti]) view.contentCollection.source[ti].showTween = false;
              }
            }
            if(view.contentList && view.contentList.$children){
              for(var tc=0; tc<view.contentList.$children.length; tc++){
                var ch = view.contentList.$children[tc];
                if(ch){
                  if(ch.data) ch.data.showTween = false;
                  view.removeTween && view.removeTween(ch);
                  ch.visible = true; ch.alpha = 1; ch.scaleX = ch.scaleY = 1;
                }
              }
            }
          }catch(e){}
        };
        if(tj.onDataChanged && !tj.__tujianOnDataPatched){
          tj.__tujianOnDataPatched = true;
          var _origTjOnData = tj.onDataChanged;
          tj.onDataChanged = function(){
            var r = _origTjOnData.apply(this, arguments);
            forceTuJianChildrenVisible(this);
            return r;
          };
        }
        if(tj.showCardItem && !tj.__tujianShowCardPatched){
          tj.__tujianShowCardPatched = true;
          tj.showCardItem = function(){ forceTuJianChildrenVisible(this); };
        }
      }
      if(window.TuJianListItemZZView && TuJianListItemZZView.prototype && TuJianListItemZZView.prototype.onDataChanged && !TuJianListItemZZView.prototype.__tujianZZPatched){
        TuJianListItemZZView.prototype.__tujianZZPatched = true;
        var _origTjZZ = TuJianListItemZZView.prototype.onDataChanged;
        TuJianListItemZZView.prototype.onDataChanged = function(){
          if(this.data) this.data.showTween = false;
          var r = _origTjZZ.apply(this, arguments);
          this.visible = true; this.alpha = 1; this.scaleX = this.scaleY = 1;
          return r;
        };
      }
      if(window.BaseItemLeader && BaseItemLeader.prototype && BaseItemLeader.prototype.setName && !BaseItemLeader.prototype.__cardNamePosPatched){
        BaseItemLeader.prototype.__cardNamePosPatched = true;
        var _origBilSetName = BaseItemLeader.prototype.setName;
        BaseItemLeader.prototype.setName = function(t, e, i, a){
          var r = _origBilSetName.apply(this, arguments);
          try{
            var isNatal = (window.ID_TYPE && this.bigType == ID_TYPE.NATAL_PARTNER);
            if(!isNatal && this.nameNode){
              // 2026 card_v37 卡面星级上移至 y=165..185，底部名称条 y=190..215；无 2026 资源图时兜底使用 2020 位置 y=158
              var has2026Res = !!(window.GlobalVar && GlobalVar.resourceVersion && window.URLManager && URLManager.resourceMap && Object.keys(URLManager.resourceMap).length > 100);
              this.nameNode.top = has2026Res ? 190 : 158;
              if(this.o_icon){
                this.o_icon.top = has2026Res ? 0 : 1;
                this.o_icon.left = has2026Res ? -4 : -2;
                this.o_icon.scaleX = this.o_icon.scaleY = has2026Res ? 0.9 : 0.82;
              }
              if(this.nameLabel){
                this.nameLabel.size = 18;
                this.nameLabel.top = has2026Res ? 5 : 4;
                this.nameLabel.left = has2026Res ? 20 : 22;
                this.nameLabel.multiline = false;
                this.nameLabel.wordWrap = false;
                this.nameLabel.stroke = 2;
                this.nameLabel.strokeColor = 0x1a120b;
              }
            }
          }catch(ex){}
          return r;
        };
      }
      if(window.URLManager && !URLManager.__tj2026FallbackPatched){
        URLManager.__tj2026FallbackPatched = true;
        var _tjIconAlias = { "12669901": "12060305", "12659501": "12020605", "12102001": "12060705" };
        var _origGetCard = URLManager.getPartnerCardImgURL && URLManager.getPartnerCardImgURL.bind(URLManager);
        if(_origGetCard){
          URLManager.getPartnerCardImgURL = function(t, e){
            var k = String(t || "");
            if(_tjIconAlias[k] && !(URLManager.resourceMap && URLManager.resourceMap["/card" + URLManager.getUrlVerTagWithDir("card") + "/" + k + (e || "") + ".png"])){
              t = _tjIconAlias[k];
            }
            return _origGetCard(t, e);
          };
        }
        var _origGetFullBody = URLManager.getPartnerFullBodyURL && URLManager.getPartnerFullBodyURL.bind(URLManager);
        if(_origGetFullBody){
          URLManager.getPartnerFullBodyURL = function(t){
            var raw = String(t || "");
            var base = raw.replace(/_f$/, "");
            if(_tjIconAlias[base] && !(URLManager.resourceMap && URLManager.resourceMap["/fullbodyicon" + URLManager.getUrlVerTagWithDir("fullbodyicon") + "/" + raw + ".jpg"])){
              t = _tjIconAlias[base] + (raw.slice(-2) === "_f" ? "_f" : "");
            }
            return _origGetFullBody(t);
          };
        }
      }
      if(window.DisplayUtils && DisplayUtils.newEffect && !DisplayUtils.__missingThreeEffPatched){
        DisplayUtils.__missingThreeEffPatched = true;
        var _origNewEff = DisplayUtils.newEffect.bind(DisplayUtils);
        var _missingEffSet = {"500001420":1, "500001421":1, "500001496":1, "500001498":1, "500001499":1};
        DisplayUtils.newEffect = function(t, e){
          var eid = String(t || "").split("_")[0];
          if(_missingEffSet[eid]){
            var rm = window.URLManager && URLManager.resourceMap;
            var hasMapped = rm && (rm["/effect/" + eid + "_tex.png"] || rm["/effect2/" + eid + "_tex.png"]);
            if(!hasMapped){
              var stub = (window.egret && egret.DisplayObjectContainer) ? new egret.DisplayObjectContainer() : {};
              stub.touchEnabled = false;
              stub.visible = false;
              stub.animationName = "effect";
              if(e && typeof e.x === "number") stub.x = e.x;
              if(e && typeof e.y === "number") stub.y = e.y;
              stub.goAndPlay = function(){};
              stub.stop = function(){};
              stub.dispose = function(){};
              stub.updateDb = function(){};
              stub.updateMc = function(){};
              stub.removeSelf = function(){ try{ if(this.parent) this.parent.removeChild(this); }catch(ex){} };
              return stub;
            }
          }
          return _origNewEff(t, e);
        };
      }
      if(window.LeaderWindow && LeaderWindow.prototype && LeaderWindow.prototype.initView && !LeaderWindow.prototype.__allRaceGroupPatched){
        LeaderWindow.prototype.__allRaceGroupPatched = true;
        var _origLwInitView = LeaderWindow.prototype.initView;
        LeaderWindow.prototype.initView = function(){
          if(window.GameCache && GameCache.RoleCache) GameCache.RoleCache.greece = 1;
          if(window.GameCache && GameCache.PartnerCache) GameCache.PartnerCache.hasSpecialGenesis = true;
          var r = _origLwInitView.apply(this, arguments);
          try{
            this.isGreece = 1;
            if(this.groupCampBtn) this.groupCampBtn.x = 62;
            if(this.groupType){
              this.groupType.visible = true;
              if(!this.groupType.__all4Set){
                this.groupType.__all4Set = true;
                if(typeof this.groupType.removeChildren === "function") this.groupType.removeChildren();
                this.groupType.setData && this.groupType.setData({list:[0,1,2,3]});
              }
            }
            if(this.campBar && this.campBar.set6ZShow){
              this.campBar.set6ZShow(true, true);
            }
          }catch(ex){}
          return r;
        };
      }
      if(window.LeaderWindow && LeaderWindow.prototype && LeaderWindow.prototype.initTJList && !LeaderWindow.prototype.__tjAllShowPatched){
        LeaderWindow.prototype.__tjAllShowPatched = true;
        LeaderWindow.prototype.initTJList = function(){
          var n = [], s = Config.getPartnerConfig() || {};
          var seenSid = {};
          var _tjIconAlias = { "12669901": "12060305", "12659501": "12020605", "12102001": "12060705" };
          var pushEntry = function(l, e){
            var rawIcon = String(e.icon ? e.icon : l);
            var iconId = (_tjIconAlias[rawIcon] && !(URLManager.resourceMap && URLManager.resourceMap["/card" + URLManager.getUrlVerTagWithDir("card") + "/" + rawIcon + ".png"])) ? _tjIconAlias[rawIcon] : rawIcon;
            var q = Number(e.quality || 5);
            var isThree = String(l).indexOf("126") === 0;
            var qual = e.qualification || (isThree ? 22 : (q >= 5 ? 16 : (q === 4 ? 13 : 10)));
            var t = {
              cid: String(l),
              camp: Number(e.camp || 1),
              classify: Number(e.classify || (q >= 5 ? 5 : (q === 4 ? 4 : 3))),
              colour: e.colour || (isThree ? 8 : 5),
              sort: Number(e.sort || 0),
              name: e.name || "",
              qualification: qual,
              modeleRes: iconId,
              localIcon: URLManager.getPartnerCardImgURL(iconId, null),
              orienta_ver: e.orienta_ver
            };
            n.push(t);
          };
          for(var l in s){
            var e = s[l];
            if(!e || typeof e !== "object") continue;
            if(e.show != 1){
              var sid = e.same_id || l;
              seenSid[String(sid)] = true;
              pushEntry(l, e);
            }
          }
          if(Object.keys(s).length <= 800){
            var fallbackBySid = {};
            for(var lk in s){
              var er = s[lk];
              if(!er || typeof er !== "object") continue;
              var sid2 = String(er.same_id || lk);
              if(seenSid[sid2]) continue;
              var nm = String(er.name || "");
              if(!nm || nm === "暂无" || nm.indexOf("异兽蛋") !== -1 || nm.indexOf("随机") !== -1 || nm.indexOf("星") !== -1) continue;
              var cp = Number(er.camp || 0);
              if(cp < 1 || cp > 6) continue;
              if(!fallbackBySid[sid2] || Number(er.quality || 0) === 5){
                fallbackBySid[sid2] = {cid: lk, row: er};
              }
            }
            for(var fsid in fallbackBySid){
              pushEntry(fallbackBySid[fsid].cid, fallbackBySid[fsid].row);
            }
          }
          if(window.GameUtils && GameUtils.listSort) GameUtils.listSort(n, "sort");
          if(this.sortListByTJ) n.sort(this.sortListByTJ);
          this.tjListAll = [[], [], [], [], [], [], []];
          this.tjList = [[], [], [], [], [], [], []];
          this.tjListGreece = [[], [], [], [], [], [], []];
          this.tjListAbyss = [[], [], [], [], [], [], []];
          for(var d = 0; d < n.length; d++){
            var u = n[d];
            var pv = window.PartnerVersion || {};
            if(u.orienta_ver && (u.orienta_ver == pv.greek || u.orienta_ver == pv.greekNatal)){
              this.tjListGreece[u.camp] && this.tjListGreece[u.camp].push(u);
              this.tjListGreece[0].push(u);
            } else if(u.orienta_ver && (u.orienta_ver == pv.abyss || u.orienta_ver == pv.abyssNatal)){
              this.tjListAbyss[u.camp] && this.tjListAbyss[u.camp].push(u);
              this.tjListAbyss[0].push(u);
            } else {
              this.tjList[u.camp] && this.tjList[u.camp].push(u);
              this.tjList[0].push(u);
            }
            this.tjListAll[u.camp] && this.tjListAll[u.camp].push(u);
            this.tjListAll[0].push(u);
          }
        };
      }
      if(window.SkinLeaderWindow && SkinLeaderWindow.prototype && SkinLeaderWindow.prototype.initTJList && !SkinLeaderWindow.prototype.__skinTjAllShowPatched){
        SkinLeaderWindow.prototype.__skinTjAllShowPatched = true;
        SkinLeaderWindow.prototype.initTJList = function(){
          var n = [], s = Config.getPartnerSkinUpConfig() || {};
          for(var l in s){
            var e = s[l];
            if(!e || typeof e !== "object" || e.show == 1) continue;
            var i = e.icon ? e.icon : l;
            var cp = Number(e.camp || 1);
            if(cp < 1 || cp > 6) cp = 1;
            n.push({
              cid: String(l),
              camp: cp,
              classify: 1,
              name: e.name || "",
              quality: Number(e.quality || 5),
              star: Number(e.star || 5),
              localIcon: URLManager.getSkinCardIconURL(i, "")
            });
          }
          n.sort(function(a, b){
            if(a.star > b.star) return -1;
            if(a.star === b.star){
              if(a.quality > b.quality) return -1;
              if(a.quality === b.quality && a.cid > b.cid) return -1;
            }
            return 1;
          });
          this.tjList = [n, [], [], [], [], [], []];
          for(var c = 0; c < n.length; c++){
            if(this.tjList[n[c].camp]) this.tjList[n[c].camp].push(n[c]);
          }
        };
      }
      if(window.BlackMarketWindow && BlackMarketWindow.prototype && BlackMarketWindow.prototype.eTabberClick && !BlackMarketWindow.prototype.__bmTabberPatched){
        BlackMarketWindow.prototype.__bmTabberPatched = true;
        var _origBmTabClick = BlackMarketWindow.prototype.eTabberClick;
        BlackMarketWindow.prototype.eTabberClick = function(t){
          var r = _origBmTabClick.apply(this, arguments);
          try{
            var bar9002 = window.GameCache && GameCache.ShopCache && GameCache.ShopCache.getUndergroundBar && GameCache.ShopCache.getUndergroundBar()[9002];
            if(t && t.itemIndex === 1 && bar9002){
              if(this.currTabIdx !== 1){
                this.isTabChange = true;
                this.currTabIdx = 1;
                this.currentState = "state1";
                if(this.eTabber && this.eTabber.setIndex) this.eTabber.setIndex(1);
                this.updateViewShow && this.updateViewShow();
              }
              this.actTime = (bar9002.data && bar9002.data.timers > 0) ? bar9002.data.timers : 604800;
              this.setActTime && this.setActTime(true);
              if(window.TimerUtils && TimerUtils.instance && this.onRefreshTime){
                TimerUtils.instance.remove(this, this.onRefreshTime);
                TimerUtils.instance.doTimer(1000, 0, this.onRefreshTime, this);
              }
            }
          }catch(e){}
          return r;
        };
      }
      if(window.LiLiansMainWindow && LiLiansMainWindow.prototype && LiLiansMainWindow.prototype.initView && !LiLiansMainWindow.prototype.__lilianInitPatched){
        LiLiansMainWindow.prototype.__lilianInitPatched = true;
        var _origLilianInit = LiLiansMainWindow.prototype.initView;
        var _bindLilianBtn = function(win, btn, img, idxStr, clickKey){
          if(!btn) return;
          btn.visible = true;
          btn.name = idxStr;
          try{
            var lbl = btn.getChildAt && btn.getChildAt(1);
            if(lbl && lbl.source) lbl.source = String(lbl.source).replace(/g$/, "l");
          }catch(e){}
          if(img && img.source){
            img.source = String(img.source).replace(/g$/, "l");
            img.visible = false;
          }
          if(!btn.__lilianTouchBound){
            btn.__lilianTouchBound = true;
            btn.addEventListener(egret.TouchEvent.TOUCH_BEGIN, win.onTouchBegin, win);
            btn.addEventListener(egret.TouchEvent.TOUCH_END, win.onTouchEnd, win);
            btn.addEventListener(egret.TouchEvent.TOUCH_CANCEL, win.onTouchEnd, win);
            btn.addEventListener(egret.TouchEvent.TOUCH_RELEASE_OUTSIDE, win.onTouchEnd, win);
          }
          btn.addClickListener(win.onClick, win, clickKey, false);
        };
        LiLiansMainWindow.prototype.initView = function(){
          var r = _origLilianInit.apply(this, arguments);
          try{
            _bindLilianBtn(this, this.btn4, this.img3, "3", "jingwu");
            _bindLilianBtn(this, this.btn3, this.img4, "4", "boss");
            _bindLilianBtn(this, this.btn5, this.img5, "5", "shanggu");
            _bindLilianBtn(this, this.btn6, this.img6, "6", "zuhe");
            if(this.img6_h) this.img6_h.visible = false;
            _bindLilianBtn(this, this.btn7, this.img7, "7", "shenmodao");
          }catch(e){}
          return r;
        };
      }
      if(window.LiLiansSubWindow && LiLiansSubWindow.prototype && LiLiansSubWindow.prototype.createItem && !LiLiansSubWindow.prototype.__lilianSubPatched){
        LiLiansSubWindow.prototype.__lilianSubPatched = true;
        LiLiansSubWindow.prototype.createItem = function(t){
          for(var i=0; i<(t ? t.length : 0); i++){
            var n = new LiLiansSubItem;
            n.setData(t[i]);
            this.itemGroup.addChild(n);
          }
        };
      }
      if(window.DayFbNewWindow && DayFbNewWindow.prototype && DayFbNewWindow.prototype.onSelectTab && !DayFbNewWindow.prototype.__onSelectTabPatched){
        DayFbNewWindow.prototype.__onSelectTabPatched = true;
        var _origDayFbSelectTab = DayFbNewWindow.prototype.onSelectTab;
        DayFbNewWindow.prototype.onSelectTab = function(t){
          if(this.__inSelectTabGuard) return;
          var e = (t && typeof t.itemIndex === "number") ? t.itemIndex : -1;
          var list = this.dayData;
          if(!list || e < 0 || !list[e]) return;
          var item = list[e];
          if(!item.openLevel){
            try{
              if(window.TipsManager && TipsManager.instance && item.CData && item.CData.open_level != null){
                TipsManager.instance.addTips(item.CData.open_level + "级开启");
              }
            }catch(err){}
            var cur = (typeof this.currTabIdx === "number" && list[this.currTabIdx]) ? this.currTabIdx : -1;
            if(cur >= 0 && cur !== e && list[cur] && list[cur].openLevel && this.eTabbar && typeof this.eTabbar.setIndex === "function"){
              this.__inSelectTabGuard = true;
              try{ this.eTabbar.setIndex(cur); } finally { this.__inSelectTabGuard = false; }
            }
            return;
          }
          this.__inSelectTabGuard = true;
          try{
            return _origDayFbSelectTab.apply(this, arguments);
          } finally {
            this.__inSelectTabGuard = false;
          }
        };
      }
      if(window.ShopCache && ShopCache.prototype){
        if(ShopCache.prototype.setData && !ShopCache.prototype.__setDataPatched){
          ShopCache.prototype.__setDataPatched = true;
          var _origShopSetData = ShopCache.prototype.setData;
          ShopCache.prototype.setData = function(t){
            if(Array.isArray(t)){
              var self = this;
              var filtered = t.filter(function(item){
                if(!item || item.shopid == null) return false;
                var sid = String(item.shopid);
                if(sid === "9001" || sid === "9002" || sid === "9008" || sid === "9010" || sid === "9011") return true;
                return !!self.getOtherDataByLabel(item.shopid);
              });
              return _origShopSetData.call(this, filtered);
            }
            return _origShopSetData.apply(this, arguments);
          };
        }
        if(ShopCache.prototype.upDateLabel && !ShopCache.prototype.__upDateLabelPatched){
          ShopCache.prototype.__upDateLabelPatched = true;
          var _origShopUpDateLabel = ShopCache.prototype.upDateLabel;
          ShopCache.prototype.upDateLabel = function(t){
            if(!t || t.shopid == null) return;
            var sid = String(t.shopid);
            var i = this.getOtherDataByLabel(t.shopid);
            if(sid === "9001" || sid === "9002" || sid === "9010" || sid === "9011" || sid === "9008"){
              return _origShopUpDateLabel.apply(this, arguments);
            }
            if(!i){
              if(window.EventCentrer && window.EventConst) EventCentrer.dispatchEvent(EventConst.SHOP_RESINFO);
              return;
            }
            var a = i.label_big, n = i.label;
            this.digShopData = this.digShopData || {};
            if(!a){
              var fk = "__shop_" + sid;
              this.digShopData[fk] = {
                timers: t.timers || 0,
                resetnum: t.resetnum || 0,
                freeresetnum: t.freeresetnum || 0,
                items: this.addItems(Array.isArray(t.items) ? t.items : [], t.shopid),
                shopid: t.shopid,
                isOne: true
              };
              if(window.EventCentrer && window.EventConst) EventCentrer.dispatchEvent(EventConst.SHOP_RESINFO);
              return;
            }
            var keyA = "" + a;
            if(!this.digShopData[keyA]){
              this.digShopData[keyA] = n ? { isOne: false } : { isOne: (sid !== "2001"), shopid: t.shopid };
            }
            if(n && !this.digShopData[keyA]["" + n]){
              this.digShopData[keyA]["" + n] = { shopid: t.shopid };
            }
            if(!Array.isArray(t.items)){
              t = Object.assign({}, t, { items: [] });
            }
            return _origShopUpDateLabel.call(this, t);
          };
        }
      }
      if(window.ShopWindow && ShopWindow.prototype && ShopWindow.prototype.updataView && !ShopWindow.prototype.__updataViewPatched){
        ShopWindow.prototype.__updataViewPatched = true;
        var _origShopWinUpdata = ShopWindow.prototype.updataView;
        ShopWindow.prototype.updataView = function(t){
          var n = window.GameCache && GameCache.ShopCache && GameCache.ShopCache.digShopData;
          var sel = this.eTabChild && this.eTabChild.selectedItem;
          if(!n || !sel || !n["" + sel.id]) return;
          return _origShopWinUpdata.apply(this, arguments);
        };
      }
      if(window.HolyBeastWindow && HolyBeastWindow.prototype && !HolyBeastWindow.prototype.__hbGuardPatched){
        HolyBeastWindow.prototype.__hbGuardPatched = true;
        if(HolyBeastWindow.prototype.initView){
          var _origHbInitView = HolyBeastWindow.prototype.initView;
          HolyBeastWindow.prototype.initView = function(){
            if(!this.data){
              var _firstHbId = 100101;
              try{
                var _hbList = window.GameCache && GameCache.HolyBeastCache && GameCache.HolyBeastCache.holyBeastList;
                if(Array.isArray(_hbList) && _hbList[0] && _hbList[0].id) _firstHbId = _hbList[0].id;
              }catch(e){}
              this.data = {id: _firstHbId, idx: 0};
            }
            return _origHbInitView.apply(this, arguments);
          };
        }
        if(HolyBeastWindow.prototype.removeEvents){
          var _origHbRemoveEvents = HolyBeastWindow.prototype.removeEvents;
          HolyBeastWindow.prototype.removeEvents = function(){
            var el = this.eView && typeof this.currTabIdx === "number" ? this.eView.getElementAt(this.currTabIdx) : null;
            if(!el || typeof el.close !== "function") return;
            return _origHbRemoveEvents.apply(this, arguments);
          };
        }
      }
      if(window.FormationWindow && FormationWindow.prototype && !FormationWindow.prototype.__fmGuardPatched){
        FormationWindow.prototype.__fmGuardPatched = true;
        if(FormationWindow.prototype.initView){
          var _origFmInitView = FormationWindow.prototype.initView;
          FormationWindow.prototype.initView = function(){
            if(!this.data) this.data = {idx: 0};
            return _origFmInitView.apply(this, arguments);
          };
        }
        if(FormationWindow.prototype.removeEvents){
          var _origFmRemoveEvents = FormationWindow.prototype.removeEvents;
          FormationWindow.prototype.removeEvents = function(){
            var el = this.eView && typeof this.currTabIdx === "number" ? this.eView.getElementAt(this.currTabIdx) : null;
            if(!el || typeof el.close !== "function") return;
            return _origFmRemoveEvents.apply(this, arguments);
          };
        }
      }
      if(window.KingWarCZWindow && KingWarCZWindow.prototype && !KingWarCZWindow.prototype.__kwTeamGuardPatched){
        KingWarCZWindow.prototype.__kwTeamGuardPatched = true;
        var _ensureKwTeams = function(){
          try{
            var pc = window.GameCache && GameCache.PartnerCache;
            if(!pc || typeof pc.getTeamByIdx !== "function" || typeof pc.updateTeamList !== "function") return;
            [54, 55, 56, 57, 58, 59].forEach(function(tid){
              if(!pc.getTeamByIdx(tid)){
                pc.updateTeamList({team: tid, form: {form_id: 1, form_list: [], combat: 0, jialiid: 0}});
              }
            });
          }catch(e){}
        };
        if(KingWarCZWindow.prototype.initView){
          var _origKwInit = KingWarCZWindow.prototype.initView;
          KingWarCZWindow.prototype.initView = function(){
            _ensureKwTeams();
            return _origKwInit.apply(this, arguments);
          };
        }
        if(KingWarCZWindow.prototype.getNowDataByTeam){
          var _origKwGetNow = KingWarCZWindow.prototype.getNowDataByTeam;
          KingWarCZWindow.prototype.getNowDataByTeam = function(t){
            _ensureKwTeams();
            var a = window.GameCache && GameCache.PartnerCache && GameCache.PartnerCache.getTeamByIdx ? GameCache.PartnerCache.getTeamByIdx(t) : null;
            if(!a){
              return {formId: (this.currentFromId && this.currentFromId[t]) || 1, formList: (this.changeFrom && this.changeFrom[t]) || [], combat: 0};
            }
            return _origKwGetNow.apply(this, arguments);
          };
        }
      }
      if(window.GameCache && GameCache.WjjdCache){
        if(!GameCache.WjjdCache.guidePlayer) GameCache.WjjdCache.guidePlayer = {};
        if(!GameCache.WjjdCache.guideRank) GameCache.WjjdCache.guideRank = {};
      }
      patchEButton();
    }catch(e){ L('ensureFallbackConfigs ERR ' + e.message); }
  }

  function initMainScene(){
    try{
      if(window.__sceneInited) return;
      if(!window.GlobalVar || !GlobalVar.isOnline) return;
      if(!window.GameCache || !GameCache.RoleCache || !GameCache.RoleCache.inited) return;
      var st = egret.MainContext.instance.stage, m = null;
      for(var i=0;i<st.numChildren;i++){ var c = st.getChildAt(i); if(c && typeof c.initMainGameScene === 'function') m = c; }
      if(!m) return;

      if(!m.__initSceneWrapped){
        m.__initSceneWrapped = true;
        var _origInit = m.initMainGameScene.bind(m);
        m.initMainGameScene = function(){
          if(m.__sceneCreated) return;
          m.__sceneCreated = true;
          patchGlobalVar();
          if(window.GlobalVar && GlobalVar.versionCode === '__CLIENT_VER__'){
            if(Config.initSuccess && Object.keys(Config.configMap).length >= 490 && window.__shj2026InstallConfig && !Config.configMap.__shj2026Compat){ try{ window.__shj2026InstallConfig(Config.configMap); Config.configMap.__shj2026Compat=true; }catch(e){} }
          } else ensureFallbackConfigs();
          return _origInit();
        };
      }

      var _needResMap = ('__RES_VER__' && window.URLManager && (!URLManager.resourceMap || Object.keys(URLManager.resourceMap).length < 100));
      if(_needResMap && !window.__resMapFetching){
        window.__resMapFetching = true;
        fetch('h5/res_map/map___RES_VER__.json').then(function(r){ return r.json(); }).then(function(rm){
          if(rm && typeof rm === 'object' && Object.keys(rm).length > 100 && window.URLManager && URLManager.setResourceMap){
            URLManager.setResourceMap(rm);
            L('resMap loaded: entries=' + Object.keys(rm).length);
          }
          window.__resMapFetching = false;
        }).catch(function(){ window.__resMapFetching = false; });
      }
      if(!window.Config || !Config.initSuccess || Object.keys(Config.configMap || {}).length < 50){
        if(window.__cfgFetching) return;
        window.__cfgFetching = true;
        var _cfgUrl = ('__CFG_VER__' && '__CFG_VER__' !== '1.0.local') ? ('h5/client_config/' + '__CFG_VER__' + '/config.data') : 'h5/client_config/config/config.data';
        L('config not ready, fetching ' + _cfgUrl);
        fetch(_cfgUrl).then(function(r){ return r.arrayBuffer(); }).then(function(buf){
          var zip = new JSZip(buf);
          var names = Object.keys(zip.files || {});
          for(var idx=0; idx<names.length; idx++){
            var fn = names[idx];
            var f = zip.file(fn);
            if(!f) continue;
            var obj = JSON.parse(f.asText());
            for(var k in obj){ Config.addConfig(k, obj[k]); }
          }
          Config.initSuccess = true;
          if(GameCache.CommonCache) GameCache.CommonCache.configDoneLoad = true;
          try{ if(window.URLManager && URLManager.initVersionConfig) URLManager.initVersionConfig(); }catch(e){}
          patchGlobalVar();
          if(window.GlobalVar.versionCode === '__CLIENT_VER__' && window.__shj2026InstallConfig) window.__shj2026InstallConfig(Config.configMap); /* gated in tick; never legacy on 2026 */
          window.__cfgFetching = false;
          L('config loaded manually, tables=' + Object.keys(Config.configMap||{}).length);
        }).catch(function(e){
          L('config fetch ERR ' + e.message);
          window.__cfgFetching = false;
        });
        return;
      }
      if(_needResMap || window.__resMapFetching){ return; }

      if(window.GlobalVar.versionCode === '__CLIENT_VER__' && window.__shj2026InstallConfig) window.__shj2026InstallConfig(Config.configMap); /* gated in tick; never legacy on 2026 */
      try{
        if(GameCache.CommonCache){
          GameCache.CommonCache.configDoneLoad = true;
          GameCache.CommonCache.pushResDataByNoConfig();
        }
      }catch(e){ L('pushResData ERR ' + e.message); }

      if(GameCache.PartnerCache && !GameCache.PartnerCache.getTeamList(1)){
        if(!window.__roleFetchTriggered){
          window.__roleFetchTriggered = true;
          window.__roleFetchStart = Date.now();
          try{
            if(window.ProxyManager && ProxyManager.instance && ProxyManager.instance.main){
              ProxyManager.instance.main.sendFetchRoleDataMsg();
              L('sendFetchRoleDataMsg triggered for team 1');
            }
          }catch(e){ L('sendFetchRoleDataMsg ERR ' + e.message); }
        }
        if(Date.now() - (window.__roleFetchStart || 0) < 3000) return;
      }

      try{ m.initMainGameScene(); }catch(e){ L('initMainGameScene ERR '+e.message); }
      try{
        if(window.LayerManager && LayerManager.instance && LayerManager.instance.mainView && LayerManager.instance.mainView.initActIcon && window.GameCache && GameCache.ActivityCache && GameCache.ActivityCache.openActList){
          LayerManager.instance.mainView.initActIcon();
        }
      }catch(e){ L('initActIcon ERR '+e.message); }
      window.__sceneInited = true;
      try{
        if(window.GameCache && GameCache.GuildCache && (!GameCache.GuildCache.chapter || GameCache.GuildCache.chapter <= 0)){
          GameCache.GuildCache.chapter = 1;
        }
        if(window.GameCache && GameCache.KaoGuCache){
          if(!GameCache.KaoGuCache.actId) GameCache.KaoGuCache.actId = 4500701;
          if((!GameCache.KaoGuCache.baseInfo || !GameCache.KaoGuCache.baseInfo.level) && typeof GameCache.KaoGuCache.setBaseInfo === "function"){
            var prevBi = GameCache.KaoGuCache.baseInfo || {};
            GameCache.KaoGuCache.setBaseInfo({
              level: prevBi.level || 1,
              exp: prevBi.exp != null ? prevBi.exp : 0,
              score: prevBi.score != null ? prevBi.score : 0,
              use_fatigue_cnt: prevBi.use_fatigue_cnt != null ? prevBi.use_fatigue_cnt : 3,
              fatigue: prevBi.fatigue != null ? prevBi.fatigue : 100
            });
          }
        }
        if(window.GameCache && GameCache.WeiMianBattleCache && !GameCache.WeiMianBattleCache._myData){
          GameCache.WeiMianBattleCache._myData = {zz_rank: 1, rank: 1};
        }
        if(window.GameCache && GameCache.WjjdCache){
          if(!GameCache.WjjdCache.guidePlayer) GameCache.WjjdCache.guidePlayer = {};
          if(!GameCache.WjjdCache.guideRank) GameCache.WjjdCache.guideRank = {};
        }
        if(window.WorldMapControl && WorldMapControl.instance){
          if(!WorldMapControl.instance.myReqPoint) WorldMapControl.instance.myReqPoint = {x: 10, y: 10, x_point: 10, y_point: 10};
          if(!WorldMapControl.instance.mapW) WorldMapControl.instance.mapW = 2000;
          if(!WorldMapControl.instance.mapH) WorldMapControl.instance.mapH = 2000;
          if(WorldMapControl.instance.screenX === undefined) WorldMapControl.instance.screenX = 0;
          if(WorldMapControl.instance.screenY === undefined) WorldMapControl.instance.screenY = 0;
        }
      }catch(e){}
      try{
        if(window.GameCache && GameCache.RoleCache && GameCache.RoleCache.musicKG !== 0){
          GameCache.RoleCache.isNoSound = null;
          if(window.SoundManager && SoundManager.instance && SoundManager.instance.getMusicOn() == 1 && !SoundManager.instance.currMusicName && window.GlobalUtils && GlobalUtils.playmainbgMusic){
            GlobalUtils.playmainbgMusic();
          }
        }
      }catch(e){}
      try{
        if(!window.__loadingRemoved){
          window.__loadingRemoved = true;
          var initDiv = document.getElementById('initDiv');
          if(initDiv){
            initDiv.style.display = 'none';
            initDiv.style.pointerEvents = 'none';
          }
        }
      }catch(e){}
      L('main scene inited, tables=' + Object.keys(Config.configMap||{}).length);
    }catch(e){ L('initMainScene ERR '+e.message); }
  }

  // ---- 11. 自动播放本地战斗（URL 带 autofight=1）----
  var fightTried = false;
  function autoFight(){
    try{
      if(fightTried) return;
      if(!/[?&]autofight=1/.test(location.search)) return;
      if(!window.__sceneInited) return;
      if(!window.GameCache || !GameCache.PartnerCache || !GameCache.PartnerCache.getTeamList(1)) return;
      if(!window.ProxyManager || !ProxyManager.instance || !ProxyManager.instance.strike) return;
      fightTried = true;
      GlobalVar.notShowFightView = false;
      ProxyManager.instance.strike.reqStrikeFight(1);
      L('autoFight: reqStrikeFight(1) sent');
      setTimeout(function(){
        try{
          if(window.GameCache && GameCache.FightCache && GameCache.FightCache.isFightReady){
            L('autoFight: FightCache.isFightReady via WS');
            return;
          }
          L('autoFight: WS fight timeout 4s, fallback fetch battle/fight.json');
          fetch('battle/fight.json').then(function(r){ return r.json(); }).then(function(d){
            try{
              d.id = d.id || 400123456;
              if(d.batch === undefined) d.batch = 0;
              if(!d.uid) d.uid = '9999';
              (d.player_infos||[]).forEach(function(p){ if(String(p.hp).indexOf('_') < 0) p.hp = p.hp + '_' + p.hp; });
              GameCache.FightCache.setFightData(d);
              L('autoFight: fallback replay started');
            }catch(e){ L('autoFight ERR ' + e.message); }
          }).catch(function(e){ L('autoFight fetch ERR ' + e.message); });
        }catch(e){ L('autoFight timeout ERR ' + e.message); }
      }, 4000);
    }catch(e){}
  }

  // ---- 13. 兜底主城背景（仅当 MainView 未加载 bgImg0 时才绘制）----
  function paintCityBg(){
    try{
      if(window.__bgPainted) return;
      if(!window.__sceneInited) return;
      var ml = window.LayerManager && LayerManager.instance && LayerManager.instance.mainLayer;
      if(ml){
        for(var j=0;j<ml.numChildren;j++){
          var ch = ml.getChildAt(j);
          if(ch && ch.bgImg0 && ch.bgImg0.source){ window.__bgPainted = true; return; }
        }
      }
      var st = egret.MainContext.instance.stage;
      var m = null;
      for(var i=0;i<st.numChildren;i++){ var c = st.getChildAt(i); if(c && typeof c.initMainGameScene === 'function') m = c; }
      if(!m) return;
      window.__bgPainted = true;
      RES.getResByUrl('resource/shj_assets/picture/bigbg/bahuangbg_a083a7f5.jpg', function(tex){
        try{
          var bmp = new egret.Bitmap(tex);
          bmp.width = st.stageWidth; bmp.height = st.stageHeight;
          var host = m._rootNode || m;
          host.addChildAt(bmp, 0);
          L('city bg painted');
        }catch(e){ L('paint ERR '+e.message); }
      }, null, RES.ResourceItem.TYPE_IMAGE);
    }catch(e){ L('paintCityBg ERR '+e.message); }
  }

  function removeLoginWhenOnline(){
    try{
      if(!window.GlobalVar || !GlobalVar.isOnline) return;
      if(window.__removedLogin) return;
      if(window.YUSDK && window.YUSDK.removeXYLogin){ window.__removedLogin = true; window.YUSDK.removeXYLogin(); L('xy login removed on online'); }
    }catch(e){}
  }

  function patchXYLoginSound(){
    try{
      if(!window.XYLogin || !XYLogin.LoginSound || !XYLogin.LoginSound.prototype) return;
      var p = XYLogin.LoginSound.prototype;
      if(p.__startPlayGuarded) return;
      p.__startPlayGuarded = true;
      p.init = function(node){
        try{
          var self = this;
          self.rootNode = node;
          self.soundData = self.getSaveData ? self.getSaveData() : {musicOn: 1, musicVol: 0.5};
          if(1 == self.soundData.musicOn && self.soundData.musicVol > 0 && window.RES){
            var snd = RES.getRes('login_mp3');
            self.sound = snd || null;
            if(snd){ self.startPlay(snd); }
            else if(RES.getResAsync){ RES.getResAsync('login_mp3', self.startPlay, self); }
          }
          if(window.egret && egret.Capabilities && 'iOS' == egret.Capabilities.os && window.RES){
            var isnd = RES.getRes('test_ios_mp3');
            self.iosSound = isnd || null;
            if(isnd && self.startPlayTest){ self.startPlayTest(isnd); }
            else if(RES.getResAsync && self.startPlayTest){ RES.getResAsync('test_ios_mp3', self.startPlayTest, self); }
          }
        }catch(e){}
      };
      p.startPlay = function(snd){
        try{
          var s = snd || this.sound;
          if(!s || !this.rootNode) return;
          this.sound = s;
          if(window.egret && egret.Sound) s.type = egret.Sound.MUSIC;
          if(typeof s.play === 'function'){
            var ch = s.play();
            this.soundChannel = ch || null;
            if(ch && this.soundData && typeof this.soundData.musicVol === 'number'){
              ch.volume = this.soundData.musicVol;
            }
            this.isPlaying = !!ch;
          }
        }catch(e){}
      };
      p.startPlayTest = function(snd){
        try{
          var self = this;
          var s = snd || self.iosSound;
          if(!self || !s || !self.rootNode) return;
          self.iosSound = s;
          self.rootNode.once(egret.TouchEvent.TOUCH_BEGIN, function(){
            try{
              if(self && self.iosSound && typeof self.iosSound.play === 'function'){
                self.iosSoundChannel = self.iosSound.play(0, 1);
                if(self.iosSoundChannel) self.iosSoundChannel.volume = 0;
              }
            }catch(e){}
          }, self);
        }catch(e){}
      };
      var _origClear = p.clear;
      if(typeof _origClear === 'function'){
        p.clear = function(){
          try{ _origClear.call(this); }catch(e){
            this.rootNode = null; this.sound = null; this.soundChannel = null; this.iosSound = null; this.iosSoundChannel = null; this.isPlaying = false;
          }
        };
      }
    }catch(e){}
  }

  function patchEButton(){
    try{
      if(window.EButton && EButton.prototype && EButton.prototype.initShow && !EButton.prototype.__initShowPatched){
        EButton.prototype.__initShowPatched = true;
        var _origEBInit = EButton.prototype.initShow;
        EButton.prototype.initShow = function(){
          var r = _origEBInit.apply(this, arguments);
          if(this.backParam && this.backParam.callback) this.touchEnabled = true;
          return r;
        };
      }
    }catch(e){}
  }

  var tick = setInterval(function(){
    try{ localStorage.setItem(__UID + '_junhai_GG','1'); localStorage.setItem('SHJ_ACCOUNT',__UID); }catch(e){}
    sdk(); ei(); bridge(); patchGlobalVar(); patchXYLoginSound(); patchEButton();
    try{
      if(window.RES && RES.setMaxLoadingThread && !RES.__maxThreadPatched){
        RES.__maxThreadPatched = true;
        RES.setMaxLoadingThread(16);
      }
    }catch(e){}
    if(window.Config && Config.configMap){
      if(window.GlobalVar && GlobalVar.versionCode === '__CLIENT_VER__'){
        // 2026: use official tables as-is, plus small idempotent compatibility layer (never 2020 fallback).
        if(Config.initSuccess && Object.keys(Config.configMap).length >= 490 && window.__shj2026InstallConfig && !Config.configMap.__shj2026Compat){
          try{ window.__shj2026InstallConfig(Config.configMap); Config.configMap.__shj2026Compat = true; }catch(e){}
        }
        if(window.__shj2026InstallPartnerVO) window.__shj2026InstallPartnerVO();
        if(window.__shj2026InstallActivityUrlGuard) window.__shj2026InstallActivityUrlGuard();
        if(window.__shj2026InstallActivityWindowGuards) window.__shj2026InstallActivityWindowGuards();
        if(window.__shj2026InstallSevenDayRuntime) window.__shj2026InstallSevenDayRuntime();
        if(window.GameCache && window.__shj2026InstallPartnerRuntime) window.__shj2026InstallPartnerRuntime(GameCache);
      } else ensureFallbackConfigs();
    }
    closeNotice(); removeLoginWhenOnline(); initMainScene(); paintCityBg(); autoFight();
    if(!clicked) autoStart();
    var d = (window.XYLogin && XYLogin.Utilss && XYLogin.Utilss.datas) || null;
    if(d){ d.serviceURL = __ORIGIN; if(!d.userId || d.userId==='undefined') d.userId=__UID; if(!d.serverId) d.serverId=1; if(!d.specialServerId) d.specialServerId=1; }
  }, 250);
})();</script>"""


def get_inject_html():
    cfg_ver = OFFICIAL_2026_CONFIG_VER if HAS_OFFICIAL_2026 else "1.0.local"
    res_ver = OFFICIAL_2026_RES_VER if HAS_OFFICIAL_2026 else ""
    return (
        INJECT_TEMPLATE
        .replace("__PORT__", str(PORT))
        .replace("__WS_PORT__", str(WS_PORT))
        .replace("__CFG_VER__", cfg_ver)
        .replace("__RES_VER__", res_ver)
        .replace("__CLIENT_VER__", OFFICIAL_2026_CLIENT_VER if HAS_OFFICIAL_2026_CLIENT else "27.0.0.265037_11161030")
    )


OFFICIAL_2026_COMPAT_PATH = os.path.join(MOCK_DIR, "official_2026_compat.js")
_LEGACY_ACT_OVERLAY_IDS = (
    "9010101", "9010201", "9010301", "9010401", "9010501",
    "9010601", "9010701", "9011001", "9011201", "9011301", "9012001",
)
_LEGACY_ACT_OVERLAY_CACHE = None


def _get_legacy_act_overlay() -> dict:
    """Lazy read-only whitelist extraction of 11 Wave-4 2020 activityConfig rows."""
    global _LEGACY_ACT_OVERLAY_CACHE
    if _LEGACY_ACT_OVERLAY_CACHE is not None:
        return _LEGACY_ACT_OVERLAY_CACHE
    out = {}
    try:
        import zipfile
        import config_loader
        cfg_path = getattr(config_loader, "CONFIG_DATA_PATH", "")
        if cfg_path and os.path.isfile(cfg_path):
            want = set(_LEGACY_ACT_OVERLAY_IDS)
            with zipfile.ZipFile(cfg_path, "r") as zf:
                for name in zf.namelist():
                    chunk = json.loads(zf.read(name).decode("utf-8"))
                    ac = chunk.get("activityConfig") if isinstance(chunk, dict) else None
                    if isinstance(ac, dict):
                        for aid in want:
                            if aid in ac and isinstance(ac[aid], dict):
                                out[aid] = ac[aid]
    except Exception as exc:
        sys.stderr.write("LEGACY ACT OVERLAY ERR: %s\n" % exc)
    _LEGACY_ACT_OVERLAY_CACHE = out
    return out


def _get_2026_compat_js():
    try:
        with open(OFFICIAL_2026_COMPAT_PATH, encoding="utf-8") as f:
            raw=f.read()
        overlay_json = json.dumps(_get_legacy_act_overlay(), ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        prefix = "window.__shj2026LegacyActOverlay=" + overlay_json + ";\n"
        return '<script id="shj-2026-compat">' + prefix + raw + '</script>\n'
    except OSError:
        return ""
INJECT = get_inject_html()

FAKE_SERVERS = [{
    "index": 1, "status": 0, "name": "本地一区", "g_name": "本地一区",
    "server_index": 1, "sid": 1, "server_name": "本地一区",
    "vgName": "本地服", "vip_only": 0, "is_recommend": 1,
    "is_new": 1, "open_time": "2026-12-01 10:00:00", "time": "2026-12-14 12:00:00", "level": 1,
}]

_SKIN_RES_CACHE = None

def _get_partner_skin_res_map() -> dict:
    """Lazy mapping of partnerSkinConfig skin_id -> res_id string for skincard fallback lookup."""
    global _SKIN_RES_CACHE
    if _SKIN_RES_CACHE is not None:
        return _SKIN_RES_CACHE
    mapping = {}
    try:
        import config_loader
        tbl = config_loader.get_table("partnerSkinConfig") or {}
        for k, v in tbl.items():
            if isinstance(v, dict) and v.get("res_id"):
                mapping[str(k)] = str(v["res_id"])
    except Exception as exc:
        sys.stderr.write("SKIN RES MAP ERR: %s\n" % exc)
    _SKIN_RES_CACHE = mapping
    return mapping

def _pick_first_existing_file(candidates):
    """Return the first existing non-empty file path from candidates, or None."""
    for cand in candidates:
        if cand and os.path.isfile(cand) and os.path.getsize(cand) > 0:
            return cand
    return None

def _pick_httpres_rel(rel_paths):
    """Resolve the first existing relative httpres_shj path across CACHE_DIR and ROOT."""
    bases = (
        os.path.join(CACHE_DIR, "h5", "httpres_shj"),
        os.path.join(ROOT, "h5", "httpres_shj"),
    )
    for rel in rel_paths:
        for base in bases:
            cand = os.path.join(base, rel)
            if os.path.isfile(cand) and os.path.getsize(cand) > 0:
                return cand
    return None

def _card_candidate_rels(stem: str) -> list:
    """Build ordered card/partnericon/roleicon relative fallback paths for a card or skin stem."""
    core = str(stem or "").strip()
    for suffix in ("_n", "_f", "_i", "_1"):
        if core.endswith(suffix):
            core = core[:-len(suffix)]
            break
    skin_res = _get_partner_skin_res_map().get(core, core)
    ids = []
    for cid in (skin_res, core):
        if cid and cid not in ids:
            ids.append(cid)
        m_series = re.match(r"^(12\d{4})\d{2}$", cid)
        if m_series:
            prefix = m_series.group(1)
            for star_tag in ("05", "03", "01"):
                alt = prefix + star_tag
                if alt not in ids:
                    ids.append(alt)
    rels = []
    want_n = str(stem or "").endswith("_n")
    for cid in ids:
        if want_n:
            rels.extend([f"card/{cid}_n.png", f"card/{cid}.png"])
        else:
            rels.extend([f"card/{cid}.png", f"card/{cid}_n.png"])
    for cid in ids:
        rels.extend([f"partnericon/{cid}_i.png", f"partnericon/{cid}_n.png", f"roleicon/{cid}_1.png"])
    rels.extend(["card/12010205.png", "card/12010105.png", "card/12010101_n.png", "card/12010205_n.png"])
    return rels

_DIR_IMAGE_FALLBACKS = {
    "fashioncard": {
        "stem_dirs": ("card/{stem}.png", "card/{stem}_n.png", "fullbodyicon/{stem}_f.jpg"),
        "jpg": ("h5/httpres_shj/fullbodyicon/12010205_f.jpg", "h5/httpres_shj/fullbodyicon/12010105_f.jpg"),
        "png": ("h5/httpres_shj/card/12010205.png", "h5/httpres_shj/card/12010105.png", "h5/httpres_shj/card/12010101_n.png"),
    },
    "hero": {
        "stem_dirs": ("roleicon/{stem}_1.png", "roleicon/{stem}.png", "partnericon/{stem}_i.png", "card/{stem}.png"),
        "jpg": ("h5/httpres_shj/fullbodyicon/12010105_f.jpg",),
        "png": ("h5/httpres_shj/roleicon/12010105_1.png", "h5/httpres_shj/roleicon/0_1_1.png", "h5/httpres_shj/card/12010205.png"),
    },
    "boss": {
        "stem_dirs": ("partnericon/{stem}_i.png", "roleicon/{stem}_1.png", "card/{stem}.png"),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg", "h5/httpres_shj/fullbodyicon/12010205_f.jpg"),
        "png": ("h5/httpres_shj/partnericon/12010105_i.png", "h5/httpres_shj/roleicon/12010105_1.png", "h5/httpres_shj/card/12010205.png"),
    },
    "citySkin": {
        "stem_dirs": ("home/{stem}.jpg", "picture/{stem}.png"),
        "jpg": ("h5/httpres_shj/home/home1.jpg", "h5/httpres_shj/maps/map_01.jpg"),
        "png": ("h5/httpres_shj/picture/villa_01.png", "resource/shj_assets/picture/smallbg/formation_bg2_ae80efd.png", "h5/httpres_shj/picture/cbx_01.png"),
    },
    "monument": {
        "stem_dirs": ("itemicon/{stem}.png", "equipicon/{stem}.png"),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/picture/gbx_01.png", "resource/shj_assets/picture/smallbg/tower_item_bg0_253f313b.png", "h5/httpres_shj/picture/cbx_01.png"),
    },
    "godStone": {
        "stem_dirs": ("itemicon/{stem}.png", "equipicon/{stem}.png"),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/itemicon/200000002.png", "h5/httpres_shj/itemicon/200000001.png"),
    },
    "godRankTitle": {
        "stem_dirs": ("otherWorldArena/{stem}.png",),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/otherWorldArena/bullring_rank_1.png", "h5/httpres_shj/picture/txt_vip_6.png", "h5/httpres_shj/warrule/explain_1_p.png"),
    },
    "activityicon": {
        "stem_dirs": ("activityicon/{stem}.png", "itemicon/{stem}.png"),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/activityicon/9000601.png", "resource/shj_assets/picture/activity/act_tab_l_8fe1de18.png", "h5/httpres_shj/picture/cbx_01.png"),
    },
    "systemicon": {
        "stem_dirs": ("itemicon/{stem}.png", "skillicon/{stem}.png", "activityicon/{stem}.png"),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/activityicon/9000601.png", "h5/httpres_shj/picture/cbx_01.png", "h5/httpres_shj/itemicon/200000001.png"),
    },
    "identity": {
        "stem_dirs": ("roleicon/{stem}_1.png",),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/picture/txt_vip_6.png", "h5/httpres_shj/otherWorldArena/bullring_rank_1.png", "h5/httpres_shj/roleicon/0_1_1.png"),
    },
    "information": {
        "stem_dirs": ("roleicon/{stem}_1.png", "card/{stem}.png"),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg", "h5/httpres_shj/fullbodyicon/12010205_f.jpg"),
        "png": ("h5/httpres_shj/card/12010205.png", "h5/httpres_shj/roleicon/12010105_1.png", "h5/httpres_shj/picture/cbx_01.png"),
    },
    "roleicon": {
        "stem_dirs": ("roleicon/{stem}.png", "roleicon/{stem}_1.png", "partnericon/{stem}_i.png"),
        "jpg": ("h5/httpres_shj/fullbodyicon/12010105_f.jpg",),
        "png": ("h5/httpres_shj/roleicon/12010105_1.png", "h5/httpres_shj/roleicon/0_1_1.png"),
    },
    "partnericon": {
        "stem_dirs": ("partnericon/{stem}.png", "partnericon/{stem}_i.png", "roleicon/{stem}_1.png"),
        "jpg": ("h5/httpres_shj/fullbodyicon/12010105_f.jpg",),
        "png": ("h5/httpres_shj/partnericon/12010105_i.png", "h5/httpres_shj/roleicon/12010105_1.png"),
    },
    "bufficon": {
        "stem_dirs": ("bufficon/{stem}.png", "skillicon/{stem}.png"),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/bufficon/3010032.png", "h5/httpres_shj/bufficon/3023021.png"),
    },
    "fighticon": {
        "stem_dirs": ("fighticon/{stem}.png",),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/fighticon/zy_1.png", "h5/httpres_shj/fighticon/zyzh_23.png"),
    },
    "otherWorldArena": {
        "stem_dirs": ("otherWorldArena/{stem}.png",),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/otherWorldArena/bullring_rank_1.png",),
    },
    "warrule": {
        "stem_dirs": ("warrule/{stem}.png",),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/warrule/explain_1_p.png",),
    },
    "exclusive": {
        "stem_dirs": ("equipicon/{stem}.png", "itemicon/{stem}.png"),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/equipicon/206112100.png", "h5/httpres_shj/itemicon/200000002.png"),
    },
    "unlockicon": {
        "stem_dirs": ("activityicon/{stem}.png", "itemicon/{stem}.png"),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/activityicon/9000601.png", "h5/httpres_shj/picture/cbx_01.png"),
    },
    "skillword": {
        "stem_dirs": ("skillicon/{stem}.png",),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/skillicon/300000001.png",),
    },
    "goddevil": {
        "stem_dirs": ("card/{stem}.png", "roleicon/{stem}_1.png"),
        "jpg": ("h5/httpres_shj/fullbodyicon/12010205_f.jpg",),
        "png": ("h5/httpres_shj/card/12010205.png", "h5/httpres_shj/roleicon/12010105_1.png"),
    },
    "planebattle": {
        "stem_dirs": ("fighticon/{stem}.png",),
        "jpg": ("h5/httpres_shj/maps/map_01.jpg",),
        "png": ("h5/httpres_shj/battlefield/box_1.png", "h5/httpres_shj/picture/cbx_01.png"),
    },
    "battlefield": {
        "stem_dirs": ("battlefield/{stem}.png",),
        "jpg": ("h5/httpres_shj/maps/map_01.jpg",),
        "png": ("h5/httpres_shj/battlefield/box_1.png", "h5/httpres_shj/battlefield/box_2.png"),
    },
    "antique": {
        "stem_dirs": ("itemicon/{stem}.png", "equipicon/{stem}.png"),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/itemicon/200000002.png", "h5/httpres_shj/equipicon/206112100.png"),
    },
    "divine": {
        "stem_dirs": ("equipicon/{stem}.png", "itemicon/{stem}.png"),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/equipicon/206112100.png", "h5/httpres_shj/itemicon/200000002.png"),
    },
    "divine_soldiers": {
        "stem_dirs": ("equipicon/{stem}.png", "itemicon/{stem}.png"),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/equipicon/206112100.png", "h5/httpres_shj/itemicon/200000002.png"),
    },
    "magicalpower": {
        "stem_dirs": ("skillicon/{stem}.png", "itemicon/{stem}.png"),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/skillicon/300000001.png",),
    },
    "beastblood": {
        "stem_dirs": ("itemicon/{stem}.png",),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/itemicon/200000002.png",),
    },
    "book": {
        "stem_dirs": ("itemicon/{stem}.png",),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/itemicon/200000001.png",),
    },
    "recipe": {
        "stem_dirs": ("itemicon/{stem}.png",),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/itemicon/200000001.png",),
    },
    "fish": {
        "stem_dirs": ("itemicon/{stem}.png",),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/itemicon/200000001.png",),
    },
    "greece": {
        "stem_dirs": ("card/{stem}.png", "picture/{stem}.png"),
        "jpg": ("h5/httpres_shj/home/home1.jpg",),
        "png": ("h5/httpres_shj/picture/cbx_01.png",),
    },
    "abysm": {
        "stem_dirs": ("card/{stem}.png", "picture/{stem}.png"),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/picture/cbx_01.png",),
    },
    "recruit": {
        "stem_dirs": ("card/{stem}.png", "picture/{stem}.png"),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/picture/cbx_01.png",),
    },
    "rule": {
        "stem_dirs": ("warrule/{stem}.png",),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/warrule/explain_1_p.png",),
    },
    "section": {
        "stem_dirs": ("section/{stem}.jpg", "section/{stem}.png"),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/section/zj_name_1.png",),
    },
    "home": {
        "stem_dirs": ("home/{stem}.jpg",),
        "jpg": ("h5/httpres_shj/home/home1.jpg",),
        "png": ("h5/httpres_shj/picture/villa_01.png",),
    },
    "maps": {
        "stem_dirs": ("maps/{stem}.jpg",),
        "jpg": ("h5/httpres_shj/maps/map_01.jpg",),
        "png": ("h5/httpres_shj/picture/cbx_01.png",),
    },
    "miniGame": {
        "stem_dirs": ("itemicon/{stem}.png", "picture/{stem}.png"),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/picture/cbx_01.png", "h5/httpres_shj/activityicon/9000601.png"),
    },
    "kings": {
        "stem_dirs": ("picture/{stem}.png", "itemicon/{stem}.png"),
        "jpg": ("h5/httpres_shj/maps/map_01.jpg",),
        "png": ("h5/httpres_shj/picture/cbx_01.png", "h5/httpres_shj/battlefield/box_1.png"),
    },
    "mist": {
        "stem_dirs": ("picture/{stem}.png", "itemicon/{stem}.png"),
        "jpg": ("h5/httpres_shj/maps/map_01.jpg",),
        "png": ("h5/httpres_shj/picture/cbx_01.png", "h5/httpres_shj/battlefield/box_2.png"),
    },
    "action": {
        "stem_dirs": ("roleicon/{stem}_1.png", "card/{stem}.png"),
        "jpg": ("h5/httpres_shj/fullbodyicon/12010205_f.jpg",),
        "png": ("h5/httpres_shj/card/12010205.png", "h5/httpres_shj/roleicon/12010105_1.png"),
    },
    "particle_effect": {
        "stem_dirs": ("skillicon/{stem}.png",),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/picture/cbx_01.png",),
    },
    "devilWay": {
        "stem_dirs": ("card/{stem}.png", "roleicon/{stem}_1.png", "picture/{stem}.png"),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/card/12010205.png", "h5/httpres_shj/picture/cbx_01.png"),
    },
    "treasure": {
        "stem_dirs": ("itemicon/{stem}.png", "equipicon/{stem}.png", "picture/{stem}.png"),
        "jpg": ("h5/httpres_shj/picture/xtyg_01.jpg",),
        "png": ("h5/httpres_shj/itemicon/200000003.png", "h5/httpres_shj/picture/cbx_01.png"),
    },
    "abyss": {
        "stem_dirs": ("card/{stem}.png", "picture/{stem}.png"),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/picture/cbx_01.png",),
    },
    "fazhen": {
        "stem_dirs": ("equipicon/{stem}.png", "itemicon/{stem}.png", "skillicon/{stem}.png"),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/skillicon/300000001.png", "h5/httpres_shj/picture/cbx_01.png"),
    },
    "name": {
        "stem_dirs": ("itemicon/{stem}.png", "picture/{stem}.png"),
        "jpg": ("h5/httpres_shj/section/zj_figure_1.jpg",),
        "png": ("h5/httpres_shj/picture/txt_vip_6.png", "h5/httpres_shj/picture/cbx_01.png"),
    },
}

def _build_patched_dragonbones_asset(sub_norm: str):
    """Synthesize patched DragonBones ske.dbbin / tex.json so armature & atlas names match request stem."""
    m = re.match(r"(?:effect[^/]*|action[^/]*/[^/]+)/([^/]+?)_(ske\.dbbin|tex\.json)$", sub_norm)
    if not m:
        return None
    req_stem, sfx = m.group(1), m.group(2)
    base_stem = req_stem[:-3] if req_stem.endswith("_db") else req_stem
    tpl_path = _pick_httpres_rel([
        f"effect/{req_stem}_{sfx}",
        f"effect/{base_stem}_{sfx}",
        f"effect/500000890_{sfx}",
    ])
    if not tpl_path:
        return None
    with open(tpl_path, "rb") as f:
        raw = f.read()
    if sfx == "ske.dbbin":
        if len(raw) >= 12 and raw[:4] == b"DBDT":
            magic, ver, hlen = struct.unpack_from("<4s4sI", raw, 0)
            if 12 + hlen <= len(raw):
                hdr_obj = json.loads(raw[12:12 + hlen].decode("utf-8", errors="ignore"))
                hdr_obj["name"] = req_stem
                arms = hdr_obj.get("armature")
                if isinstance(arms, list) and arms and isinstance(arms[0], dict):
                    arms[0]["name"] = req_stem
                new_hdr = json.dumps(hdr_obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
                # Keep 12 + len(new_hdr) 4-byte aligned so Int16Array/Float32Array slices in JS never RangeError.
                pad_len = (-len(new_hdr)) % 4
                if pad_len:
                    new_hdr += b" " * pad_len
                patched = struct.pack("<4s4sI", magic, ver, len(new_hdr)) + new_hdr + raw[12 + hlen:]
                return patched, "application/octet-stream"
        return raw, "application/octet-stream"
    tex_obj = json.loads(raw.decode("utf-8", errors="ignore"))
    tex_obj["name"] = req_stem
    tex_obj["imagePath"] = f"{req_stem}_tex.png"
    return json.dumps(tex_obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8"

_CHAT_BUBBLE_PNG_CACHE = None
_HEAD_FRAME_PNG_CACHE = None


def _decode_rgba_png(raw: bytes):
    """Decode an uncompressed/filtered 8-bit RGBA PNG into (width, height, row_bytearrays)."""
    if len(raw) < 24 or raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Not a valid PNG")
    pos = 8
    width = height = 0
    idat = bytearray()
    while pos + 8 <= len(raw):
        ln, ctype = struct.unpack_from(">I4s", raw, pos)
        payload = raw[pos + 8:pos + 8 + ln]
        pos += 12 + ln
        if ctype == b"IHDR":
            width, height, bpp, col, _, _, ilace = struct.unpack(">IIBBBBB", payload)
            if bpp != 8 or col != 6 or ilace != 0:
                raise ValueError(f"Unsupported PNG IHDR format bpp={bpp} col={col} ilace={ilace}")
        elif ctype == b"IDAT":
            idat.extend(payload)
        elif ctype == b"IEND":
            break
    decompressed = zlib.decompress(bytes(idat))
    stride = width * 4
    rows = []
    prev = bytearray(stride)
    idx = 0
    for _ in range(height):
        ftype = decompressed[idx]
        idx += 1
        scan = decompressed[idx:idx + stride]
        idx += stride
        cur = bytearray(stride)
        if ftype == 0:
            cur[:] = scan
        elif ftype == 1:
            for i in range(stride):
                cur[i] = (scan[i] + (cur[i - 4] if i >= 4 else 0)) & 0xFF
        elif ftype == 2:
            for i in range(stride):
                cur[i] = (scan[i] + prev[i]) & 0xFF
        elif ftype == 3:
            for i in range(stride):
                a = cur[i - 4] if i >= 4 else 0
                cur[i] = (scan[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(stride):
                a = cur[i - 4] if i >= 4 else 0
                b = prev[i]
                c = prev[i - 4] if i >= 4 else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                cur[i] = (scan[i] + pr) & 0xFF
        else:
            raise ValueError(f"Unsupported PNG filter {ftype}")
        rows.append(cur)
        prev = cur
    return width, height, rows


def _encode_rgba_png(width: int, height: int, rows) -> bytes:
    """Encode 8-bit RGBA scanline rows into a standalone PNG binary."""
    def _chunk(ctype: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", zlib.crc32(ctype + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    raw = bytearray()
    for row in rows:
        raw.append(0)
        raw.extend(row)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(bytes(raw), 6))
        + _chunk(b"IEND", b"")
    )


def _get_chat_bubble_png() -> bytes:
    """Crop chat_mes_bg (72x53) and place at (offX=9, offY=22) in 103x97 transparent PNG."""
    global _CHAT_BUBBLE_PNG_CACHE
    if _CHAT_BUBBLE_PNG_CACHE is not None:
        return _CHAT_BUBBLE_PNG_CACHE
    sheet_png = os.path.join(ROOT, "resource", "shj_assets", "picture", "sheet", "chat_f50dd2cd.png")
    sheet_json = os.path.join(ROOT, "resource", "shj_assets", "picture", "sheet", "chat_3fa06e4b.json")
    try:
        x, y, w, h = 679, 115, 72, 53
        off_x, off_y, src_w, src_h = 9, 22, 103, 97
        if os.path.isfile(sheet_json):
            with open(sheet_json, "r", encoding="utf-8") as fj:
                meta = (json.load(fj).get("frames") or {}).get("chat_mes_bg") or {}
            if all(k in meta for k in ("x", "y", "w", "h")):
                x, y, w, h = int(meta["x"]), int(meta["y"]), int(meta["w"]), int(meta["h"])
            if all(k in meta for k in ("offX", "offY", "sourceW", "sourceH")):
                off_x, off_y = int(meta["offX"]), int(meta["offY"])
                src_w, src_h = int(meta["sourceW"]), int(meta["sourceH"])
        with open(sheet_png, "rb") as fp:
            sw, sh, srows = _decode_rgba_png(fp.read())
        if x + w <= sw and y + h <= sh and off_x + w <= src_w and off_y + h <= src_h:
            canvas = [bytearray(src_w * 4) for _ in range(src_h)]
            for idx_y in range(h):
                canvas[off_y + idx_y][off_x * 4:(off_x + w) * 4] = srows[y + idx_y][x * 4:(x + w) * 4]
            _CHAT_BUBBLE_PNG_CACHE = _encode_rgba_png(src_w, src_h, canvas)
            return _CHAT_BUBBLE_PNG_CACHE
    except Exception as exc:
        sys.stderr.write("CHAT BUBBLE CROP ERR: %s\n" % exc)
    fb_rows = [bytearray(103 * 4) for _ in range(97)]
    for ry in range(22, 75):
        fb_rows[ry][9 * 4:81 * 4] = bytes([151, 195, 201, 235] * 72)
    _CHAT_BUBBLE_PNG_CACHE = _encode_rgba_png(103, 97, fb_rows)
    return _CHAT_BUBBLE_PNG_CACHE


def _get_head_frame_png() -> bytes:
    """Generate and cache a 106x106 transparent-center circular ring frame PNG."""
    global _HEAD_FRAME_PNG_CACHE
    if _HEAD_FRAME_PNG_CACHE is not None:
        return _HEAD_FRAME_PNG_CACHE
    size = 106
    center = (size - 1) / 2.0
    r_inner, r_outer = 46.5, 51.5
    rows = []
    for py in range(size):
        row = bytearray(size * 4)
        dy = py - center
        for px in range(size):
            dx = px - center
            dist = math.hypot(dx, dy)
            if r_inner <= dist <= r_outer:
                edge = min(dist - r_inner, r_outer - dist, 1.0)
                alpha = int(max(40, min(255, round(240 * edge))))
                off = px * 4
                row[off] = 242
                row[off + 1] = 204
                row[off + 2] = 112
                row[off + 3] = alpha
        rows.append(row)
    _HEAD_FRAME_PNG_CACHE = _encode_rgba_png(size, size, rows)
    return _HEAD_FRAME_PNG_CACHE


def _ensure_roleicon_special_file(kind: str) -> str:
    """Materialize cached PNG for talk/dhk or hf_* roleicon fallback lookups returning a path."""
    fname = "_chat_mes_bg.png" if kind == "bubble" else "_hf_ring.png"
    out_fp = os.path.join(CACHE_DIR, "h5", "httpres_shj", "roleicon", fname)
    data = _get_chat_bubble_png() if kind == "bubble" else _get_head_frame_png()
    needs_write = not (os.path.isfile(out_fp) and os.path.getsize(out_fp) > 0)
    if not needs_write and kind == "bubble":
        with open(out_fp, "rb") as ef:
            if ef.read(24) != data[:24]:
                needs_write = True
    if needs_write:
        os.makedirs(os.path.dirname(out_fp), exist_ok=True)
        tmp = out_fp + ".tmp.%d" % threading.get_ident()
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, out_fp)
    return out_fp


def _ensure_transparent_effect_tex_file(width: int = 896, height: int = 581) -> str:
    """Materialize a cached full-size transparent RGBA PNG for missing effect/effect2 textures."""
    out_fp = os.path.join(CACHE_DIR, "_synth", "blank_effect_tex.png")
    needs_write = not (os.path.isfile(out_fp) and os.path.getsize(out_fp) > 200)
    if not needs_write:
        try:
            with open(out_fp, "rb") as ef:
                hdr = ef.read(24)
            if len(hdr) < 24 or hdr[:8] != b"\x89PNG\r\n\x1a\n":
                needs_write = True
            else:
                cw, ch = struct.unpack(">II", hdr[16:24])
                if cw != width or ch != height:
                    needs_write = True
        except Exception:
            needs_write = True
    if needs_write:
        zero_row = bytearray(width * 4)
        data = _encode_rgba_png(width, height, [zero_row] * height)
        os.makedirs(os.path.dirname(out_fp), exist_ok=True)
        tmp = out_fp + ".tmp.%d" % threading.get_ident()
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, out_fp)
    return out_fp


def resolve_httpres_fallback(sub: str, fname=None):
    """Resolve missing /h5/httpres_shj/* requests to real local textures instead of 1x1 blank."""
    norm_sub = str(sub or "").replace("\\", "/").lstrip("/")
    bname = fname if fname is not None else os.path.basename(norm_sub)
    low_sub = norm_sub.lower()
    if bname.startswith("fetterimg_") and bname.endswith(".png"):
        return os.path.join(ROOT, "resource", "shj_assets", "picture", "smallbg", "fettercard_bg_25f97029.png")
    if bname.startswith("box_pro") and bname.endswith(".png"):
        return os.path.join(ROOT, "h5", "httpres_shj", "picture", "cbx_01.png")

    m_eq = re.match(r"equipicon[^/]*/(\d+)\.png$", norm_sub)
    if m_eq:
        eid = m_eq.group(1)
        slot = eid[4] if len(eid) >= 5 else "1"
        slot_map = {
            "1": "206112100.png",
            "2": "206123100.png",
            "3": "206132100.png",
            "4": "206142100.png",
        }
        target_name = slot_map.get(slot, "206112100.png")
        hit = _pick_httpres_rel([f"equipicon/{target_name}"])
        if hit:
            return hit

    m_it = re.match(r"itemicon[^/]*/([^/]+\.png)$", norm_sub)
    if m_it:
        iname = m_it.group(1)
        stem = iname[:-4]
        alt_names = [iname]
        alt_names.append((stem[:-5] + ".png") if stem.endswith("_icon") else (stem + "_icon.png"))
        alt_names.extend(["200000001.png", "205000300.png"])
        hit = _pick_httpres_rel([f"itemicon/{a}" for a in alt_names])
        if hit:
            return hit

    m_sk = re.match(r"skillicon[^/]*/([^/]+\.png)$", norm_sub)
    if m_sk:
        sname = m_sk.group(1)
        stem = sname[:-4]
        sk_alts = [sname]
        if stem.endswith("_g"):
            sk_alts.append(stem[:-2] + ".png")
        sk_alts.append("300000001.png")
        hit = _pick_httpres_rel([f"skillicon/{a}" for a in sk_alts])
        if hit:
            return hit

    m_ar = re.match(r"artifact[^/]*/([^/]+\.png)$", norm_sub)
    if m_ar:
        aname = m_ar.group(1)
        ar_alts = [aname]
        if aname.startswith("b_") and aname.endswith(".png"):
            aid = aname[2:-4]
            ar_alts.extend([f"sq_{aid}_l.png", f"sq_{aid}.png"])
        ar_alts.extend(["sq_12900100_l.png", "sq_12900100.png"])
        hit = _pick_httpres_rel([f"artifact/{a}" for a in ar_alts])
        if hit:
            return hit
        hit = _pick_httpres_rel(["equipicon/206112100.png", "itemicon/200000002.png", "picture/cbx_01.png"])
        if hit:
            return hit

    m_skin = re.match(r"skincard[^/]*/([^/]+\.(?:png|jpg))$", norm_sub)
    if m_skin:
        sname = m_skin.group(1)
        s_stem = os.path.splitext(sname)[0]
        hit = _pick_httpres_rel([f"skincard/{sname}"] + _card_candidate_rels(s_stem))
        if hit:
            return hit

    m_card = re.match(r"card[^/]*/([^/]+\.png)$", norm_sub)
    if m_card:
        cname = m_card.group(1)
        cstem = cname[:-4]
        pub = cstem.split("_")[0]
        if pub.startswith("12900"):
            hit_sq = _pick_httpres_rel([f"artifact/sq_{pub}.png", f"artifact/sq_{pub}_l.png", "artifact/sq_12900100.png"])
            if hit_sq:
                return hit_sq
        hit = _pick_httpres_rel(_card_candidate_rels(cstem))
        if hit:
            return hit

    if re.match(r"picture[^/]*/act_mibao_main_bg[^/]*\.(jpg|png)$", norm_sub):
        hit = _pick_first_existing_file((
            os.path.join(ROOT, "resource", "shj_assets", "picture", "bigbg", "act_mibao_main_bg_3857a4b.jpg"),
            os.path.join(ROOT, "h5", "httpres_shj", "picture", "xtyg_01.jpg"),
        ))
        if hit:
            return hit

    m_pic = re.match(r"picture[^/]*/shanggu_dlc_bg[^/]*\.(jpg|png)$", norm_sub)
    if m_pic:
        cands = []
        if m_pic.group(1) == "jpg":
            cands.append(os.path.join(ROOT, "resource", "shj_assets", "picture", "bigbg", "lilians_main_bg_2ed06354.jpg"))
        cands.append(os.path.join(ROOT, "h5", "httpres_shj", "picture", "cbx_01.png"))
        hit = _pick_first_existing_file(cands)
        if hit:
            return hit

    if re.match(r"picture[^/]*/tab_.*\.png$", norm_sub):
        hit = _pick_first_existing_file((
            os.path.join(ROOT, "resource", "shj_assets", "picture", "activity", "act_tab_l_8fe1de18.png"),
            os.path.join(ROOT, "h5", "httpres_shj", "picture", "cbx_01.png"),
        ))
        if hit:
            return hit

    if re.match(r"devilWay[^/]*/([^/]+\.(?:png|jpg))$", norm_sub):
        cands = []
        if low_sub.endswith(".jpg"):
            cands.append(os.path.join(ROOT, "resource", "shj_assets", "picture", "bigbg", "lilians_main_bg_2ed06354.jpg"))
        cands.append(os.path.join(ROOT, "h5", "httpres_shj", "picture", "cbx_01.png"))
        hit = _pick_first_existing_file(cands)
        if hit:
            return hit

    if re.match(r"fullbodyicon[^/]*/([^/]+\.(?:png|jpg))$", norm_sub):
        if low_sub.endswith(".jpg"):
            hit = _pick_httpres_rel([
                "fullbodyicon/12010205_f.jpg",
                "fullbodyicon/12010105_f.jpg",
                "fullbodyicon/12010101_f.jpg",
            ])
            if hit:
                return hit
        hit = _pick_first_existing_file((os.path.join(ROOT, "h5", "httpres_shj", "picture", "cbx_01.png"),))
        if hit:
            return hit

    m_eff_full = re.match(r"effect2[^/]*/.*_full_stand_(mc\.json|tex\.png)$", norm_sub)
    if m_eff_full:
        sfx = m_eff_full.group(1)
        hit = _pick_httpres_rel([f"action2/12010105/12010105_full_stand_{sfx}"])
        if hit:
            return hit

    m_attr = re.match(r"picture[^/]*/attr_icon_(\d+)\.png$", norm_sub)
    if m_attr:
        aid = int(m_attr.group(1))
        aname = "act_otherworld_attr1_237adc23.png" if (aid % 2 == 1) else "act_otherworld_attr2_6a31431e.png"
        hit = _pick_first_existing_file((
            os.path.join(ROOT, "resource", "shj_assets", "picture", "activity", aname),
            os.path.join(ROOT, "h5", "httpres_shj", "picture", "cbx_01.png"),
        ))
        if hit:
            return hit

    if re.match(r"picture[^/]*/[^/]*_bz\.png$", norm_sub):
        hit = _pick_first_existing_file((
            os.path.join(ROOT, "h5", "httpres_shj", "section", "zj_name_1.png"),
            os.path.join(ROOT, "h5", "httpres_shj", "picture", "cbx_01.png"),
        ))
        if hit:
            return hit

    if re.match(r"picture[^/]*/common_bg1_jpg\.png$", norm_sub):
        hit = _pick_first_existing_file((
            os.path.join(ROOT, "resource", "shj_assets", "picture", "smallbg", "tower_item_bg0_253f313b.png"),
            os.path.join(ROOT, "h5", "httpres_shj", "picture", "cbx_01.png"),
        ))
        if hit:
            return hit

    if re.match(r"picture[^/]*/xianmai_\d+\.png$", norm_sub):
        hit = _pick_first_existing_file((
            os.path.join(ROOT, "h5", "httpres_shj", "picture", "villa_01.png"),
            os.path.join(ROOT, "h5", "httpres_shj", "picture", "cbx_01.png"),
        ))
        if hit:
            return hit

    if re.match(r"map/minecontestmap/\d+_\d+\.(jpg|png)$", norm_sub):
        hit = _pick_first_existing_file((os.path.join(ROOT, "h5", "httpres_shj", "map", "minecontestmap", "t.jpg"),))
        if hit:
            return hit

    m_xm_eff = re.match(r"effect2[^/]*/50000072\d+_(mc\.json|tex\.png)$", norm_sub)
    if m_xm_eff:
        if m_xm_eff.group(1) == "tex.png":
            return _ensure_transparent_effect_tex_file()
        hit = _pick_first_existing_file((os.path.join(ROOT, "h5", "httpres_shj", "effect2", "500000003_" + m_xm_eff.group(1)),))
        if hit:
            return hit

    if re.match(r"treasure[^/]*/[^/]+\.png$", norm_sub):
        hit = _pick_first_existing_file((
            os.path.join(ROOT, "resource", "shj_assets", "picture", "activity", "treasure_item_icon_ff46cb45.png"),
            os.path.join(ROOT, "h5", "httpres_shj", "itemicon", "200000016.png"),
            os.path.join(ROOT, "h5", "httpres_shj", "picture", "cbx_01.png"),
        ))
        if hit:
            return hit

    if re.match(r"fazhen[^/]*/[^/]+\.png$", norm_sub):
        hit = _pick_first_existing_file((
            os.path.join(ROOT, "resource", "shj_assets", "picture", "activity", "act_fazhen1_bg_f7babbba.png"),
            os.path.join(ROOT, "h5", "httpres_shj", "picture", "cbx_01.png"),
        ))
        if hit:
            return hit

    if re.match(r"caricon[^/]*/[^/]+\.(?:png|jpg)$", norm_sub):
        hit = _pick_httpres_rel([f"caricon/{bname}", "caricon/210012201.png", "caricon/210013301.png", "caricon/210014401.png"])
        if hit:
            return hit

    if re.match(r"dan[^/]*/[^/]+\.(?:png|jpg)$", norm_sub):
        hit = _pick_first_existing_file((
            os.path.join(ROOT, "h5", "httpres_shj", "otherWorldArena", "bullring_rank_1.png"),
            os.path.join(ROOT, "h5", "httpres_shj", "picture", "txt_vip_6.png"),
            os.path.join(ROOT, "h5", "httpres_shj", "fighticon", "zy_1.png"),
        ))
        if hit:
            return hit

    if re.match(r"potential[^/]*/[^/]+\.(?:png|jpg)$", norm_sub):
        hit = _pick_httpres_rel([f"itemicon/{bname}", "itemicon/200000002.png", "itemicon/200000001.png"])
        if hit:
            return hit

    m_eff = re.match(r"effect[^/]*/([^/]+?)_(?:db_)?(ske\.dbbin|tex\.json|tex\.png)$", norm_sub)
    if m_eff:
        eff_id, eff_sfx = m_eff.group(1), m_eff.group(2)
        hit = _pick_httpres_rel([
            f"effect/{eff_id}_{eff_sfx}",
            f"effect/500000890_{eff_sfx}",
        ])
        if hit:
            return hit
        if eff_sfx == "tex.png":
            return _ensure_transparent_effect_tex_file()

    m_eff2_tex = re.match(r"effect2[^/]*/([^/]+?)_tex\.png$", norm_sub)
    if m_eff2_tex:
        eff2_id = m_eff2_tex.group(1)
        hit = _pick_httpres_rel([f"effect2/{eff2_id}_tex.png"])
        if hit:
            return hit
        return _ensure_transparent_effect_tex_file()

    if re.match(r"picture[^/]*/\d+_bg\.png$", norm_sub):
        hit = _pick_first_existing_file((
            os.path.join(ROOT, "resource", "shj_assets", "picture", "smallbg", "formation_bg2_ae80efd.png"),
            os.path.join(ROOT, "h5", "httpres_shj", "picture", "cbx_01.png"),
        ))
        if hit:
            return hit

    if re.match(r"roleicon[^/]*/[^/]+_(?:talk|dhk)\.png$", norm_sub):
        return _ensure_roleicon_special_file("bubble")
    if re.match(r"roleicon[^/]*/hf_[^/]+\.png$", norm_sub):
        hit = _pick_httpres_rel(["roleicon/hf_60100001.png"])
        return hit or _ensure_roleicon_special_file("frame")

    m_dir = re.match(r"([^/]+)/(?:.+/)?([^/]+)$", norm_sub)
    if m_dir and (low_sub.endswith(".png") or low_sub.endswith(".jpg")):
        raw_dir, file_tail = m_dir.group(1), m_dir.group(2)
        dir_key = raw_dir if raw_dir in _DIR_IMAGE_FALLBACKS else raw_dir.split("_", 1)[0]
        spec = _DIR_IMAGE_FALLBACKS.get(dir_key)
        if spec:
            stem = os.path.splitext(file_tail)[0]
            core_stem = stem
            for sfx in ("_n", "_f", "_i", "_1"):
                if core_stem.endswith(sfx):
                    core_stem = core_stem[:-len(sfx)]
                    break
            stem_rels = [tpl.format(stem=core_stem) for tpl in spec.get("stem_dirs", ())]
            hit = _pick_httpres_rel(stem_rels)
            if hit:
                return hit
            ext_key = "jpg" if low_sub.endswith(".jpg") else "png"
            fallback_rels = list(spec.get(ext_key, ())) + list(spec.get("png" if ext_key == "jpg" else "jpg", ()))
            hit = _pick_first_existing_file(
                [os.path.join(CACHE_DIR, r) for r in fallback_rels]
                + [os.path.join(ROOT, r) for r in fallback_rels]
            )
            if hit:
                return hit

    m_pic_any = re.match(r"picture[^/]*/([^/]+)\.(?:png|jpg|jpeg|webp)$", norm_sub, re.IGNORECASE)
    if m_pic_any:
        p_stem = m_pic_any.group(1)
        hit = _pick_httpres_rel([
            f"picture/{p_stem}.png",
            f"picture/{p_stem}.jpg",
            f"picture/{p_stem}.jpeg",
            f"picture/{p_stem}.webp",
        ])
        if hit:
            return hit
        if low_sub.endswith(".jpg"):
            return _pick_first_existing_file((
                os.path.join(ROOT, "h5", "httpres_shj", "section", "zj_figure_1.jpg"),
                os.path.join(ROOT, "h5", "httpres_shj", "home", "home1.jpg"),
            ))
        return _pick_first_existing_file((os.path.join(ROOT, "h5", "httpres_shj", "picture", "cbx_01.png"),))

    return None

class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=ROOT, **kw)

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (self.command, self.path))
        sys.stderr.flush()

    def _request_origin(self):
        hdrs = getattr(self, "headers", None)
        proto = "http"
        host = "127.0.0.1:%d" % PORT
        if hdrs:
            xfp = (hdrs.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower()
            if xfp in ("http", "https"):
                proto = xfp
            h = (hdrs.get("Host") or "").strip()
            if h:
                host = h
        return "%s://%s" % (proto, host)

    def _is_https_request(self):
        hdrs = getattr(self, "headers", None)
        if not hdrs:
            return False
        xfp = (hdrs.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower()
        return xfp == "https"

    def _rewrite_sdk_urls(self, text):
        origin = self._request_origin().rstrip("/")
        for src in (
            "https://apishj.shxyou.com/",
            "https://apishjhd.shxyou.com/",
            "https://apishj-minor.shxyou.com/",
            "https://apishj-minor.shxyou.com:4433/",
            "http://apishj-minor.shxyou.com:9666/",
            "https://apishj-minor.xingyuyouxi.com:4433/",
            "https://apits.shxyou.com/",
            "https://apitest.shxyou.com/",
            "https://gqapi1.shxyou.com/",
            "https://shj-hj-api.shxyou.com/",
            "http://192.168.0.120:9020/",
        ):
            text = text.replace(src, origin + "/")
        for src in (
            "https://dot.shxyou.com/",
            "https://dotts.shxyou.com/",
            "https://shj-hj-dot.shxyou.com/",
            "http://ta-colony.shxyou.com/",
            "https://battle-shj.shxyou.com/",
        ):
            text = text.replace(src, origin + "/dot/")
        text = text.replace("https://shjht01.shxyou.com/h5/httpres_shj_hj/", origin + "/h5/httpres_shj/")
        text = text.replace("https://shjht01.shxyou.com/h5/httpres_shj/", origin + "/h5/httpres_shj/")
        text = text.replace("http://192.168.0.119/httpres/shj/", origin + "/h5/httpres_shj/")
        text = text.replace("https://shjht01.shxyou.com/", origin + "/")
        return text

    def _send(
        self,
        code,
        body,
        ctype="application/json; charset=utf-8",
        cache_control="no-store",
        etag=None,
        allow_gzip=True,
        force_gzip=False,
        precompressed_gz=None,
        extra_headers=None,
        content_length_override=None,
    ):
        hdrs = getattr(self, "headers", None)
        if etag and hdrs:
            inm = (hdrs.get("If-None-Match") or "").strip()
            if inm == etag:
                self.send_response(304)
                self.send_header("ETag", etag)
                self.send_header("Cache-Control", cache_control)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                return

        accept_enc = (hdrs.get("Accept-Encoding") or "") if hdrs else ""
        use_gzip = (
            allow_gzip
            and code == 200
            and bool(body)
            and "gzip" in accept_enc.lower()
            and (
                precompressed_gz is not None
                or force_gzip
                or (len(body) >= 1024 and _is_compressible_ctype(ctype))
            )
        )
        out_body = body
        if use_gzip:
            out_body = precompressed_gz if precompressed_gz is not None else gzip.compress(body, compresslevel=6)

        self.send_response(code)
        self.send_header("Content-Type", ctype)
        if code != 204:
            clen = content_length_override if content_length_override is not None else len(out_body)
            self.send_header("Content-Length", str(clen))
        self.send_header("Access-Control-Allow-Origin", "*")
        if "text/html" in (ctype or ""):
            self.send_header("Permissions-Policy", "unload=(self)")
        self.send_header("Cache-Control", cache_control)
        if etag:
            self.send_header("ETag", etag)
        if use_gzip:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        if extra_headers:
            for hk, hv in extra_headers.items():
                self.send_header(hk, hv)
        self.end_headers()
        if getattr(self, "command", "GET") == "HEAD":
            return
        if out_body and code != 204:
            self.wfile.write(out_body)

    def _serve_static_file(self, fp, cache_control="public, max-age=31536000, immutable"):
        st = os.stat(fp)
        etag = 'W/"%d-%d"' % (st.st_size, st.st_mtime_ns)
        hdrs = getattr(self, "headers", None)
        if hdrs:
            inm = (hdrs.get("If-None-Match") or "").strip()
            if inm == etag:
                self.send_response(304)
                self.send_header("ETag", etag)
                self.send_header("Cache-Control", cache_control)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                return
        ctype = guess_ctype(fp)
        if getattr(self, "command", "GET") == "HEAD":
            return self._send(
                200,
                b"",
                ctype,
                cache_control=cache_control,
                etag=etag,
                allow_gzip=False,
                content_length_override=st.st_size,
            )
        with open(fp, "rb") as f:
            raw = f.read()
        pre_gz = None
        accept_enc = (hdrs.get("Accept-Encoding") or "") if hdrs else ""
        if "gzip" in accept_enc.lower() and len(raw) >= 1024 and _is_compressible_ctype(ctype):
            ckey = (fp, int(st.st_mtime_ns), int(st.st_size))
            with _GZ_CACHE_LOCK:
                pre_gz = _GZ_CACHE.get(ckey)
            if pre_gz is None:
                pre_gz = gzip.compress(raw, compresslevel=6)
                with _GZ_CACHE_LOCK:
                    if len(_GZ_CACHE) >= _GZ_CACHE_MAX:
                        _GZ_CACHE.pop(next(iter(_GZ_CACHE)))
                    _GZ_CACHE[ckey] = pre_gz
        return self._send(
            200,
            raw,
            ctype,
            cache_control=cache_control,
            etag=etag,
            allow_gzip=True,
            precompressed_gz=pre_gz,
        )

    def _proxy_websocket(self):
        hdrs = getattr(self, "headers", None)
        upstream = None
        try:
            upstream = socket.create_connection((WS_HOST, WS_PORT), timeout=10)
            upstream.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            upstream.settimeout(None)
        except OSError as exc:
            sys.stderr.write("WS PROXY CONNECT ERR %s:%s %s\n" % (WS_HOST, WS_PORT, exc))
            if upstream is not None:
                upstream.close()
            return self._send(502, b"WebSocket upstream unavailable", "text/plain; charset=utf-8")

        try:
            try:
                self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                self.connection.settimeout(None)
            except OSError as exc:
                sys.stderr.write("WS PROXY CLIENT SOCKOPT WARN %s\n" % exc)

            req_lines = ["%s %s %s" % (self.command, self.path, self.request_version)]
            if hdrs:
                for k, v in hdrs.items():
                    req_lines.append("%s: %s" % (k, v))
            raw_req = ("\r\n".join(req_lines) + "\r\n\r\n").encode("latin-1")
            upstream.sendall(raw_req)
            self.close_connection = True

            client_sock = self.connection
            while True:
                readable, _, exceptional = select.select([client_sock, upstream], [], [client_sock, upstream], 300.0)
                if exceptional or not readable:
                    break
                if client_sock in readable:
                    data = client_sock.recv(65536)
                    if not data:
                        break
                    upstream.sendall(data)
                if upstream in readable:
                    data = upstream.recv(65536)
                    if not data:
                        break
                    client_sock.sendall(data)
        except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, OSError) as exc:
            sys.stderr.write("WS PROXY RELAY END %s\n" % exc)
        finally:
            try:
                upstream.close()
            except OSError as exc:
                sys.stderr.write("WS PROXY CLOSE ERR %s\n" % exc)

    def _resolve_httpres_404_fallback(self, sub, fname):
        return resolve_httpres_fallback(sub, fname)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, HEAD, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_HEAD(self):
        return self.do_GET()

    def _handle_local_bind_qq(self):
        try:
            import player_state
            qs = parse_qs(urlparse(self.path).query)
            req_uid = (qs.get("uid") or ["shjtest"])[0].strip()
            qq_val = (qs.get("qq") or [""])[0].strip()
            if not req_uid or not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", req_uid):
                return self._send(*j({"status": 0, "errorCode": 400, "msg": "invalid uid"}, code=400))
            if not qq_val or not re.fullmatch(r"[0-9]{5,20}", qq_val):
                return self._send(*j({"status": 0, "errorCode": 400, "msg": "invalid qq (must be 5-20 digits)"}, code=400))
            player_state.mutate_player(
                req_uid,
                lambda st: st.setdefault("settings", {}).__setitem__("yqs_qq", qq_val),
            )
            return self._send(*j({"status": 1, "errorCode": 0, "msg": "ok", "data": {"uid": req_uid, "yqs_qq": qq_val}}))
        except Exception as exc:
            sys.stderr.write("LOCAL BIND QQ ERR %s\n" % exc)
            return self._send(*j({"status": 0, "errorCode": 500, "msg": str(exc)}, code=500))

    def do_POST(self):
        try:
            clen = int((self.headers.get("Content-Length") or "0").strip() or "0")
            if clen > 0:
                self.rfile.read(min(clen, 4 * 1024 * 1024))
        except Exception as exc:
            sys.stderr.write("POST BODY READ WARN %s\n" % exc)
        p = urlparse(self.path).path
        if p.startswith("/dot/"):
            return self._send(*j({"code": 0, "msg": "ok", "data": []}))
        if "/api/" in p or p.startswith("/fcm/"):
            if "/fcm/" in p:
                return self._send(*j({"code": 0, "msg": "ok", "data": {"auth": 1, "age": 28, "time": 0, "server_time": int(time.time())}}))
            if p == "/api/local/bind_qq":
                return self._handle_local_bind_qq()
            return self.do_GET()
        return self._send(*j({"status": 1, "errorCode": 0, "code": 0, "msg": "mock-post-ok", "data": []}))

    def do_GET(self):
        p = urlparse(self.path).path
        hdrs = getattr(self, "headers", None)

        if p == "/ws" and hdrs and "websocket" in (hdrs.get("Upgrade") or "").lower():
            return self._proxy_websocket()

        if p == "/":
            qs = parse_qs(urlparse(self.path).query)
            uid = (qs.get("uid") or ["shjtest"])[0] or "shjtest"
            loc = "/index_nav.html?yyplat=junhai&appFlag=1&uid=%s&autofight=0" % quote(uid, safe="")
            self.send_response(302)
            self.send_header("Location", loc)
            self.send_header("Content-Length", "0")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            return

        if p == "/favicon.ico":
            return self._send(204, b"", "image/x-icon")

        if p == "/sw.js":
            return self._send(
                200,
                resource_cache.SW_JS.encode("utf-8"),
                "application/javascript; charset=utf-8",
                cache_control="no-cache",
                extra_headers={"Service-Worker-Allowed": "/"},
            )

        if p == "/pwa.webmanifest":
            return self._send(
                200,
                resource_cache.PWA_MANIFEST_JSON.encode("utf-8"),
                "application/manifest+json; charset=utf-8",
                cache_control="no-cache",
            )

        if p == "/shj-cache-ui.js":
            return self._send(
                200,
                resource_cache.CACHE_UI_JS.encode("utf-8"),
                "application/javascript; charset=utf-8",
                cache_control="no-cache",
            )

        if p == "/api/cache/manifest.json":
            return self._send(*j(resource_cache.get_manifest(ROOT, CACHE_DIR)), cache_control="no-store")

        if p.startswith("/api/cache/pack/") and p.endswith(".shjpak"):
            rest = p[len("/api/cache/pack/"):-len(".shjpak")]
            parts = rest.split("/", 1)
            if len(parts) == 2 and parts[1].isdigit():
                tier, cidx = parts[0], int(parts[1])
                res = resource_cache.build_chunk_bytes(tier, cidx, ROOT, CACHE_DIR)
                if res is not None:
                    chunk_bytes, compressible = res
                    return self._send(
                        200,
                        chunk_bytes,
                        "application/octet-stream",
                        cache_control="public, max-age=3600",
                        allow_gzip=compressible,
                        force_gzip=compressible,
                    )
            return self._send(404, b"Not Found", "text/plain; charset=utf-8")

        if p.startswith("/api/cache/download/") and p.endswith(".shjpak"):
            tier = p[len("/api/cache/download/"):-len(".shjpak")]
            prep = resource_cache.prepare_download_stream(tier, ROOT, CACHE_DIR)
            if prep is None:
                return self._send(404, b"Not Found", "text/plain; charset=utf-8")
            total_len, header_bytes, items = prep
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(total_len))
            self.send_header("Content-Disposition", 'attachment; filename="shj-%s.shjpak"' % tier)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            if getattr(self, "command", "GET") == "HEAD":
                return
            self.wfile.write(header_bytes)
            for it in items:
                with open(it["fp"], "rb") as f:
                    shutil.copyfileobj(f, self.wfile, 65536)
            return

        # ---- index_nav.html 注入运行时补丁脚本与 PWA/缓存 UI ----
        if p.endswith("/index_nav.html") or p.endswith("/index.html"):
            fp = os.path.join(ROOT, os.path.basename(p))
            with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                t = f.read()
            if "/pwa.webmanifest" not in t:
                t = t.replace(
                    "</head>",
                    '    <meta name="theme-color" content="#14141c">\n    <link rel="manifest" href="/pwa.webmanifest">\n</head>',
                )
            inject_html = get_inject_html()
            if "window.__MOCKLOG" not in t:
                t = t.replace("</body>", inject_html + _get_2026_compat_js() + '<script src="/shj-cache-ui.js"></script></body>')
            return self._send(200, t.encode("utf-8"), "text/html; charset=utf-8", cache_control="no-cache")

        # ---- 运行时为 xylogins.min 追加 LoginSound 空指针/无参调用防护（避免 setting 'type' 报错）----
        if p.startswith("/js/xylogins.min") and p.endswith(".js"):
            fp_xy = _safe_join(ROOT, p.lstrip("/"))
            if fp_xy and os.path.isfile(fp_xy):
                with open(fp_xy, "r", encoding="utf-8", errors="ignore") as f:
                    t = f.read()
                t += (
                    "\n;(function(){try{if(window.XYLogin&&XYLogin.LoginSound&&XYLogin.LoginSound.prototype&&!XYLogin.LoginSound.prototype.__startPlayGuarded){"
                    "var p=XYLogin.LoginSound.prototype;p.__startPlayGuarded=true;"
                    "p.init=function(n){try{var e=this;e.rootNode=n;e.soundData=e.getSaveData?e.getSaveData():{musicOn:1,musicVol:0.5};"
                    "if(1==e.soundData.musicOn&&e.soundData.musicVol>0&&window.RES){var s=RES.getRes('login_mp3');e.sound=s||null;if(s){e.startPlay(s);}else if(RES.getResAsync){RES.getResAsync('login_mp3',e.startPlay,e);}}"
                    "if(window.egret&&egret.Capabilities&&'iOS'==egret.Capabilities.os&&window.RES){var is=RES.getRes('test_ios_mp3');e.iosSound=is||null;if(is&&e.startPlayTest){e.startPlayTest(is);}else if(RES.getResAsync&&e.startPlayTest){RES.getResAsync('test_ios_mp3',e.startPlayTest,e);}}"
                    "}catch(_){}};"
                    "p.startPlay=function(n){try{var s=n||this.sound;if(!s||!this.rootNode)return;this.sound=s;if(window.egret&&egret.Sound)s.type=egret.Sound.MUSIC;"
                    "if(typeof s.play==='function'){var ch=s.play();this.soundChannel=ch||null;if(ch&&this.soundData&&typeof this.soundData.musicVol==='number')ch.volume=this.soundData.musicVol;this.isPlaying=!!ch;}"
                    "}catch(_){}};"
                    "p.startPlayTest=function(n){try{var e=this,s=n||e.iosSound;if(!e||!s||!e.rootNode)return;e.iosSound=s;e.rootNode.once(egret.TouchEvent.TOUCH_BEGIN,function(){try{if(e&&e.iosSound&&typeof e.iosSound.play==='function'){e.iosSoundChannel=e.iosSound.play(0,1);if(e.iosSoundChannel)e.iosSoundChannel.volume=0;}}catch(_){}},e);}catch(_){}};"
                    "}}catch(_){}})();\n"
                )
                return self._send(200, t.encode("utf-8"), "application/javascript; charset=utf-8", cache_control="no-cache")

        # ---- 运行时改写登录 SDK ----
        if p.endswith("/sdk/yueyuSDK_nav.js"):
            fp = os.path.join(ROOT, "sdk", "yueyuSDK_nav.js")
            with open(fp, "r", encoding="utf-8", errors="ignore") as f:
                t = f.read()
            t = self._rewrite_sdk_urls(t)
            t += (
                "\nyueyuSdk.serviceURL = yueyuSdk.serviceUrl;\n"
                "yueyuSdk.certificationState = 1;\n"
                "yueyuSdk.useFcm = false;\n"
                "yueyuSdk.fcmTips = false;\n"
                "yueyuSdk.fcmCharge = false;\n"
                "yueyuSdk.fcmGameTime = false;\n"
                "yueyuSdk.fcmEnterPop = false;\n"
                "yueyuSdk.isClosePay = false;\n"
            )
            return self._send(200, t.encode("utf-8"), "application/javascript; charset=utf-8", cache_control="no-cache")

        # ---- 代理 /h5/sdk/ 避免远端 SDK 脚本覆写 dotServiceUrl / serviceUrl（只写 mockserver/httpres_cache）----
        if p.startswith("/h5/sdk/"):
            rel = p.lstrip("/")
            ro_fp = _safe_join(os.path.join(ROOT, "h5", "sdk"), rel[len("h5/sdk/"):])
            cache_fp = _safe_join(os.path.join(CACHE_DIR, "h5", "sdk"), rel[len("h5/sdk/"):])
            if not ro_fp or not cache_fp:
                return self._send(403, b"Forbidden", "text/plain; charset=utf-8")
            data = None
            for cand in (ro_fp, cache_fp):
                if os.path.isfile(cand) and os.path.getsize(cand) > 0:
                    with open(cand, "rb") as f:
                        data = f.read()
                    break
            if data is None and not OFFLINE_ONLY:
                url = UPSTREAM_CDN + p
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(req, timeout=3) as resp:
                        if getattr(resp, "status", 200) == 200:
                            raw = resp.read()
                            if raw:
                                os.makedirs(os.path.dirname(cache_fp), exist_ok=True)
                                tmp = cache_fp + ".tmp.%d" % threading.get_ident()
                                with open(tmp, "wb") as f:
                                    f.write(raw)
                                os.replace(tmp, cache_fp)
                                data = raw
                except urllib.error.HTTPError as e:
                    return self._send(e.code, b"", "text/plain; charset=utf-8")
                except Exception as e:
                    sys.stderr.write("SDK PROXY ERR %s %s\n" % (p, e))
                    return self._send(502, b"", "text/plain; charset=utf-8")
            if data is None:
                if cache_fp.endswith(".js"):
                    return self._send(200, b"/* offline sdk stub */\n", "application/javascript; charset=utf-8", cache_control="no-cache")
                if cache_fp.endswith(".json"):
                    return self._send(200, b"{}", "application/json; charset=utf-8", cache_control="no-cache")
                return self._send(200, TRANSPARENT_PNG_1X1, "image/png", cache_control="no-cache")
            if cache_fp.endswith(".js"):
                txt = self._rewrite_sdk_urls(data.decode("utf-8", errors="ignore"))
                txt += (
                    "\ntry{ if(window.yueyuSdk){"
                    " yueyuSdk.certificationState=1; yueyuSdk.useFcm=false; yueyuSdk.fcmTips=false;"
                    " yueyuSdk.fcmCharge=false; yueyuSdk.fcmGameTime=false; yueyuSdk.fcmEnterPop=false;"
                    " yueyuSdk.isClosePay=false; }"
                    " }catch(e){}\n"
                )
                data = txt.encode("utf-8")
                return self._send(200, data, guess_ctype(cache_fp), cache_control="no-cache")
            return self._send(200, data, guess_ctype(cache_fp))

        # ---- 2026 客户端主脚本/主题（以官方同名 hash 路径提供；资源 URL 仍由旧外壳唯一识别）----
        if HAS_OFFICIAL_2026_CLIENT and (p == "/js/main.min_35a9ab42.js" or p == "/js_version/" + OFFICIAL_2026_CLIENT_VER + "/main.min.js"):
            return self._serve_static_file(OFFICIAL_2026_MAIN, "public, max-age=31536000, immutable")
        if HAS_OFFICIAL_2026_CLIENT and (p == "/js/default.thm_de410e9a.js" or p == "/js_version/" + OFFICIAL_2026_CLIENT_VER + "/thm.min.js"):
            return self._serve_static_file(OFFICIAL_2026_THM, "public, max-age=31536000, immutable")

        # ---- 2026 配置包（全量 491 表；旧 nameConfig / res 路径兼容）----
        if p == "/h5/client_config/0/config.data" or (p.startswith("/h5/client_config/") and p.endswith("/config.data")):
            rel = p.lstrip("/")
            fp = os.path.abspath(os.path.join(ROOT, rel))
            cfg_root = os.path.abspath(os.path.join(ROOT, "h5", "client_config"))
            if HAS_OFFICIAL_2026 and os.path.getsize(OFFICIAL_2026_CONFIG) > 0:
                fp = OFFICIAL_2026_CONFIG
                return self._serve_static_file(fp, "public, max-age=3600")
            if not (fp.startswith(cfg_root + os.sep) and os.path.isfile(fp) and os.path.getsize(fp) > 0):
                fp = os.path.join(ROOT, "h5", "client_config", "config", "config.data")
            if os.path.isfile(fp) and os.path.getsize(fp) > 0:
                return self._serve_static_file(fp, "public, max-age=31536000, immutable")
            return self._send(404, b"Not Found", "text/plain; charset=utf-8")

        if p.startswith("/h5/client_config/") and p.endswith("/nameConfig.json"):
            if os.path.isfile(OFFICIAL_2026_NAMECONFIG) and os.path.getsize(OFFICIAL_2026_NAMECONFIG) > 0:
                return self._serve_static_file(OFFICIAL_2026_NAMECONFIG, "public, max-age=3600")
            fb_nc = os.path.join(ROOT, "h5", "client_config", "config", "nameConfig.json")
            if os.path.isfile(fb_nc) and os.path.getsize(fb_nc) > 0:
                return self._serve_static_file(fb_nc, "public, max-age=3600")
            return self._send(200, b"{}", "application/json; charset=utf-8")

        # ---- 离线小游戏模块兜底 /minigame/*.min.js（无本地包时提供 Egret 占位类，0 404 / 0 报错）----
        if p.startswith("/minigame/"):
            rel_mg = p[len("/minigame/"):]
            mg_fp = _safe_join(os.path.join(ROOT, "minigame"), rel_mg)
            if not mg_fp:
                return self._send(403, b"Forbidden", "text/plain; charset=utf-8")
            if os.path.isfile(mg_fp) and os.path.getsize(mg_fp) > 0:
                return self._serve_static_file(mg_fp, "public, max-age=3600")
            low_mg = p.lower()
            if low_mg.endswith(".js"):
                fname_mg = os.path.basename(rel_mg)
                mod_name = re.sub(r"[^A-Za-z0-9_]", "", fname_mg.split("_")[0] if "_" in fname_mg else fname_mg.split(".")[0]) or "xiaoxiaole"
                stub_js = (
                    f"(function(w){{var raw=(w[{json.dumps(mod_name)}]&&typeof w[{json.dumps(mod_name)}]==='object')?w[{json.dumps(mod_name)}]:{{}};"
                    "function MiniGameStub(){if(w.egret&&egret.DisplayObjectContainer){egret.DisplayObjectContainer.call(this);}}"
                    "if(w.egret&&egret.DisplayObjectContainer){MiniGameStub.prototype=Object.create(egret.DisplayObjectContainer.prototype);MiniGameStub.prototype.constructor=MiniGameStub;}"
                    "MiniGameStub.prototype.initGameInfo=function(cfg){this._cfg=cfg||{};try{if(cfg&&cfg.eventDispatcher&&typeof w.fromMini==='function'){cfg.eventDispatcher.dispatchEvent(w.fromMini('RES_LOAD_SUCCESS'));}}catch(e){}};"
                    "MiniGameStub.prototype.startGame=function(){};"
                    "MiniGameStub.prototype.destroy=function(){try{if(this.parent)this.parent.removeChild(this);}catch(e){}};"
                    "['DemoGame','EvlGame','FogGame','CastleClashersMiniGame','RunGame'].forEach(function(k){if(!raw[k])raw[k]=MiniGameStub;});"
                    "w[" + json.dumps(mod_name) + "]=(typeof Proxy==='function')?new Proxy(raw,{get:function(t,p){if(p in t)return t[p];if(typeof p==='string'&&/Game$/.test(p))return MiniGameStub;return t[p];}}):raw;})(window);\n"
                ).encode("utf-8")
                return self._send(200, stub_js, "application/javascript; charset=utf-8", cache_control="no-cache")
            if low_mg.endswith(".json"):
                return self._send(200, b"{}", "application/json; charset=utf-8", cache_control="no-cache")
            return self._send(200, TRANSPARENT_PNG_1X1, "image/png", cache_control="no-cache")

        # ---- 资源映射表 /h5/res_map/*.json（优先提供 official_2026 全量 resmap.json）----
        if p.startswith("/h5/res_map/") and p.endswith(".json"):
            if HAS_OFFICIAL_2026 and os.path.getsize(OFFICIAL_2026_RESMAP) > 0:
                return self._serve_static_file(OFFICIAL_2026_RESMAP, "public, max-age=3600")
            rel = p.lstrip("/")
            base_dir = os.path.abspath(os.path.join(ROOT, "h5", "res_map"))
            dest = os.path.abspath(os.path.join(ROOT, rel))
            if not (dest == base_dir or dest.startswith(base_dir + os.sep)):
                return self._send(403, b"Forbidden", "text/plain; charset=utf-8")
            if os.path.isfile(dest) and os.path.getsize(dest) > 0:
                return self._serve_static_file(dest, "public, max-age=31536000, immutable")
            return self._send(200, b"{}", "application/json; charset=utf-8")

        # ---- 2026 MD5 哈希资源代理与本地缓存 /h5/res/<md5> ----
        if p.startswith("/h5/res/"):
            sub = p[len("/h5/res/"):]
            official_res_fp = _safe_join(OFFICIAL_2026_H5RES, sub)
            if official_res_fp and os.path.isfile(official_res_fp) and os.path.getsize(official_res_fp) > 0:
                return self._serve_static_file(official_res_fp, "public, max-age=31536000, immutable")
            cache_fp = _safe_join(os.path.join(CACHE_DIR, "h5", "res"), sub)
            if not cache_fp:
                return self._send(403, b"Forbidden", "text/plain; charset=utf-8")
            if os.path.isfile(cache_fp) and os.path.getsize(cache_fp) > 0:
                return self._serve_static_file(cache_fp, "public, max-age=31536000, immutable")
            low_res = p.lower()
            if (not OFFLINE_ONLY) and (not _is_cdn_miss(p)):
                with _get_cdn_path_lock(p):
                    if os.path.isfile(cache_fp) and os.path.getsize(cache_fp) > 0:
                        return self._serve_static_file(cache_fp, "public, max-age=31536000, immutable")
                    if not _is_cdn_miss(p):
                        url = UPSTREAM_CDN + p
                        try:
                            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                            with urllib.request.urlopen(req, timeout=6) as resp:
                                status = getattr(resp, "status", 200)
                                data = resp.read()
                            if status == 200 and data:
                                os.makedirs(os.path.dirname(cache_fp), exist_ok=True)
                                tmp = cache_fp + ".tmp.%d" % threading.get_ident()
                                with open(tmp, "wb") as f:
                                    f.write(data)
                                os.replace(tmp, cache_fp)
                                return self._send(200, data, guess_ctype(cache_fp), "public, max-age=31536000, immutable")
                        except urllib.error.HTTPError as e:
                            if e.code in (403, 404, 410):
                                _record_cdn_miss(p)
                            sys.stderr.write("H5RES MISS %s HTTP %s\n" % (p, e.code))
                        except Exception as e:
                            sys.stderr.write("H5RES ERR %s %s\n" % (p, e))
            if low_res.endswith((".png", ".jpg", ".jpeg", ".webp", ".gif")):
                return self._send(200, TRANSPARENT_PNG_1X1, "image/png", "no-cache")
            if low_res.endswith(".json"):
                return self._send(200, b"{}", "application/json; charset=utf-8", "no-cache")
            return self._send(204 if OFFLINE_ONLY else 404, b"", "text/plain; charset=utf-8")

        # ---- 同源代理 + 隔离缓存 /h5/httpres_shj/（只读 client/，回源写入 mockserver/httpres_cache/）----
        if p.startswith("/h5/httpres_shj/"):
            sub = p[len("/h5/httpres_shj/"):]
            base_dir = os.path.abspath(os.path.join(ROOT, "h5", "httpres_shj"))
            ro_fp = _safe_join(base_dir, sub)
            cache_fp = _safe_join(os.path.join(CACHE_DIR, "h5", "httpres_shj"), sub)
            if not ro_fp or not cache_fp:
                return self._send(403, b"Forbidden", "text/plain; charset=utf-8")
            for cand in (ro_fp, cache_fp):
                if os.path.isfile(cand) and os.path.getsize(cand) > 0:
                    return self._serve_static_file(cand, "public, max-age=31536000, immutable")
            sub_unver = re.sub(r"^([^/]+?)_v\d+(/.*)$", r"\1\2", sub.replace("\\", "/"))
            if sub_unver != sub.replace("\\", "/"):
                ro_unver = _safe_join(base_dir, sub_unver)
                cache_unver = _safe_join(os.path.join(CACHE_DIR, "h5", "httpres_shj"), sub_unver)
                for cand in (ro_unver, cache_unver):
                    if cand and os.path.isfile(cand) and os.path.getsize(cand) > 0:
                        return self._serve_static_file(cand, "public, max-age=31536000, immutable")
            low = p.lower()
            def _send_local_httpres_fallback() -> bool:
                if p.startswith("/h5/httpres_shj/action2/"):
                    parts = p[len("/h5/httpres_shj/action2/"):].split("/", 1)
                    if len(parts) == 2 and parts[0]:
                        model_id, fname = parts[0], parts[1]
                        prefix = model_id + "_"
                        suffix = fname[len(prefix):] if fname.startswith(prefix) else fname
                        tpl_dir = os.path.join(base_dir, "action2", "12010205")
                        cand_tpl = os.path.join(tpl_dir, "12010205_" + suffix)
                        if not (os.path.isfile(cand_tpl) and os.path.getsize(cand_tpl) > 0):
                            fallback_name = "12010205_full_stand_mc.json" if low.endswith(".json") else "12010205_full_stand_tex.png"
                            cand_tpl = os.path.join(tpl_dir, fallback_name)
                        if os.path.isfile(cand_tpl) and os.path.getsize(cand_tpl) > 0:
                            with open(cand_tpl, "rb") as tf:
                                raw_tpl = tf.read()
                            if low.endswith(".json"):
                                patched = raw_tpl.decode("utf-8", errors="ignore").replace("12010205", model_id).encode("utf-8")
                                self._send(200, patched, "application/json; charset=utf-8", "no-cache")
                                return True
                            self._send(200, raw_tpl, guess_ctype(cand_tpl), "no-cache")
                            return True
                if low.endswith(".mp3"):
                    fb_audio = _resolve_audio_fallback(os.path.basename(low))
                    cand_audio = os.path.join(base_dir, "audio", fb_audio)
                    if not (os.path.isfile(cand_audio) and os.path.getsize(cand_audio) > 0):
                        cand_audio = os.path.join(base_dir, "audio", "bg_main.mp3")
                    if os.path.isfile(cand_audio) and os.path.getsize(cand_audio) > 0:
                        self._serve_static_file(cand_audio, "no-cache")
                        return True
                if low.endswith(".json") and ("/mist/" in p or "/kings/" in p):
                    map_stub = json.dumps({
                        "mapWidth": 1000, "mapHeight": 1000,
                        "nodeWidth": 100, "nodeHeight": 100,
                        "roadDataArr": [[1] * 10 for _ in range(10)],
                        "mapItems": [], "type": 1,
                    }).encode("utf-8")
                    self._send(200, map_stub, "application/json; charset=utf-8", "no-cache")
                    return True
                if p.startswith("/h5/httpres_shj/effect/") or p.startswith("/h5/httpres_shj/action/"):
                    db_patched = _build_patched_dragonbones_asset(sub.replace("\\", "/").lstrip("/"))
                    if db_patched is not None:
                        db_bytes, db_ctype = db_patched
                        self._send(200, db_bytes, db_ctype, "no-cache")
                        return True
                sub_norm = sub.replace("\\", "/").lstrip("/")
                if re.match(r"roleicon[^/]*/[^/]+_(?:talk|dhk)\.png$", sub_norm):
                    self._send(200, _get_chat_bubble_png(), "image/png", "no-cache")
                    return True
                if re.match(r"roleicon[^/]*/hf_[^/]+\.png$", sub_norm):
                    hf_official = _pick_httpres_rel(["roleicon/hf_60100001.png"])
                    if hf_official:
                        self._serve_static_file(hf_official, "no-cache")
                        return True
                    self._send(200, _get_head_frame_png(), "image/png", "no-cache")
                    return True
                if p.startswith("/h5/httpres_shj/effect2/") and low.endswith("_mc.json"):
                    eff2_fname = p[len("/h5/httpres_shj/effect2/"):]
                    eff2_id = eff2_fname[:-len("_mc.json")]
                    tpl_mc = os.path.join(base_dir, "effect2", "500000003_mc.json")
                    if os.path.isfile(tpl_mc) and os.path.getsize(tpl_mc) > 0:
                        with open(tpl_mc, "rb") as tf:
                            raw_mc = tf.read().decode("utf-8", errors="ignore")
                        patched_mc = raw_mc.replace("500000003", eff2_id).encode("utf-8")
                        self._send(200, patched_mc, "application/json; charset=utf-8", "no-cache")
                        return True
                fb = self._resolve_httpres_404_fallback(sub, os.path.basename(sub))
                if fb and os.path.isfile(fb) and os.path.getsize(fb) > 0:
                    self._serve_static_file(fb, "no-cache")
                    return True
                return False

            def _httpres_fallback(err_code: int):
                if low.endswith(".png") or low.endswith(".jpg") or low.endswith("_jpg") or low.endswith(".webp") or low.endswith(".gif"):
                    return self._send(200, TRANSPARENT_PNG_1X1, "image/png", "no-cache")
                if low.endswith(".json"):
                    return self._send(200, b"{}", "application/json; charset=utf-8", "no-cache")
                if low.endswith(".js"):
                    return self._send(200, b"", "application/javascript; charset=utf-8", "no-cache")
                return self._send(err_code, b"Empty upstream response" if err_code == 502 else b"", "text/plain; charset=utf-8")

            if (not OFFLINE_ONLY) and (not _is_cdn_miss(p)):
                with _get_cdn_path_lock(p):
                    if os.path.isfile(cache_fp) and os.path.getsize(cache_fp) > 0:
                        return self._serve_static_file(cache_fp, "public, max-age=31536000, immutable")
                    if not _is_cdn_miss(p):
                        url = UPSTREAM_CDN + p
                        try:
                            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                            with urllib.request.urlopen(req, timeout=4) as resp:
                                status = getattr(resp, "status", 200)
                                data = resp.read()
                            if status == 200 and data:
                                os.makedirs(os.path.dirname(cache_fp), exist_ok=True)
                                tmp = cache_fp + ".tmp.%d" % threading.get_ident()
                                with open(tmp, "wb") as f:
                                    f.write(data)
                                os.replace(tmp, cache_fp)
                                return self._send(200, data, guess_ctype(cache_fp), "public, max-age=31536000, immutable")
                        except urllib.error.HTTPError as e:
                            if e.code in (403, 404, 410):
                                _record_cdn_miss(p)
                            sys.stderr.write("HTTPRES MISS %s HTTP %s\n" % (p, e.code))
                        except Exception as e:
                            sys.stderr.write("HTTPRES ERR %s %s\n" % (p, e))

            if _send_local_httpres_fallback():
                return
            return _httpres_fallback(204 if OFFLINE_ONLY else 404)

        # ---- 动态战斗计算路由 /battle/fight.json ----
        if p == "/battle/fight.json":
            try:
                import player_state
                import battle_engine
                qs = parse_qs(urlparse(self.path).query)
                req_uid = (qs.get("uid") or ["shjtest"])[0] or "shjtest"
                state = player_state.load_player(req_uid)
                fight_obj = battle_engine.solve_campaign_battle(state, write_json=False)
                if isinstance(fight_obj, (bytes, bytearray)):
                    return self._send(200, bytes(fight_obj), "application/json; charset=utf-8")
                if isinstance(fight_obj, str):
                    return self._send(200, fight_obj.encode("utf-8"), "application/json; charset=utf-8")
                return self._send(*j(fight_obj))
            except Exception as e:
                sys.stderr.write("battle/fight.json dynamic fallback: %s\n" % e)
                fp = os.path.join(ROOT, "battle", "fight.json")
                if os.path.isfile(fp) and os.path.getsize(fp) > 0:
                    with open(fp, "rb") as f:
                        return self._send(200, f.read(), "application/json; charset=utf-8")
                return self._send(*j({"error": str(e)}, code=500))

        # ---- 2026 新版 Egret 资源索引名兼容旧 UI 外壳（新 GlobalVar.version => res_<new>.json）----
        if HAS_OFFICIAL_2026_CLIENT and p == "/resource/res_" + OFFICIAL_2026_CLIENT_VER + ".json":
            legacy_res = os.path.join(ROOT, "resource", "res_27.0.0.265037_11161030.json")
            if os.path.isfile(legacy_res) and os.path.getsize(legacy_res) > 0:
                return self._serve_static_file(legacy_res, "public, max-age=3600")

        # ---- 缺失资源回源 CDN（/shj_assets 与 /resource 通用，只写 mockserver/httpres_cache）----
        if p.startswith("/shj_assets/") or p.startswith("/resource/"):
            rel = p.lstrip("/")
            res_rel = rel if rel.startswith("resource/") else os.path.join("resource", rel)
            cand_ro = [_safe_join(ROOT, rel), _safe_join(ROOT, res_rel)]
            cand_cache = [_safe_join(CACHE_DIR, rel), _safe_join(CACHE_DIR, res_rel)]
            for c in cand_ro + cand_cache:
                if c and os.path.isfile(c) and os.path.getsize(c) > 0:
                    return self._serve_static_file(c, "public, max-age=31536000, immutable")
            dest = _safe_join(CACHE_DIR, res_rel)
            if dest and not OFFLINE_ONLY:
                try:
                    url = UPSTREAM_CDN + "/h5/game_shj/" + res_rel.replace("\\", "/")
                    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(req, timeout=3) as resp:
                        status = getattr(resp, "status", 200)
                        data = resp.read()
                    if status == 200 and data:
                        os.makedirs(os.path.dirname(dest), exist_ok=True)
                        tmp = dest + ".tmp.%d" % threading.get_ident()
                        with open(tmp, "wb") as f:
                            f.write(data)
                        os.replace(tmp, dest)
                        return self._send(200, data, guess_ctype(dest), "public, max-age=31536000, immutable")
                except Exception as e:
                    sys.stderr.write("MISS %s %s\n" % (rel, e))
            low_p = p.lower()
            if low_p.endswith((".png", ".jpg", ".jpeg", ".webp", ".gif")):
                return self._send(200, TRANSPARENT_PNG_1X1, "image/png", "public, max-age=3600")
            if low_p.endswith(".json"):
                return self._send(200, b"{}", "application/json; charset=utf-8", "no-cache")
            if low_p.endswith(".mp3"):
                fb_audio = _resolve_audio_fallback(os.path.basename(low_p))
                cand_audio = os.path.join(ROOT, "h5", "httpres_shj", "audio", fb_audio)
                if os.path.isfile(cand_audio) and os.path.getsize(cand_audio) > 0:
                    return self._serve_static_file(cand_audio, "public, max-age=3600")

        # ---- 埋点与本地防沉迷直通接口 /dot/* /fcm/* ----
        if p.startswith("/dot/"):
            return self._send(*j({"code": 0, "msg": "ok", "data": []}))

        if "/fcm/" in p:
            return self._send(*j({"code": 0, "msg": "ok", "data": {"auth": 1, "age": 28, "time": 0, "server_time": int(time.time())}}))

        if p == "/api/local/bind_qq":
            return self._send(*j({"status": 0, "errorCode": 405, "msg": "Method Not Allowed: use POST"}, code=405))

        if p == "/api/local/ext_pixel.png":
            return self._send(200, TRANSPARENT_PNG_1X1, "image/png", "public, max-age=3600")

        if p == "/api/local/ext_ok":
            return self._send(*j({"status": 1, "errorCode": 0, "code": 0, "msg": "local-offline-ok", "data": {}}))

        if p.startswith("/api/PlayerLoginIp/ip"):
            return self._send(*j({"status": 1, "errorCode": 0, "code": 0, "msg": "ok", "data": {"ip": "127.0.0.1"}}))

        if p.startswith("/api/material/lists"):
            return self._send(*j({"status": 1, "errorCode": 0, "code": 0, "msg": "ok", "data": []}))

        # ---- 露出所有接口，方便看客户端到底要什么 ----
        if "/api/Plat/listPlat" in p or "/api/Plat/listSimplePlat" in p or "/api/Plat/listAllPlatTwo" in p or "/api/Plat/customPlat" in p:
            return self._send(*j({"status": 1, "errorCode": 0, "msg": "获取游戏区列表成功",
                                  "data": {"list": FAKE_SERVERS, "random_list": [], "user": [], "backuser": [], "suituser": []}}))

        if "/api/Plat/getIpPort" in p:
            host_hdr = (hdrs.get("Host") or "") if hdrs else ""
            host_only = host_hdr.split(":")[0] if host_hdr else WS_HOST
            is_https = self._is_https_request()
            is_loopback = host_only in ("127.0.0.1", "localhost", "")
            if is_https:
                ip_val, port_val = host_only, "443/ws"
            elif not is_loopback:
                port_part = host_hdr.split(":", 1)[1] if ":" in host_hdr else str(PORT)
                ip_val, port_val = host_only, "%s/ws" % port_part
            else:
                ip_val, port_val = WS_HOST, WS_PORT
            return self._send(*j({
                "status": 1, "errorCode": 0, "msg": "ok",
                "ip": ip_val, "port": port_val, "game_ip": ip_val,
                "data": {
                    "server_index": 1, "server_name": "本地一区",
                    "game_ip": ip_val, "ip": ip_val, "port": port_val,
                    "open_time": "2026-12-01 10:00:00", "time": "2026-12-14 12:00:00",
                    "config_version_code": OFFICIAL_2026_CONFIG_VER if HAS_OFFICIAL_2026 else "",
                    "client_version_code": OFFICIAL_2026_CLIENT_VER if HAS_OFFICIAL_2026_CLIENT else "",
                    "resource_version_code": OFFICIAL_2026_RES_VER if HAS_OFFICIAL_2026 else "0",
                },
            }))

        if "/api/Plat/getPlatStatus" in p:
            return self._send(*j({"status": 1, "errorCode": 0, "msg": "ok", "data": {"plat_status": "2"}}))

        if "/api/Playerhistory/gatPlayerhistory" in p:
            return self._send(*j({"status": 1, "errorCode": 0, "msg": "ok", "data": {"list": []}}))

        if "/api/Notice/lists" in p:
            return self._send(*j({"status": 1, "errorCode": 0, "msg": "ok", "data": []}))

        if "/api/clientHelp/gameSwitch" in p:
            return self._send(*j({"status": 1, "errorCode": 0, "msg": "ok", "data": []}))

        if "/api/ClientHelp/getMinGameList" in p or "/api/ClientHelp/getIntranetMinGameList" in p:
            return self._send(*j({"status": 1, "errorCode": 0, "msg": "ok", "data": []}))

        if "/api/invite/check" in p:
            return self._send(*j({"status": 0, "errorCode": 0, "msg": "no", "data": []}))

        if p.startswith("/api/"):
            return self._send(*j({"status": 1, "errorCode": 0, "msg": "mock-ok", "data": []}))

        if p == "/hhmw-pub.png":
            fp_pub = os.path.join(ROOT, "h5", "httpres_shj", "picture", "cbx_01.png")
            if os.path.isfile(fp_pub) and os.path.getsize(fp_pub) > 0:
                return self._serve_static_file(fp_pub, "public, max-age=3600")
            return self._send(200, TRANSPARENT_PNG_1X1, "image/png")

        if p.lower().endswith(".png"):
            fp_png = _safe_join(ROOT, p.lstrip("/"))
            if fp_png and os.path.isfile(fp_png) and os.path.getsize(fp_png) > 0:
                return self._serve_static_file(fp_png, "public, max-age=31536000, immutable")
            return self._send(200, TRANSPARENT_PNG_1X1, "image/png")

        if (
            p.startswith("/house_work")
            or p.startswith("/house_up")
            or p.startswith("/house_fame")
            or p.startswith("/camp_story")
            or p.startswith("/sbys_")
            or "_json." in p
            or p.lower().endswith(("_png", "_jpg", ".jpg"))
        ):
            fp_miss = _safe_join(ROOT, p.lstrip("/"))
            if fp_miss and os.path.isfile(fp_miss) and os.path.getsize(fp_miss) > 0:
                return self._serve_static_file(fp_miss, "public, max-age=31536000, immutable")
            if p.lower().endswith(".json"):
                return self._send(200, b"{}", "application/json; charset=utf-8")
            return self._send(200, TRANSPARENT_PNG_1X1, "image/png")

        fp_static = _safe_join(ROOT, p.lstrip("/"))
        if fp_static and os.path.isfile(fp_static):
            is_long = (
                p.startswith("/js/")
                or p.startswith("/css/")
                or p.startswith("/img/")
                or p == "/manifest.json"
            )
            cc = "public, max-age=31536000, immutable" if is_long else "public, max-age=3600"
            return self._serve_static_file(fp_static, cc)
        return self._send(404, b"Not Found", "text/plain; charset=utf-8")

class S(ThreadingHTTPServer):
    request_queue_size = 128
    allow_reuse_address = True

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="山海经 Mock HTTP Center")
    parser.add_argument("--host", default=HOST, help="Bind host (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=PORT, help="HTTP port (default 8810)")
    parser.add_argument("--ws-port", type=int, default=WS_PORT, help="WebSocket port (default 8811)")
    parser.add_argument("--allow-upstream", action="store_true", help="Fetch missing assets from official CDN and cache locally")
    args = parser.parse_args()
    HOST = args.host
    PORT = args.port
    WS_PORT = args.ws_port
    if args.allow_upstream:
        OFFLINE_ONLY = False
    os.makedirs(CACHE_DIR, exist_ok=True)
    INJECT = get_inject_html()
    print("mock center on http://%s:%d (ws=%d)" % (HOST, PORT, WS_PORT), flush=True)
    S((HOST, PORT), H).serve_forever()
