"""1-to-1 voice/video call: WebRTC page plus a tiny signalling server."""
import json
import secrets
import threading
import time
from urllib.parse import parse_qs

from . import appchat as A

ROOMS = {}
LOCK = threading.Lock()


def start(ch, chat, who):
    token = secrets.token_urlsafe(16)
    with LOCK:
        for old in [t for t, r in ROOMS.items() if time.time() - r["at"] > 3600]:
            del ROOMS[old]
        ROOMS[token] = {"at": time.time(), "items": []}
    url = A.public_url()
    note = "" if url else "\n(অন্য ফোনে কল করতে Cloudflare চালু থাকতে হবে)"
    text = "📞 কল: %s/call?t=%s%s" % (url or "http://127.0.0.1:%d" % ch.port, token, note)
    with A.db(save=True) as d:
        A.add_message(d, chat, who, text)


def http(h, url, post):
    """Serve /call and /signal. Returns True if the request was handled."""
    if url.path == "/call" and not post:
        body = PAGE.encode()
        h.send_response(200)
        h.send_header("Content-Type", "text/html; charset=utf-8")
        h.send_header("Referrer-Policy", "no-referrer")
        h.send_header("Content-Length", str(len(body)))
        h.end_headers()
        h.wfile.write(body)
        return True
    if url.path != "/signal":
        return False
    q = {k: v[0] for k, v in parse_qs(url.query).items()}
    data = None
    if post:
        try:
            n = int(h.headers.get("Content-Length", "0"))
            if not 0 < n <= 60000:
                raise ValueError
            data = json.loads(h.rfile.read(n).decode())
        except ValueError:
            h.reply(400, {"error": "Bad request"})
            return True
    with LOCK:
        room = ROOMS.get(q.get("t", ""))
        if not room or time.time() - room["at"] > 3600 or len(room["items"]) > 500:
            out, code = {"error": "Call ended"}, 404
        elif post:
            room["items"].append({"from": q.get("me", ""), "data": data})
            out, code = {"seq": len(room["items"])}, 200
        else:
            after = int(q["after"]) if q.get("after", "").isdigit() else 0
            out, code = {"items": room["items"][after:], "seq": len(room["items"])}, 200
    h.reply(code, out)
    return True


PAGE = """<!doctype html><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>AVA Call</title>
<body style="margin:0;background:#111;color:#fff;font:18px sans-serif;text-align:center">
<p id=s>কল ধরতে নিচের বোতাম চাপুন</p>
<video id=r autoplay playsinline style="width:100%;max-height:60vh"></video>
<video id=l autoplay muted playsinline style="width:30%"></video><br>
<button onclick="go(true)">🎥 ভিডিও</button> <button onclick="go(false)">📞 অডিও</button>
<button onclick="location.reload()">❌ কাটুন</button>
<script>
const t=new URLSearchParams(location.search).get('t'),me=Math.random().toString(36).slice(2);
const api=(x)=>'/signal?t='+encodeURIComponent(t)+'&me='+me+x;
const send=async d=>(await fetch(api(''),{method:'POST',body:JSON.stringify(d)})).json();
let pc,wait=[],started=false;
async function go(video){
 if(started)return; started=true;
 try{
  const media=await navigator.mediaDevices.getUserMedia({audio:true,video:video});
  l.srcObject=media;
  pc=new RTCPeerConnection({iceServers:[{urls:'stun:stun.l.google.com:19302'}]});
  media.getTracks().forEach(x=>pc.addTrack(x,media));
  pc.ontrack=e=>r.srcObject=e.streams[0];
  pc.onicecandidate=e=>{if(e.candidate)send({ice:e.candidate})};
  pc.onconnectionstatechange=()=>s.textContent=pc.connectionState;
  const j=await send({join:1});
  if(!j.seq){s.textContent='কল শেষ';return}
  s.textContent='অন্যজনের অপেক্ষায়…';
  let after=j.seq;
  while(true){
   const res=await (await fetch(api('&after='+after))).json();
   if(res.error){s.textContent='কল শেষ';return}
   after=res.seq;
   for(const m of res.items){
    if(m.from===me)continue;
    const d=m.data;
    if(d.join){await pc.setLocalDescription(await pc.createOffer());await send({sdp:pc.localDescription})}
    if(d.sdp){
     await pc.setRemoteDescription(d.sdp);
     if(d.sdp.type==='offer'){await pc.setLocalDescription(await pc.createAnswer());await send({sdp:pc.localDescription})}
     for(const c of wait)await pc.addIceCandidate(c);
     wait=[];
    }
    if(d.ice){if(pc.remoteDescription)await pc.addIceCandidate(d.ice);else wait.push(d.ice)}
   }
   await new Promise(ok=>setTimeout(ok,1000));
  }
 }catch(e){started=false;s.textContent='সমস্যা: '+e.message}
}
</script>"""
