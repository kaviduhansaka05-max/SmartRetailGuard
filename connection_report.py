"""Bounded local RTSP diagnostics. Reports contain no passwords, tokens or auth headers."""
from pathlib import Path
from contextlib import ExitStack
from urllib.parse import urlsplit, urlunsplit, urljoin, unquote
import base64, datetime, hashlib, json, os, platform, re, secrets, socket, sys, time

def item(stage,status,detail,**extra):
    return dict(stage=stage,status=status,detail=detail,**extra)

def runtime():
    d={'python':platform.python_version(),'executable':sys.executable,'platform':platform.platform()}
    try:
        import cv2
        d['opencv']=cv2.__version__
        d['opencv_module']=cv2.__file__
        d['ffmpeg_build']=[line.strip() for line in cv2.getBuildInformation().splitlines()
            if re.search(r'FFMPEG:|avcodec:|avformat:|avutil:',line)]
        d['ffmpeg_backend']=bool(cv2.videoio_registry.hasBackend(cv2.CAP_FFMPEG))
        d['capture_options']=os.environ.get('OPENCV_FFMPEG_CAPTURE_OPTIONS','') if os.environ.get('OPENCV_FFMPEG_CAPTURE_OPTIONS')=='rtsp_transport;tcp' else 'custom or unset'
    except Exception as e:d['opencv_error']=type(e).__name__
    return d

def clean_url(source):
    p=urlsplit(source)
    if p.scheme!='rtsp' or not p.hostname or not p.port:
        raise ValueError('unsupported address')
    return urlunsplit(('rtsp',f'{p.hostname}:{p.port}',p.path,p.query,'')),unquote(p.username or ''),unquote(p.password or '')

def target_metadata(source):
    if not isinstance(source,str):return {'source_type':'Windows viewer'}
    try:
        uri,user,pw=clean_url(source);p=urlsplit(uri)
        return {'recorder':p.hostname,'port':p.port,'path':p.path if re.fullmatch(r'/Streaming/Channels/\d+|/cam/realmonitor',p.path) else '[custom path omitted]','username_present':bool(user),'password_present':bool(pw)}
    except Exception:return {'source_type':'unparsed'}

def safe_control(base,control):
    p=urlsplit(base)
    if control=='*':return base
    candidate=urljoin(base.rstrip('/')+'/',control)
    q=urlsplit(candidate)
    if q.scheme!='rtsp' or q.hostname!=p.hostname or (q.port or 554)!=(p.port or 554) or q.username is not None or q.password is not None:
        raise ValueError('SDP control address refers to a different recorder')
    if any(c in candidate for c in '\r\n\t '):raise ValueError('invalid control URI')
    return candidate

def auth_value(challenge,method,uri,user,pw,nc):
    if any(x in user for x in '\r\n"'):raise ValueError('unsupported account characters')
    if challenge.lower().startswith('basic '):
        return 'Basic '+base64.b64encode((user+':'+pw).encode()).decode()
    if not challenge.lower().startswith('digest '):raise ValueError('unsupported authentication scheme')
    p={m.group(1).lower():m.group(2) if m.group(2) is not None else m.group(3) for m in re.finditer(r'(\w+)\s*=\s*(?:"([^"]*)"|([^,\s]+))',challenge[7:])}
    realm,nonce=p.get('realm',''),p.get('nonce','')
    algorithm=p.get('algorithm','MD5').upper()
    if not realm or not nonce or algorithm not in ('MD5','MD5-SESS','SHA-256','SHA-256-SESS'):
        raise ValueError('unsupported digest challenge')
    qops=[a.strip().lower() for a in p.get('qop','').split(',') if a.strip()]
    if qops and 'auth' not in qops:raise ValueError('unsupported digest qop')
    if any(any(ch in val for ch in '\r\n"') for val in (realm,nonce,uri,p.get('opaque',''))):raise ValueError('invalid digest challenge')
    h=lambda s:hashlib.new('sha256' if algorithm.startswith('SHA-256') else 'md5',s.encode()).hexdigest()
    cnonce=secrets.token_hex(8)
    a1=h(f'{user}:{realm}:{pw}')
    if algorithm.endswith('-SESS'):a1=h(f'{a1}:{nonce}:{cnonce}')
    a2=h(f'{method}:{uri}')
    counter=f'{nc:08x}'
    response=h(f'{a1}:{nonce}:{counter}:{cnonce}:auth:{a2}' if qops else f'{a1}:{nonce}:{a2}')
    fields=[f'username="{user}"',f'realm="{realm}"',f'nonce="{nonce}"',f'uri="{uri}"',f'response="{response}"',f'algorithm={algorithm}']
    if qops:fields.extend(['qop=auth',f'nc={counter}',f'cnonce="{cnonce}"'])
    elif algorithm.endswith('-SESS'):fields.append(f'cnonce="{cnonce}"')
    if 'opaque' in p:fields.append(f'opaque="{p["opaque"]}"')
    return 'Digest '+', '.join(fields)

