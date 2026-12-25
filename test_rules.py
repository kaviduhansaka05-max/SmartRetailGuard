"""Deterministic rule and routing tests. No trained models or camera needed."""
import sys,unittest,types
try:import cv2
except ImportError:sys.modules['cv2']=types.ModuleType('cv2')
from detectors import cashier,shop,possible_concealment_prototype as advanced
from vision import risk,cashier_alerts,shop_alerts
class Rules(unittest.TestCase):
 def test_bands(self):
    self.assertEqual([risk(x) for x in (0,4,5,6,7,8,9)],[None,None,'Review','Review','High','High','Urgent'])
 def test_sbs(self):
    engine=shop.BehaviourEngine();levels={};alerts=[]
    for i in range(8):
        feat=dict(bent=bool(i%2),head=(-1)**i,shoulder=0,knee=80,lean=5,wrists=True)
        events=engine.observe(1,i*.5,feat)
        alerts+=shop_alerts(events,levels)
    self.assertEqual(len(alerts),1)
    self.assertEqual(engine.tracks[1].score(),5)
 def test_escalation(self):
    levels={};code='SAM3_REPEATED_PATROLLING'
    ev=[dict(person_id=1,sbs_after_event=x,type='BEHAVIOUR_DETECTED',module=code,note='cue') for x in (2,5,5,7,9)]
    self.assertEqual([a[2] for a in shop_alerts(ev,levels)],['Review','High','Urgent'])
 def test_conceal(self):
    self.assertEqual(shop_alerts([dict(type='POSSIBLE_CONCEALMENT_REVIEW',person_id=3,note='review')],{})[0][2],'Urgent')
    self.assertEqual(advanced.ConcealmentReviewEngine(8).update(0,{},[])[1],[])
 def test_drawer(self):
    zones=dict(cashier=[0,0,100,100],queue=[120,0,220,100])
    for presence in (False,True):
        engine=cashier.CashierEngine(zones,8,['cash-register-open','cash-register-close'])
        people=[dict(id=1,box=[0,0,90,90],joints=[None]*17)]
        if presence:people.append(dict(id=2,box=[130,0,200,90],joints=[None]*17))
        for i in range(36):engine.process(i,people,[],[('cash-register-open',[25,25,65,65],.9)])
        self.assertEqual(len(engine.events),0 if presence else 1)
 def test_cash(self):
    e=cashier.CashierEngine(dict(cashier=[0,0,100,100],queue=[120,0,220,100]),8,['cash'])
    for i in range(7):e.process(i,[],[],[('cash',[10,10,20,20],.8)])
    self.assertEqual(cashier_alerts(e.events)[0][2],'High')
 def test_hip_review(self):
    self.assertEqual(cashier_alerts([dict(event_type='COUNTER_TO_HIP_REVIEW',label='cue',reason='motion')])[0][2],'Urgent')
if __name__=='__main__':unittest.main()
