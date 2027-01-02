"""Offline regression tests. No real DVR or live store credentials are needed."""
import base64
import io
import json
import socket
import threading
import time
import unittest
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET
from PIL import Image
from discovery import Adapter,discover,local_ip,inspect_ports,rtsp_signature
from cameras import Camera,Reader,get_cameras,TEMPLATES,authenticated_uri,add_credentials,camera_id,probe
from onvif_media import LoginRejected,discover_profiles,group_profiles,soap_envelope,DEVICE,MEDIA
from cloud_share import Share,batches,website_host,encode,post,HttpStatus
from native_bridge import NativeBridge

class DiscoveryTests(unittest.TestCase):
    def test_no_public_scan(self):
        with self.assertRaises(ValueError):local_ip('8.8.8.8')
        with self.assertRaises(ValueError):discover(Adapter('test','192.168.1.10','192.168.0.0/16'),threading.Event())
    def test_two_ports(self):
        stop=threading.Event()
        with patch('discovery.tcp_open',side_effect=lambda h,p,t:p in (9000,18004)),patch('discovery.rtsp_signature',return_value=False):
            out=inspect_ports('192.168.1.100',stop)
        self.assertEqual(list(out),[9000,18004]);self.assertIn('Possible',out[9000])
    def test_custom_port(self):
        with patch('discovery.tcp_open',side_effect=lambda h,p,t:p==10000),patch('discovery.rtsp_signature',return_value=True):
            out=inspect_ports('192.168.1.100',threading.Event(),[10000])
        self.assertEqual(out,{10000:'RTSP verified'})
    def test_discover(self):
        with patch('discovery.ws_discover',return_value={'192.168.2.2':{'http://192.168.2.2/onvif/device_service'}}),patch('discovery.tcp_open',side_effect=lambda h,p,t:h=='192.168.2.2' and p in (554,9000)):
            rows=discover(Adapter('LAN','192.168.2.1','192.168.2.0/29'),threading.Event())
        self.assertEqual(list(rows),['192.168.2.2']);self.assertEqual(rows['192.168.2.2']['ports'],[554,9000])
    def test_actual_tcp_rtsp_signature(self):
        s=socket.socket();s.bind(('127.0.0.1',0));s.listen(1);port=s.getsockname()[1]
        def serve():
            with s:
                client,_=s.accept()
                with client:
                    client.recv(1024);client.sendall(b'RTSP/1.0 200 OK\r\nCSeq: 1\r\n\r\n')
        worker=threading.Thread(target=serve,daemon=True);worker.start()
        self.assertTrue(rtsp_signature('127.0.0.1',port));worker.join(2)

