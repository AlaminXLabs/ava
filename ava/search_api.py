"""Loopback-only JSON API for AVA's local search index.

By default binds to 127.0.0.1. Exposing it beyond the device requires an
explicit host override and should be protected by an external authenticated
reverse proxy; this module intentionally refuses non-loopback binds.
"""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
from . import localsearch, knowledge_extractor


PAGE = """<!doctype html><html lang="bn"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>AVA Independent Search</title>
<style>body{font-family:sans-serif;max-width:640px;margin:0 auto;padding:16px;background:#0f1216;color:#e8e8e8}
input{width:100%;box-sizing:border-box;padding:14px;font-size:17px;border-radius:24px;border:1px solid #445;
background:#1a1f26;color:#fff}a{color:#7ab4ff;word-break:break-all}pre{white-space:pre-wrap;font:inherit;
background:#1a1f26;padding:12px;border-radius:10px}small{color:#9aa}</style>
<h2>AVA Independent Search</h2><p><small>Own Web Crawler · Own Index · Smart Ranking · Web Reader</small></p>
<form id="f"><input id="q" placeholder="Search anything... যেকোনো কিছু খুঁজুন"></form><p id="s"></p><div id="r"></div>
<script>
const $=i=>document.getElementById(i);
function add(tag,text){const e=document.createElement(tag);e.textContent=text;$('r').appendChild(e);return e}
$('f').onsubmit=async ev=>{ev.preventDefault();$('r').textContent='';$('s').textContent='খুঁজছি... Searching...';
try{const d=await(await fetch('/ask?q='+encodeURIComponent($('q').value))).json();
$('s').textContent=d.note||'';if(d.answer)add('pre',d.answer);
for(const x of d.results||[]){const h=add('h4','');const a=document.createElement('a');a.textContent=x.title;
if(/^https?:/.test(x.url))a.href=x.url;h.appendChild(a);add('small',x.url);add('p',x.snippet)}
if(!(d.results||[]).length)add('p','কিছু পাওয়া যায়নি / Nothing found')}
catch(e){$('s').textContent='Error: '+e}};
</script></html>"""


class Handler(BaseHTTPRequestHandler):
    server_version = "AVA-LocalSearch/1.0"

    def _send(self, status, data):
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        p = urlparse(self.path)
        q = parse_qs(p.query)
        if p.path == "/":
            raw = PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return None
        if p.path == "/ask":
            query = (q.get("q") or [""])[0][:300]
            if not query.strip(): return self._send(400, {"error": "q is required"})
            from . import engine
            rows, note = engine.search(query, 10)
            return self._send(200, {"note": note, "answer": engine.answer.write(query, [r[0] for r in rows]),
                                    "results": [{"url": u, "title": t, "snippet": s} for u, t, s, _ in rows]})
        if p.path in ("/health", "/stats"):
            return self._send(200, {"ok": True, "stats": localsearch.stats()})
        if p.path == "/duplicates":
            try: limit = max(1, min(int((q.get("limit") or [30])[0]), 100))
            except (TypeError, ValueError): return self._send(400, {"error": "limit must be an integer"})
            rows = localsearch.duplicates(limit)
            return self._send(200, {"groups": [
                {"copies": count, "urls": urls.split("\n")} for _, count, urls in rows]})
        if p.path == "/search":
            query = (q.get("q") or [""])[0]
            if not query.strip(): return self._send(400, {"error": "q is required"})
            try: limit = max(1, min(int((q.get("limit") or [8])[0]), 50))
            except (TypeError, ValueError): return self._send(400, {"error": "limit must be an integer"})
            rows = localsearch.search(query, limit)
            return self._send(200, {"query": query, "results": [
                {"url": u, "title": t, "snippet": s, "fetched": f} for u,t,s,f in rows]})
        if p.path == "/fetch":
            target = (q.get("url") or [""])[0]
            if not target: return self._send(400, {"error": "url is required"})
            from . import smartfetch
            save = (q.get("save") or ["0"])[0].lower() in ("1", "true", "yes")
            try:
                result = smartfetch.fetch(target, save=save)
            except (ValueError, OSError) as exc:
                return self._send(400, {"error": str(exc)})
            return self._send(200, result)
        if p.path == "/knowledge":
            query = (q.get("q") or [""])[0]
            try: limit = max(1, min(int((q.get("limit") or [10])[0]), 50))
            except (TypeError, ValueError): return self._send(400, {"error": "limit must be an integer"})
            rows = knowledge_extractor.search(query, limit)
            return self._send(200, {"query": query, "results": [
                {"sentence": s, "source": u, "extracted_at": d} for s,u,d in rows]})
        return self._send(404, {"error": "not found", "routes": ["/health", "/stats", "/search?q=...", "/fetch?url=...&save=0", "/knowledge?q=...", "/duplicates"]})

    def log_message(self, fmt, *args):
        print("[AVA Search API] " + (fmt % args))


def serve(host="127.0.0.1", port=8765):
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("security: Search API may only bind to loopback (127.0.0.1)")
    server = ThreadingHTTPServer((host, int(port)), Handler)
    print("AVA local Search API: http://%s:%d" % (host, port))
    try: server.serve_forever()
    except KeyboardInterrupt: print("\nAVA Search API stopped")
    finally: server.server_close()


def main(argv=None):
    p = argparse.ArgumentParser(description="AVA loopback-only local Search API")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    a = p.parse_args(argv)
    serve(a.host, a.port)

if __name__ == "__main__": main()
