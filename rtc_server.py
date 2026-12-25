"""Authenticated, in-memory signaling for same-PC WebRTC. No video is stored here."""
import os
import secrets
import threading
import time

def install(app, hosted, registered):
    from flask import request, abort, g
    lock = threading.RLock()
    sessions, available = {}, {}
    def ice_servers():
        if not hosted:return []
        servers=[dict(urls=os.getenv("STUN_URL", "stun:stun.l.google.com:19302"))]
        if all(os.getenv(k) for k in ("TURN_URL", "TURN_USERNAME", "TURN_PASSWORD")):
            servers.append(dict(urls=os.environ["TURN_URL"],username=os.environ["TURN_USERNAME"],credential=os.environ["TURN_PASSWORD"]))
        return servers
    def clean():
        now = time.monotonic()
        for i, s in list(sessions.items()):
            if s['expires'] < now:
                del sessions[i]
        for i, t in list(available.items()):
            if t < now:
                del available[i]
    def body():
        obj = request.get_json(silent=True)
        if not isinstance(obj, dict):
            abort(400)
        return obj
    def sdp(obj, kind):
        s = obj.get('sdp')
        if not isinstance(s, str) or not 0 < len(s) < 64000 or not s.startswith('v=0'):
            abort(400)
        lines = s.splitlines()
        media = [line for line in lines if line.startswith('m=')]
        if len(media) != 1 or not media[0].startswith('m=video '):
            abort(400)
        if kind == 'offer' and 'a=recvonly' not in lines:
            abort(400)
        return s
    @app.post('/rtc/status')
    def rtc_status():
        body()
        with lock:
            clean()
            return {'available': sorted(i for shop,i in available if shop==g.store_id), 'iceServers': ice_servers()}
    @app.post('/rtc/offer')
    def rtc_offer():
        d = body()
        camera = d.get('camera')
        if not isinstance(camera, str) or camera not in registered():
            abort(404)
        offer = sdp(d, 'offer')
        with lock:
            clean()
            if (g.store_id,camera) not in available:
                abort(409)
            if sum(s['shop']==g.store_id for s in sessions.values()) >= 32:
                abort(429)
            sid = secrets.token_urlsafe(24)
            sessions[sid] = dict(shop=g.store_id,camera=camera, offer=offer, expires=time.monotonic()+60,
                                 status='pending', connector=None)
            return {'id': sid}
    @app.post('/rtc/answer')
    def rtc_answer():
        d = body()
        sid = d.get('id')
        if not isinstance(sid, str):
            abort(400)
        with lock:
            clean()
            s = sessions.get(sid)
            if s is None or s['shop'] != g.store_id:
                return {'status': 'expired'}
            s['expires'] = time.monotonic()+60
            return {'status': s['status'], 'sdp': s.get('answer')}
    @app.post('/rtc/close')
    def rtc_close():
        d = body()
        sid = d.get('id')
        if not isinstance(sid, str):
            abort(400)
        with lock:
            s=sessions.get(sid)
            if s and s['shop']==g.store_id:sessions.pop(sid,None)
        return {'ok': True}
    @app.post('/api/rtc/poll')
    def rtc_poll():
        d = body()
        ids, connector = d.get('cameras'), d.get('connector')
        if (not isinstance(ids, list) or not 1 <= len(ids) <= 16
            or any(not isinstance(i, str) for i in ids)
            or not isinstance(connector, str) or not 16 <= len(connector) <= 64):
            abort(400)
        allowed = set(ids) & registered()
        with lock:
            clean()
            for i in allowed:
                available[g.store_id,i] = time.monotonic()+5
            offers, active = [], []
            for sid, s in sessions.items():
                if s['shop'] != g.store_id or s['camera'] not in allowed:
                    continue
                if s['status'] == 'pending':
                    s['status'], s['connector'] = 'claimed', connector
                    offers.append({'id':sid, 'camera':s['camera'], 'sdp':s['offer']})
                if s['connector'] == connector:
                    active.append(sid)
            return {'offers':offers, 'active':active, 'iceServers':ice_servers()}
    @app.post('/api/rtc/answer')
    def rtc_answer_post():
        d = body()
        sid = d.get('id')
        if not isinstance(sid, str):
            abort(400)
        answer = None if d.get('failed') is True else sdp(d, 'answer')
        with lock:
            clean()
            s = sessions.get(sid)
            if not s or s['shop'] != g.store_id or s['connector'] != d.get('connector'):
                abort(404)
            s['status'] = 'failed' if answer is None else 'answered'
            s['answer'] = answer
        return {'ok':True}
    @app.post('/api/rtc/stop')
    def rtc_stop():
        d = body()
        connector = d.get('connector')
        ids = d.get('cameras')
        if not isinstance(connector,str) or not isinstance(ids,list) or len(ids)>16 or any(not isinstance(i,str) for i in ids):
            abort(400)
        with lock:
            for sid,s in list(sessions.items()):
                if s['shop']==g.store_id and s['connector'] == connector:
                    del sessions[sid]
            for i in ids:
                available.pop((g.store_id,i),None)
        return {'ok':True}