class CameraTests(unittest.TestCase):
    def test_hikvision_address(self):
        self.assertEqual(TEMPLATES['Hikvision / HiLook'](6,'Main stream'),'/Streaming/Channels/601')
        uri=authenticated_uri('192.168.1.2',554,TEMPLATES['Hikvision / HiLook'](6,'Sub stream'),'owner','a@b:/')
        self.assertEqual(uri,'rtsp://owner:a%40b%3A%2F@192.168.1.2:554/Streaming/Channels/602')
    def test_sparse_channels_and_stream(self):
        def is_live(url,stop):
            return urlsplit(url).path in ('/Streaming/Channels/102','/Streaming/Channels/601','/Streaming/Channels/1202')
        cams=get_cameras('192.168.1.2',554,'Automatic','owner','secret','Sub stream',12,threading.Event(),lambda *_:None,probe_fn=is_live)
        self.assertEqual([c.name for c in cams],['Camera 1','Camera 6','Camera 12']);self.assertEqual(cams[1].quality,'Main stream')
        self.assertEqual(len({c.id for c in cams}),3);self.assertNotIn('secret',repr(cams))
    def test_legacy_fail_closed(self):
        with self.assertRaisesRegex(RuntimeError,'not confirmed/supported'):
            get_cameras('192.168.1.100',18004,'Automatic','admin','correct','Main stream',12,threading.Event(),lambda *_:None)
    def test_native9000_configured_channels(self):
        from native_port9000 import NativeSource
        with patch('cameras.prepare_native'):
            cams=get_cameras('192.168.1.100',9000,'Automatic','admin','secret','Main stream',3,threading.Event(),lambda *_:None)
        self.assertEqual([c.name for c in cams],['Camera 1','Camera 2','Camera 3'])
        self.assertTrue(all(isinstance(c.streams['Main stream'],NativeSource) for c in cams))
        self.assertEqual(cams[2].streams['Sub stream'].channel,3)
        self.assertEqual(cams[2].streams['Sub stream'].stream,1)
        self.assertNotIn('secret',repr(cams[2].streams))
    def test_native_packet_framing_and_avc(self):
        from native_port9000 import read_packet,annex_b
        import struct
        a,b=socket.socketpair()
        with a,b:
            payload=b'\x00\x00\x00\x01\x67\x01'
            a.sendall(struct.pack('<I',len(payload))+payload)
            self.assertEqual(read_packet(b,threading.Event(),time.monotonic()+1),payload)
            self.assertTrue(annex_b(payload))
            self.assertFalse(annex_b(b'not video'))
            a.sendall(struct.pack('<I',0))
            with self.assertRaises(RuntimeError):read_packet(b,threading.Event(),time.monotonic()+1)
    def test_auth_stop(self):
        seen=[]
        def deny(url,stop):seen.append(url);raise LoginRejected()
        with self.assertRaises(LoginRejected):
            get_cameras('192.168.1.2',554,'Automatic','admin','wrong','Main stream',16,threading.Event(),lambda *_:None,probe_fn=deny)
        self.assertEqual(len(seen),1)
    def test_other_host_rejected(self):
        with self.assertRaises(ValueError):add_credentials('rtsp://192.168.1.3/live','192.168.1.2','u','p')
        with self.assertRaises(ValueError):add_credentials('rtsp://alice:secret@192.168.1.2/live','192.168.1.2','u','p')
    def test_native_adapter_mock(self):
        class Bridge:
            installed=True
            def __init__(self):self.seen=[]
            def register(self,url):
                self.seen.append(url);return 'rtsp://127.0.0.1:8554/'+str(len(self.seen))
        bridge=Bridge()
        cams=get_cameras('192.168.1.100',34567,'Automatic','u','p','Sub stream',2,threading.Event(),lambda *_:None,bridge=bridge,probe_fn=lambda *_:True)
        self.assertEqual(len(cams),2);self.assertIn('channel=0&subtype=1',bridge.seen[0]);self.assertIn('channel=0&subtype=0',bridge.seen[1])
    def test_direct_worker_frame(self):
        c=Camera('test','Test','RTSP',{'Sub stream':'rtsp://127.0.0.1/test'})
        class Frame:
            def to_image(self):return Image.new('RGB',(64,48),'red')
        def frames(uri):
            yield Frame()
            while not c.worker.stop.is_set():time.sleep(.01)
        c.worker=Reader(c.streams[c.quality],c.buffer,c,decoder=frames);c.worker.start()
        deadline=time.monotonic()+2
        while c.buffer.read()[0] is None and time.monotonic()<deadline:time.sleep(.01)
        image,stamp=c.buffer.read();self.assertIsNotNone(image);self.assertEqual(c.status,'Live')
        c.stop();c.worker.join(2);self.assertFalse(c.worker.is_alive())

