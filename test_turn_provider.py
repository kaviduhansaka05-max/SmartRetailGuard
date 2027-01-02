import io,json,os,unittest
from unittest.mock import patch
from turn_provider import ManagedTurn,connector_ice
FAKE={'iceServers':[{'urls':['stun:example:3478']},{'urls':['turn:example:3478?transport=udp','turns:example:443?transport=tcp','turn:example:53?transport=udp'],'username':'temporary','credential':'temporary-secret'}]}
class TurnTests(unittest.TestCase):
 def test_cache_and_allowlist(self):
  calls=[]
  def opener(request,timeout):
   calls.append((request.full_url,timeout))
   self.assertIn('/key-id/credentials/generate-ice-servers',request.full_url)
   self.assertEqual(request.get_header('Authorization'),'Bearer server-secret')
   self.assertEqual(request.get_header('User-agent'),'SmartRetailGuard/1.0')
   return io.BytesIO(json.dumps(FAKE).encode())
  with patch.dict(os.environ,{'CF_TURN_KEY_ID':'key-id','CF_TURN_KEY_TOKEN':'server-secret','CF_TURN_ALLOWED_STORE_IDS':'7'},clear=True):
   p=ManagedTurn(opener)
   self.assertEqual(p.get(8),([],'store-not-enabled'))
   ice,status=p.get(7);self.assertEqual(status,'ready');self.assertEqual(p.get(7),(ice,status))
   self.assertEqual(len(calls),1)
   self.assertNotIn('server-secret',json.dumps(ice))
   self.assertTrue(all(':53' not in u for x in ice for u in x['urls']))
   os.environ['SRG_TURN_CONNECTOR_TRANSPORT']='tls'
   self.assertTrue(connector_ice(ice)[0]['urls'][0].startswith('turns:'))
 def test_failure_and_backoff(self):
  calls=[]
  def bad(*args,**kw):calls.append(1);raise OSError()
  with patch.dict(os.environ,{'CF_TURN_KEY_ID':'key-id','CF_TURN_KEY_TOKEN':'secret','CF_TURN_ALLOWED_STORE_IDS':'7'},clear=True):
   p=ManagedTurn(bad)
   self.assertEqual(p.get(7),([],'provider-unavailable'))
   self.assertEqual(p.get(7),([],'provider-unavailable'))
   self.assertEqual(len(calls),1)
if __name__=='__main__':unittest.main(verbosity=2)
