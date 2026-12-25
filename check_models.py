"""On-device test without sending footage or credentials."""
from model_paths import AI,CHECKPOINT,HAND_OBJECT_SOURCE,MODELS,enable_hand,weights
import sys,traceback
print('Python:',sys.executable)
print('Local AI folder:',AI)
for path in (MODELS/'drawer.pt',HAND_OBJECT_SOURCE,CHECKPOINT):
    print('Found' if path.is_file() else 'MISSING',path)
for name in ['yolo26n.pt','yolo26n-pose.pt','yolov8n.pt','yolo11n-pose.pt']:
    print(name,weights(name) if weights(name)!=name else 'not found locally, first use may download')
errors=0
try:
    from ultralytics import YOLO
    model=YOLO(str(MODELS/'drawer.pt'))
    print('Drawer classes:',model.names)
    assert {'cash-register-open','cash-register-close'}<=set(model.names.values())
    print('Drawer model loaded.')
except Exception:
    traceback.print_exc();errors+=1
try:
    from detectors import combined_outputs
    combined_outputs.verify_100doh()
    detector=enable_hand()(input_format='BGR',tresh_obj=.30,thresh_hands=.30)
    print('100DOH initialised from the local installation.')
except Exception:
    traceback.print_exc();errors+=1
print('Checks finished. Failures:',errors)
sys.exit(int(bool(errors)))