class ONVIFTests(unittest.TestCase):
    def test_password_not_plaintext(self):
        doc=soap_envelope(DEVICE,'GetCapabilities',None,'owner','super-secret')
        self.assertIn(b'owner',doc);self.assertNotIn(b'super-secret',doc);self.assertIn(b'PasswordDigest',doc)
    def test_profiles_and_grouping(self):
        profile_xml='<root><Profiles token="a"><Name>Shop</Name><VideoSourceConfiguration><SourceToken>source1</SourceToken></VideoSourceConfiguration><VideoEncoderConfiguration><Width>1920</Width><Height>1080</Height></VideoEncoderConfiguration></Profiles><Profiles token="b"><Name>Shop sub</Name><VideoSourceConfiguration><SourceToken>source1</SourceToken></VideoSourceConfiguration><VideoEncoderConfiguration><Width>640</Width><Height>360</Height></VideoEncoderConfiguration></Profiles></root>'
        def call(uri,host,namespace,op,body,user,pw):
            if op=='GetCapabilities':return ET.fromstring('<root><Media><XAddr>http://192.168.1.100/media</XAddr></Media></root>')
            if op=='GetProfiles':return ET.fromstring(profile_xml)
            el=ET.Element('request');body(el);token=el[-1].text
            return ET.fromstring(f'<root><Uri>rtsp://192.168.1.100/{token}</Uri></root>')
        rows=discover_profiles('http://192.168.1.100/onvif/device_service','192.168.1.100','admin','pw',threading.Event(),call=call)
        groups=group_profiles(rows);self.assertEqual(len(groups),1)
        self.assertEqual(groups[0][2],{'Main stream':'rtsp://192.168.1.100/a','Sub stream':'rtsp://192.168.1.100/b'})
    def test_redirected_media_endpoint_rejected(self):
        with self.assertRaises(RuntimeError):
            discover_profiles('http://192.168.1.100/onvif/device_service','192.168.1.100','u','p',threading.Event(),call=lambda *_:ET.fromstring('<root><Media><XAddr>http://192.168.1.101/media</XAddr></Media></root>'))

class CloudTests(unittest.TestCase):
    def test_https(self):
        self.assertEqual(website_host('https://example.com/'),'example.com')
        with self.assertRaises(ValueError):website_host('http://example.com')
        with self.assertRaises(ValueError):website_host('https://example.com/path')
    def test_batches_count_and_quality(self):
        x={str(i):'x'*100 for i in range(35)}
        self.assertEqual([len(b) for b in batches(x)],[16,16,3])
        img=Image.new('RGB',(1920,1080),'blue')
        with Image.open(io.BytesIO(base64.b64decode(encode(img)))) as result:self.assertEqual(result.size,(1280,720))
    def test_split_payload(self):
        self.assertEqual([len(b) for b in batches({str(i):'x'*1900000 for i in range(5)})],[2,2,1])
    def test_five_camera_limit_and_registration(self):
        sources={str(i):Camera(str(i),f'Camera {i}','RTSP',{'Sub stream':'rtsp://dummy'}) for i in range(6)}
        for c in sources.values():c.buffer.publish(Image.new('RGB',(64,48),'white'))
        with self.assertRaises(ValueError):
            Share('127.0.0.1:8766','fixture',sources,lambda *_:None)
        sources.pop('5')
        calls=[];groups=[];done=threading.Event()
        def receiver(host,token,path,obj):
            self.assertEqual(token,'fixture')
            if path=='/api/ingest-batch':
                self.assertEqual(set(obj['frames']),set(sources))
                self.assertEqual(calls[0][0],'/api/live-cameras')
                done.set()
            calls.append((path,obj))
        share=Share('127.0.0.1:8766','fixture',sources,lambda *_:None,post_fn=receiver,
                    relay_fn=lambda h,t,m,s,r:groups.append(list(m)))
        share.start();self.assertTrue(done.wait(3));share.stop.set();share.thread.join(2)
        for th in share.rtc:th.join(2)
        self.assertEqual([len(g) for g in groups],[5])
        self.assertEqual(len(calls[0][1]['cameras']),5)
    def test_token_rejection_stops(self):
        share=Share('127.0.0.1:8766','fixture',{'a':Camera('a','A','RTSP',{'Sub stream':'x'})},
                    lambda *_:None,post_fn=lambda *_:(_ for _ in ()).throw(HttpStatus(401)))
        share.start();share.thread.join(2);self.assertTrue(share.stop.is_set())
    def test_real_http_request(self):
        received=[]
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                received.append((self.path,self.headers['Authorization'],json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
                self.send_response(204);self.end_headers()
        try:server=ThreadingHTTPServer(('127.0.0.1',8766),Handler)
        except OSError:return self.skipTest('Loopback port 8766 already in use')
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        try:post('127.0.0.1:8766','test-token','/api/register',{'camera_id':'test','display_name':'Test'})
        finally:server.shutdown();server.server_close();worker.join(2)
        self.assertEqual(received,[('/api/register','Bearer test-token',{'camera_id':'test','display_name':'Test'})])
if __name__=='__main__':unittest.main(verbosity=2)
