"""Serve the MkDocs site and route searches to Albert without exposing its key."""
import argparse
import json
import os
import time
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

parser = argparse.ArgumentParser()
parser.add_argument('--site', type=Path, default=Path('site'))
parser.add_argument('--port', type=int, default=8765)
args = parser.parse_args()
site_root = str(args.site.resolve())
cache = {}
lock = Lock()
quota = {'until': 0, 'code': 'quota_minute'}

class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=site_root, **kw)

    def end_headers(self):
        if any(self.path.endswith(ext) for ext in ('.onnx', '.wasm', '.f16', '.webp')):
            self.send_header('Cache-Control', 'public, max-age=86400')
        else:
            self.send_header('Cache-Control', 'no-cache')
        super().end_headers()

    def respond(self, status, payload):
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if self.path != '/api/embed':
            self.respond(404, {'error': 'not_found'})
            return
        origin = self.headers.get('Origin', '')
        if origin and origin not in [f'http://127.0.0.1:{args.port}', f'http://localhost:{args.port}']:
            self.respond(403, {'error': 'origin_denied'})
            return
        try:
            size = int(self.headers.get('Content-Length', 0))
            if not 0 < size <= 8192:
                self.respond(400, {'error': 'invalid_request'})
                return
            query = json.loads(self.rfile.read(size)).get('query', '')
            if not isinstance(query, str) or not 1 <= len(query.strip()) <= 1000:
                self.respond(400, {'error': 'invalid_query'})
                return
            query = query.strip()
            cache_key = query.casefold()
            with lock:
                result = cache.get(cache_key)
                limited = quota['until'] > time.monotonic()
                code = quota['code']
            if result:
                self.respond(200, result)
                return
            if limited:
                self.respond(429, {'error': code})
                return
            req = urllib.request.Request(
                'https://albert.api.etalab.gouv.fr/v1/embeddings',
                data=json.dumps({'model': 'qwen3-vl-embedding-8b', 'input': query}).encode(),
                headers={'Authorization': 'Bearer ' + os.environ['ALBERT_API_KEY'], 'Content-Type': 'application/json'},
            )
            with urllib.request.urlopen(req, timeout=60) as response:
                result = json.load(response)
            payload = {'model': 'qwen3-vl-embedding-8b', 'vector': result['data'][0]['embedding']}
            if len(payload['vector']) != 4096:
                raise ValueError('Invalid embedding dimension')
            with lock:
                if len(cache) >= 256:
                    cache.pop(next(iter(cache)))
                cache[cache_key] = payload
            self.respond(200, payload)
        except urllib.error.HTTPError as error:
            if error.code == 429:
                detail = error.read().decode(errors='replace')
                code = 'quota_daily' if 'per day' in detail.lower() else 'quota_minute'
                with lock:
                    quota.update(until=time.monotonic() + 60, code=code)
                self.respond(429, {'error': code})
            else:
                self.respond(502, {'error': 'albert_unavailable'})
        except (ValueError, json.JSONDecodeError):
            self.respond(400, {'error': 'invalid_request'})
        except Exception:
            self.respond(502, {'error': 'albert_unavailable'})

ThreadingHTTPServer(('127.0.0.1', args.port), Handler).serve_forever()
