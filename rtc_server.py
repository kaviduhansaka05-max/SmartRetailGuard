"""Authenticated, in-memory signaling for local and remote WebRTC. No video is stored here."""
import os
import base64
import hashlib
import hmac
import secrets
import threading
import time
from turn_provider import ManagedTurn, connector_ice

def install(app, hosted, registered):
    from flask import request, abort, g
    lock = threading.RLock()
    sessions, available, connected = {}, {}, {}
    HEARTBEAT_TTL=45
    SESSION_TTL=90
    managed_turn=ManagedTurn()
    def ice_servers():
        if not hosted:return [],"local"
        stun = [u.strip() for u in os.getenv("STUN_URL", "stun:stun.cloudflare.com:3478").split(",") if u.strip().startswith("stun:")]
        turn = [u.strip() for u in os.getenv("TURN_URL", "").split(",") if u.strip().startswith(("turn:", "turns:"))]
        servers = [dict(urls=stun)] if stun else []
        shared_secret = os.getenv("TURN_SHARED_SECRET")
        if turn and shared_secret:
            # TURN REST-style credentials; the shared secret never reaches a viewer.
            username = f"{int(time.time())+7200}:srg-{g.store_id}"
            password = base64.b64encode(hmac.new(shared_secret.encode(),username.encode(),hashlib.sha1).digest()).decode()
            servers.append(dict(urls=turn,username=username,credential=password))
        elif turn and all(os.getenv(k) for k in ("TURN_USERNAME", "TURN_PASSWORD")):
            servers.append(dict(urls=turn,username=os.environ["TURN_USERNAME"],credential=os.environ["TURN_PASSWORD"]))
        if turn_configured(servers):return servers,'manual'
        cloud,status=managed_turn.get(g.store_id)
        return servers+cloud,status
    def turn_configured(servers):
        return any("username" in server for server in servers)
    def clean():
        now = time.monotonic()
        for i, s in list(sessions.items()):
            if s['expires'] < now:
                del sessions[i]
        for inventory in (available,connected):
            for i, (_, expiry) in list(inventory.items()):
                if expiry < now:del inventory[i]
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
        ice,turn_status=ice_servers()
        ids=registered()
        with lock:
            clean()
            return {'available': sorted(i for shop,i in available if shop==g.store_id and i in ids), 'connected':sorted(i for shop,i in connected if shop==g.store_id and i in ids), 'registered':sorted(ids), 'iceServers': ice, 'turnConfigured':turn_configured(ice), 'turnStatus':turn_status, 'storeId':str(g.store_id), 'hosted':hosted, 'transportVersion':'final-live-v4'}
    @app.post('/rtc/offer')
    def rtc_offer():
        d = body()
        camera = d.get('camera')
        if not isinstance(camera, str) or camera not in registered():
            abort(404)
        offer = sdp(d, 'offer')
        profile=d.get('profile','focus')
        mode=d.get('iceMode','full')
        if mode not in ('direct','full'):abort(400)
        if profile not in ('focus','preview'):abort(400)
        with lock:
            clean()
            if (g.store_id,camera) not in available:
                abort(409)
            if sum(s['shop']==g.store_id for s in sessions.values()) >= 32:
                abort(429)
            sid = secrets.token_urlsafe(24)
            sessions[sid] = dict(shop=g.store_id,camera=camera, offer=offer, expires=time.monotonic()+SESSION_TTL,
                                 status='pending', connector=None, claimed_at=0, profile=profile, ice_mode=mode, switchable=False, revision=0, applied=0)
            return {'id': sid}
    @app.post('/rtc/answer')
    def rtc_answer():
        d = body()
        sid = d.get('id')
        if not isinstance(sid, str):
            abort(400)
        target=d.get('switchCamera')
        if target is not None and (not isinstance(target,str) or target not in registered()):abort(404)
        with lock:
            clean()
            s = sessions.get(sid)
            if s is None or s['shop'] != g.store_id:
                return {'status': 'expired'}
            if 'profile' in d:
                if d['profile'] not in ('focus','preview'):abort(400)
                s['profile']=d['profile']
            if target is not None:
                if not s['switchable'] or s['status']!='answered':abort(409)
                if available.get((g.store_id,target),(None,0))[0]!=s['connector']:abort(409)
                if s['camera']!=target:
                    s['camera']=target
                    s['revision']+=1
            s['expires'] = time.monotonic()+SESSION_TTL
            result={'status': s['status'], 'sdp': None if d.get('lease') is True else s.get('answer')}
            if s['switchable']:
                result.update(switchable=True,camera=s['camera'],revision=s['revision'],applied=s['applied'])
            return result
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
        ready = d.get('ready',ids) # old connector remains compatible
        if not isinstance(ready,list) or len(ready)>16 or any(not isinstance(i,str) for i in ready) or not set(ready).issubset(ids):
            abort(400)
        allowed = set(ids) & registered()
        fresh = set(ready) & allowed
        with lock:
            clean()
            for i in allowed:
                key=(g.store_id,i)
                connected[key]=(connector,time.monotonic()+HEARTBEAT_TTL)
                if i in fresh:
                    available[key]=(connector,time.monotonic()+HEARTBEAT_TTL)
                elif available.get(key,(None,0))[0]==connector:
                    available.pop(key,None)
            # A complete poll is the connector's current inventory, not a delta.
            for inventory in (connected,available):
                for key,(owner,_) in list(inventory.items()):
                    if key[0]==g.store_id and owner==connector and key[1] not in allowed:
                        inventory.pop(key,None)
            offers, active, profiles, targets = [], [], {}, {}
            applied=d.get('switchApplied',{})
            if not isinstance(applied,dict):abort(400)
            for sid, s in sessions.items():
                if s['shop'] != g.store_id or s['camera'] not in allowed:
                    continue
                now=time.monotonic()
                if s['camera'] in fresh and (s['status']=='pending' or (s['status']=='claimed' and s['connector']!=connector and now-s['claimed_at']>35)):
                    s['status'], s['connector'], s['claimed_at'] = 'claimed', connector, now
                    s['switchable']=d.get('switchCapable') is True
                if s['connector'] == connector and s['status'] in ('claimed','answered'):
                    active.append(sid)
                    profiles[sid]=s.get("profile","focus")
                    if s['switchable']:
                        ack=applied.get(sid)
                        if type(ack) is int and ack==s['revision']:s['applied']=ack
                        targets[sid]={'camera':s['camera'],'revision':s['revision']}
                    # Redeliver a claimed offer until an answer is recorded. Sender deduplicates by id.
                    if s['status']=='claimed':
                        offers.append({'id':sid, 'camera':s['camera'], 'sdp':s['offer'],'profile':s.get('profile','focus'),'iceMode':s['ice_mode']})
        ice,turn_status=ice_servers()
        return {'offers':offers, 'active':active, 'profiles':profiles, 'targets':targets,'registered':sorted(allowed), 'iceServers':connector_ice(ice), 'turnStatus':turn_status}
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
            if not s or s['shop'] != g.store_id or s['connector'] != d.get('connector') or s['status'] not in ('claimed','answered'):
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
                key=(g.store_id,i)
                if available.get(key,(None,0))[0]==connector:available.pop(key,None)
                if connected.get(key,(None,0))[0]==connector:connected.pop(key,None)
        return {'ok':True}

    def rtc_available(store_id,camera):
        with lock:
            clean()
            return (store_id,camera) in available
    return rtc_available
