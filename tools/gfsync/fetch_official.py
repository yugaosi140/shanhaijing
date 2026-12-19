"""Download the official H5 config/map using the published server-selection result, or verify saved copies offline.

Run from anywhere with the project's Python. Paths remain anchored to this file.
The online mode reads public metadata and a few sample assets only; it does not log in.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import time
import urllib.request
import zipfile

WEB = 'https://shjht01.shxyou.com/'
API = 'https://apishj.shxyou.com/'
SERVER = 'api/Plat/getIpPort/platform_identify/junhai/channel_identify/1000/version_code/1.0/server_index/1'
HERE = Path(__file__).resolve().parent
OUT = HERE / 'official_2026'
USER_AGENT = 'Mozilla/5.0'
SAMPLES = {
    '伏羲_12060105_卡面.png': '/card_v37/12060105.png',
    '女娲_12060205_卡面.png': '/card_v37/12060205.png',
    '盘古_12060305_卡面.png': '/card_v37/12060305.png',
    '黄帝_12044605_卡面.png': '/card_v37/12044605.png',
    '伏羲_12060105_立绘.jpg': '/fullbodyicon_v34/12060105_f.jpg',
    '女娲_12060205_立绘.jpg': '/fullbodyicon_v34/12060205_f.jpg',
    '盘古_12060305_立绘.jpg': '/fullbodyicon_v34/12060305_f.jpg',
    '黄帝_12044605_立绘.jpg': '/fullbodyicon_v34/12044605_f.jpg',
}


def fetch_bytes(url: str) -> bytes:
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT, 'Referer': WEB + 'h5/game_shj/'})
    with urllib.request.urlopen(req, timeout=60) as response:
        if response.status != 200:
            raise RuntimeError(f'HTTP {response.status}: {url}')
        return response.read()


def atomic_write(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_bytes(data)
    tmp.replace(path)


def save_json(name: str, data: object) -> None:
    atomic_write(OUT / name, (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))


def record(path: Path) -> dict:
    data = path.read_bytes()
    return {'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-only', action='store_true', help='离线复查已保存的 manifest、ZIP 完整性与样本摘要')
    parser.add_argument('--refresh-metadata', action='store_true', help='重新读取公开区服路由，但不改写已有抓取文件')
    args = parser.parse_args()
    manifest_path = OUT / 'manifest.json'
    if not args.verify_only and not args.refresh_metadata:
        OUT.mkdir(parents=True, exist_ok=True)
        server_url = API + SERVER
        raw = fetch_bytes(server_url)
        info = json.loads(raw)['data']
        cfg, res, client = (info[n] for n in ('config_version_code', 'resource_version_code', 'client_version_code'))
        urls = {
            'config.data': WEB + f'h5/client_config/{cfg}/config.data',
            'nameConfig.json': WEB + f'h5/client_config/{cfg}/nameConfig.json',
            'resmap.json': WEB + f'h5/res_map/map_{res}.json',
            'client_main.min.js': WEB + f'h5/game_shj/js_version/{client}/main.min.js',
            'client_thm.min.js': WEB + f'h5/game_shj/js_version/{client}/thm.min.js',
        }
        for name, url in urls.items():
            print(f'GET {url}', flush=True)
            atomic_write(OUT / name, fetch_bytes(url))
        with zipfile.ZipFile(OUT / 'config.data') as archive:
            if archive.testzip() is not None:
                raise RuntimeError('config.data CRC validation failed')
        resmap = json.loads((OUT / 'resmap.json').read_bytes())
        (OUT / 'verified_samples').mkdir(exist_ok=True)
        sample_links = {}
        for filename, key in SAMPLES.items():
            if key not in resmap:
                raise RuntimeError(f'No official resource mapping: {key}')
            url = WEB + 'h5/res/' + resmap[key]
            print(f'GET {url}', flush=True)
            atomic_write(OUT / 'verified_samples' / filename, fetch_bytes(url))
            sample_links[filename] = {'file': 'verified_samples/' + filename, 'logical_path': key,
                                      'cdn_url': url, 'cdn_file': resmap[key]}
        manifest = {
            'captured_at_local': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
            'server_url': server_url, 'server_response_sha256': hashlib.sha256(raw).hexdigest(),
            'server_data': info, 'files': {k: {'url': v, **record(OUT / k)} for k, v in urls.items()},
            'samples': sample_links,
        }
        save_json('manifest.json', manifest)
        print(f'Saved {len(manifest["files"])} source files and {len(sample_links)} sample resources.')
    elif args.refresh_metadata:
        raw = fetch_bytes(API + SERVER)
        old = json.loads(manifest_path.read_text(encoding='utf-8'))
        save_json('current_server_response.json', {'checked_at_local': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
                    'url': API + SERVER, 'sha256': hashlib.sha256(raw).hexdigest(), 'data': json.loads(raw)['data']})
        print('Recorded current server metadata without changing captured versions.')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    for name, meta in manifest['files'].items():
        if record(OUT / name) != {k: meta[k] for k in ('size', 'sha256')}:
            raise RuntimeError('Digest mismatch: ' + name)
    for filename, sample in manifest['samples'].items():
        data = (OUT / sample['file']).read_bytes()
        resmap = json.loads((OUT / 'resmap.json').read_bytes())
        if resmap[sample['logical_path']] != sample['cdn_file']:
            raise RuntimeError('Resource-map binding mismatch: ' + filename)
        if sample['file'].endswith('.png') and not data.startswith(b'\x89PNG\r\n\x1a\n'):
            raise RuntimeError('Not PNG: ' + sample['file'])
        if sample['file'].endswith('.jpg') and not data.startswith(b'\xff\xd8\xff'):
            raise RuntimeError('Not JPEG: ' + sample['file'])
    with zipfile.ZipFile(OUT / 'config.data') as archive:
        if archive.testzip() is not None:
            raise RuntimeError('Bad ZIP entry')
    print(f'Verified {len(manifest["files"])} source files, ZIP CRC, and {len(manifest["samples"])} samples.')


if __name__ == '__main__':
    main()
