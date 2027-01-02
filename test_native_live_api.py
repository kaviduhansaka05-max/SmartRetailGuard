"""Run with the existing web Python, not the GPU environment. Uses isolated SQLite."""
import io,os,tempfile,time,uuid,base64
from pathlib import Path
from PIL import Image

def main():
    with tempfile.TemporaryDirectory() as d:
        os.environ['DATABASE_URL']='sqlite:///'+str(Path(d)/'test.db')
        os.environ['HOSTED']='0'
        os.environ['SMTP_HOST']=''
        import app as server
        server.app.testing=True
        o=server.app.test_client();dev=server.app.test_client()
        def post(c,p,x,token=None):
            return c.post(p,json=x,headers={'Authorization':'Bearer '+token} if token else {'X-SRG':'1'},base_url='http://localhost')
        def get(c,p,token=None):
            return c.get(p,headers={'Authorization':'Bearer '+token} if token else {},base_url='http://localhost')
        assert post(o,'/auth',dict(setup=True,store='Test',email='test@example.test',password='test-password-123',confirm='test-password-123')).status_code==200
        token=post(o,'/manage',{'token':True}).json['token']
        roster=lambda n:{'cameras':[dict(camera_id='cam'+str(i),display_name='Camera '+str(i)) for i in range(n)]}
        assert post(dev,'/api/live-cameras',roster(6),token).status_code==400
        assert post(dev,'/api/live-cameras',roster(5),token).status_code==200
        assert post(dev,'/api/register',{'camera_id':'extra'},token).status_code==409
        assert get(dev,'/api/ai/config').status_code==401
        assert len(get(dev,'/api/ai/config',token).json['cameras'])==5
        assert post(dev,'/ai/config',dict(camera_id='cam0',role='floor',zones=[]),token).status_code in (401,403)
        assert post(o,'/ai/config',dict(camera_id='cam0',role='floor',zones=[])).status_code==200
        t=time.time();p=dict(role='floor',entered=0,exited=0,observed_seconds=1,queue_now=None,zones=[],coverage='reduced',capabilities={},people_now=3,sample_stamp=t,analysis_delay_s=.5,due_samples=6,analyzed_samples=3)
        body=dict(id=uuid.uuid4().hex,camera_id='cam0',stamp=t,packet=p)
        assert post(dev,'/ai/telemetry',body,token).json['added']==1
        assert post(dev,'/ai/telemetry',body,token).json['added']==0
        result=get(o,'/ai/analytics').json
        assert result['people_visible']==3 and result['measured_cameras']==1 and result['active_cameras']==5
        assert result['peak_occupancy'] is None
        b=io.BytesIO();Image.new('RGB',(32,32)).save(b,'JPEG')
        incident=dict(id=uuid.uuid4().hex,camera_id='cam0',stamp=t,kind='Shop floor',title='Possible theft detected',risk='Urgent',details='Human review required.',jpeg=base64.b64encode(b.getvalue()).decode(),analysis_delay_s=.5)
        r=post(dev,'/ai/incident',incident,token)
        assert r.status_code==200 and r.json['added']==1
        assert post(dev,'/ai/incident',incident,token).json['added']==0
        assert get(o,'/ai/evidence/'+r.json['event_id']).data==b.getvalue()
        assert get(dev,'/ai/evidence/'+r.json['event_id'],token).status_code==401
        assert post(dev,'/api/live-cameras',{'cameras':[dict(camera_id='new',display_name='New')]},token).status_code==200
        assert len(get(o,'/state').json['cams'])==1
        assert post(dev,'/ai/telemetry',body,token).status_code==404
        assert post(dev,'/api/ingest-batch',{'frames':{'cam0':incident['jpeg']}},token).status_code==404
        assert get(o,'/ai/evidence/'+r.json['event_id']).status_code==200
        server.db.dispose()
        print('Native Live API: passed')
if __name__=='__main__':main()