class RTSP:
    def __init__(self,sock,user,pw):
        self.sock=sock;self.user=user;self.pw=pw;self.buf=bytearray();self.seq=0;self.nc=0;self.challenge='';self.session=''
    def fill(self,n,deadline):
        while len(self.buf)<n:
            remaining=deadline-time.monotonic()
            if remaining<=0:raise TimeoutError
            self.sock.settimeout(remaining)
            chunk=self.sock.recv(min(65536,max(4096,n-len(self.buf))))
            if not chunk:raise EOFError
            self.buf.extend(chunk)
    def take(self,n,deadline):
        self.fill(n,deadline);data=bytes(self.buf[:n]);del self.buf[:n];return data
    def response(self):
        deadline=time.monotonic()+5
        # Interleaved media may arrive before a subsequent RTSP response.
        while True:
            self.fill(1,deadline)
            if self.buf[0]!=36:break
            head=self.take(4,deadline);self.take(int.from_bytes(head[2:4],'big'),deadline)
        while b'\r\n\r\n' not in self.buf:
            if len(self.buf)>32768:raise ValueError('oversize header')
            self.fill(len(self.buf)+1,deadline)
        n=self.buf.index(b'\r\n\r\n')+4
        lines=self.take(n,deadline).decode('iso-8859-1').splitlines()
        match=re.match(r'RTSP/\d\.\d\s+(\d{3})\b',lines[0])
        if not match:raise ValueError('not an RTSP response')
        hdr={}
        for line in lines[1:]:
            if ':' in line:
                k,v=line.split(':',1);hdr.setdefault(k.lower(),[]).append(v.strip())
        length=int(hdr.get('content-length',['0'])[0])
        if not 0<=length<=262144:raise ValueError('invalid content length')
        return int(match.group(1)),hdr,self.take(length,deadline)
    def request(self,method,uri,headers=(),authenticate=True):
        if any(c in uri for c in '\r\n\t '):raise ValueError('invalid request URI')
        for attempt in range(2):
            self.seq+=1
            lines=[f'{method} {uri} RTSP/1.0',f'CSeq: {self.seq}','User-Agent: SmartRetailGuard-Diagnostic']
            if self.session:lines.append('Session: '+self.session)
            lines.extend(headers)
            sent=False
            if authenticate and self.challenge and self.user:
                self.nc+=1
                lines.append('Authorization: '+auth_value(self.challenge,method,uri,self.user,self.pw,self.nc));sent=True
            self.sock.settimeout(5)
            self.sock.sendall(('\r\n'.join(lines)+'\r\n\r\n').encode())
            status,hdr,body=self.response()
            if status==401 and not sent and authenticate and self.user and attempt==0:
                challenges=hdr.get('www-authenticate',[])
                self.challenge=next((v for v in challenges if v.lower().startswith('digest ')),next(iter(challenges),''))
                if self.challenge:continue
            return status,hdr,body,sent
    def packet(self,channel):
        deadline=time.monotonic()+5
        for _ in range(50):
            head=self.take(4,deadline)
            if head[0]!=36:raise ValueError('non-interleaved data after PLAY')
            data=self.take(int.from_bytes(head[2:4],'big'),deadline)
            if head[1]==channel and len(data)>=12 and data[0]>>6==2:
                return len(data)
        raise TimeoutError

