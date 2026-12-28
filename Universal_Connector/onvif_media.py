"""Read-only ONVIF Media 1 discovery, using owner-provided credentials.
No camera configuration or PTZ operations.
"""
import base64
import datetime as dt
import hashlib
import secrets
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

DEVICE='http://www.onvif.org/ver10/device/wsdl'
MEDIA='http://www.onvif.org/ver10/media/wsdl'
TT='http://www.onvif.org/ver10/schema'
SOAP='http://www.w3.org/2003/05/soap-envelope'
WSSE='http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd'
WSU='http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd'

class LoginRejected(Exception):pass

def lname(e):return e.tag.rsplit('}',1)[-1]
def first(el,name):
    return next((e for e in el.iter() if lname(e)==name),None)
def value(el,name,default=''):
    if el is None:return default
    e=first(el,name)
    return (e.text or default) if e is not None else default

def same_device(uri,host,schemes=('http','https')):
    p=urlsplit(uri)
    return p.scheme in schemes and p.hostname==host and p.username is None and p.password is None

def soap_envelope(namespace,operation,body,user,password):
    tag=lambda n,k:f'{{{n}}}{k}'
    root=ET.Element(tag(SOAP,'Envelope'))
    header=ET.SubElement(root,tag(SOAP,'Header'))
    security=ET.SubElement(header,tag(WSSE,'Security'))
    token=ET.SubElement(security,tag(WSSE,'UsernameToken'))
    nonce=secrets.token_bytes(16)
    created=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    digest=base64.b64encode(hashlib.sha1(nonce+created.encode()+password.encode()).digest()).decode()
    ET.SubElement(token,tag(WSSE,'Username')).text=user
    ET.SubElement(token,tag(WSSE,'Password'),Type='http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0#PasswordDigest').text=digest
    ET.SubElement(token,tag(WSSE,'Nonce'),EncodingType='http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-soap-message-security-1.0#Base64Binary').text=base64.b64encode(nonce).decode()
    ET.SubElement(token,tag(WSU,'Created')).text=created
    b=ET.SubElement(root,tag(SOAP,'Body'))
    op=ET.SubElement(b,tag(namespace,operation))
    if body:body(op)
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)

def query(endpoint,host,namespace,operation,body,user,password):
    import requests
    from requests.auth import HTTPDigestAuth
    if not same_device(endpoint,host):raise ValueError('ONVIF endpoint points to another device.')
    message=soap_envelope(namespace,operation,body,user,password)
    headers={'Content-Type':f'application/soap+xml; charset=utf-8; action="{namespace}/{operation}"'}
    with requests.Session() as sess:
        sess.trust_env=False
        with sess.post(endpoint,data=message,headers=headers,auth=HTTPDigestAuth(user,password),
                       timeout=(3,5),allow_redirects=False,stream=True) as resp:
            if resp.status_code in (401,403):raise LoginRejected('ONVIF credentials or permissions rejected.')
            if resp.status_code not in (200,400,500):raise RuntimeError('ONVIF endpoint not available.')
            chunks=[];size=0
            for chunk in resp.iter_content(32768):
                size+=len(chunk)
                if size>2_000_000:raise RuntimeError('Oversized ONVIF response.')
                chunks.append(chunk)
            raw=b''.join(chunks)
    if b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():raise ValueError('Unsupported XML')
    root=ET.fromstring(raw)
    fault=first(root,'Fault')
    if fault is not None:
        reason=' '.join(fault.itertext()).lower()
        if any(w in reason for w in ('notauthorized','not authorized','failedauthentication','unauthorized','invalidsecurity')):
            raise LoginRejected('ONVIF credentials/permissions rejected (check DVR clock and ONVIF account).')
        raise RuntimeError('ONVIF request was rejected.')
    return root

def discover_profiles(endpoint,host,user,password,stop,report=lambda msg:None,call=query):
    # GetCapabilities returns the actual media endpoint. No credentials are
    # sent to a third-party host even if a recorder advertises one.
    cap=call(endpoint,host,DEVICE,'GetCapabilities',
             lambda op:setattr(ET.SubElement(op,f'{{{DEVICE}}}Category'),'text','Media'),user,password)
    media=first(cap,'Media'); address=value(media,'XAddr')
    if not address or not same_device(address,host):raise RuntimeError('No same-device ONVIF Media 1 endpoint.')
    profiles=call(address,host,MEDIA,'GetProfiles',None,user,password)
    result=[]
    for idx,p in enumerate(e for e in profiles.iter() if lname(e)=='Profiles'):
        if stop.is_set():break
        token=p.attrib.get('token')
        if not token:continue
        source=first(p,'VideoSourceConfiguration');encoder=first(p,'VideoEncoderConfiguration')
        source_key=value(source,'SourceToken') or (source.attrib.get('token') if source is not None else token)
        try: pixels=int(value(encoder,'Width','0'))*int(value(encoder,'Height','0'))
        except ValueError:pixels=0
        def setup(op):
            s=ET.SubElement(op,f'{{{MEDIA}}}StreamSetup')
            ET.SubElement(s,f'{{{TT}}}Stream').text='RTP-Unicast'
            t=ET.SubElement(s,f'{{{TT}}}Transport')
            ET.SubElement(t,f'{{{TT}}}Protocol').text='RTSP'
            ET.SubElement(op,f'{{{MEDIA}}}ProfileToken').text=token
        try:
            root=call(address,host,MEDIA,'GetStreamUri',setup,user,password)
            uri=value(root,'Uri')
            if same_device(uri,host,('rtsp','rtsps')):
                result.append(dict(source=source_key,token=token,name=value(p,'Name',f'Camera {idx+1}'),pixels=pixels,uri=uri))
        except LoginRejected:raise
        except Exception:report('One ONVIF profile did not return a usable same-device stream.')
    return result

def group_profiles(rows):
    groups={}
    for row in rows:groups.setdefault(row['source'],[]).append(row)
    result=[]
    for source, profiles in groups.items():
        # highest resolution main, lowest sub; if equal do not invent a substream.
        profiles.sort(key=lambda r:r['pixels'],reverse=True)
        streams={'Main stream':profiles[0]['uri']}
        if len(profiles)>1 and profiles[-1]['uri']!=profiles[0]['uri']:
            streams['Sub stream']=profiles[-1]['uri']
        result.append((source,profiles[0]['name'],streams))
    return result