def probe(source):
    """Probe the exact source after a decoder failure; never log request data."""
    rows=[];stage='TCP'
    try:
        uri,user,pw=clean_url(source);p=urlsplit(uri)
        rows.append(item('Input','PASS','RTSP address parsed',address=f'{p.hostname}:{p.port}',path=p.path if re.fullmatch(r'/Streaming/Channels/\d+|/cam/realmonitor',p.path) else '[custom path omitted]',username_present=bool(user),password_present=bool(pw)))
        t=time.monotonic()
        with ExitStack() as stack:
            sock=stack.enter_context(socket.create_connection((p.hostname,p.port),timeout=5))
            rows.append(item('TCP','PASS','Recorder port reachable',milliseconds=round((time.monotonic()-t)*1000)))
            client=RTSP(sock,user,pw)
            stage='OPTIONS'
            try:
                status,hdr,_,_=client.request('OPTIONS',uri,authenticate=False)
                rows.append(item(stage,'PASS' if status==200 else 'INFO',f'RTSP response {status}'))
            except (OSError,EOFError,ValueError) as e:
                rows.append(item(stage,'INCONCLUSIVE',f'No usable OPTIONS response: {type(e).__name__}; attempting DESCRIBE independently'))
                sock.close()
                stage='TCP reconnect for DESCRIBE'
                sock=stack.enter_context(socket.create_connection((p.hostname,p.port),timeout=5))
                client=RTSP(sock,user,pw)
            # Some DVRs reject OPTIONS but support DESCRIBE.
            stage='DESCRIBE / authentication'
            status,hdr,sdp,sent=client.request('DESCRIBE',uri,['Accept: application/sdp'])
            rows.append(item(stage,'PASS' if status==200 else 'FAIL',f'RTSP response {status}',authentication_sent=sent,scheme=('Digest' if client.challenge.lower().startswith('digest ') else 'Basic' if client.challenge.lower().startswith('basic ') else 'other' if client.challenge else 'none')))
            if status!=200:return rows
            stage='SDP / video track'
            is_video=False;control=None;codecs=[];aggregate=None;media_seen=False
            for line in sdp.decode('utf-8','replace').splitlines():
                if line.startswith('m='):
                    if is_video and control:break
                    is_video=line.startswith('m=video ');media_seen=True
                if not media_seen and line.startswith('a=control:') and aggregate is None:aggregate=line[10:].strip()
                if is_video and line.startswith('a=control:'):control=line[10:].strip()
                if is_video and line.startswith('a=rtpmap:'):
                    codec=re.search(r'\s([A-Za-z0-9_.-]{1,40})/',line)
                    if codec:codecs.append(codec.group(1))
            if not control:
                rows.append(item(stage,'FAIL','No usable video-track control URI in stream description'));return rows
            base=hdr.get('content-base',hdr.get('content-location',[uri]))[0]
            base=safe_control(uri,base)
            track=safe_control(base,control)
            play_uri=safe_control(base,aggregate) if aggregate else uri
            rows.append(item(stage,'PASS','Video track described',codecs=codecs))
            stage='SETUP / RTP over TCP'
            status,hdr,_,_=client.request('SETUP',track,['Transport: RTP/AVP/TCP;unicast;interleaved=0-1'])
            rows.append(item(stage,'PASS' if status==200 else 'FAIL',f'RTSP response {status}'))
            if status!=200:return rows
            session=hdr.get('session',[''])[0].split(';',1)[0].strip()
            transport=hdr.get('transport',[''])[0]
            channels=re.search(r'interleaved=(\d+)-(\d+)',transport,re.I)
            if not session or any(c in session for c in '\r\n') or not channels:
                rows.append(item(stage,'INCONCLUSIVE','Recorder did not provide a usable TCP session'));return rows
            client.session=session
            try:
                stage='PLAY'
                status,_,_,_=client.request('PLAY',play_uri)
                rows.append(item(stage,'PASS' if status==200 else 'FAIL',f'RTSP response {status}'))
                if status!=200:return rows
                stage='RTP video packets'
                size=client.packet(int(channels.group(1)))
                rows.append(item(stage,'PASS','First interleaved RTP packet received; decoding is a separate check',packet_bytes=size))
            finally:
                try:client.request('TEARDOWN',play_uri)
                except Exception:pass
    except Exception as e:
        # Never include exception text (may include an authenticated URI).
        rows.append(item(stage,'INCONCLUSIVE' if stage!='TCP' else 'FAIL',f'Probe stopped: {type(e).__name__}'))
    return rows

def save_report(method,attempts,deep=None):
    root=Path(__file__).resolve().parent/'diagnostics'
    root.mkdir(exist_ok=True)
    data={'timestamp':datetime.datetime.now().astimezone().isoformat(),'method':method,'runtime':runtime(),'connection_attempts':attempts,'rtsp_probe':deep or [],'notes':['401 without authentication can be normal.','A probe failure does not prove the DVR password is wrong.','RTP receipt does not establish successful video decoding.','Reports omit passwords, device tokens, raw RTSP headers and credential-bearing URLs.']}
    name='connection_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.json'
    path=root/name
    path.write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf-8')
    return path
