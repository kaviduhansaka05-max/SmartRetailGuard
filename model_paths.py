"""Read-only model locations. No browser-supplied executable or model paths."""
from pathlib import Path
import json, sys, os
ROOT=Path(__file__).resolve().parent
config=ROOT/'local_ai.json'
AI=Path(os.getenv('SRG_AI_ROOT') or (json.loads(config.read_text(encoding='utf-8-sig'))['project'] if config.exists() else ROOT))
MODELS=ROOT/'models'
REL=Path('third_party/hand_object_detector_pytorch')
SOURCE=Path('handobdet/hand_object_detector.py')
WEIGHT=Path('handobdet/models/res101_handobj_100K/pascal_voc/faster_rcnn_1_8_89999.pth')
HAND=next((r/REL for r in (AI,ROOT) if (r/REL/SOURCE).is_file() and (r/REL/WEIGHT).is_file()),AI/REL)
HAND_OBJECT_SOURCE=HAND/SOURCE
CHECKPOINT=HAND/WEIGHT
def weights(name):
    for parent in (MODELS,ROOT,AI,AI/'models'):
        p=parent/name
        if p.is_file(): return str(p)
    return name
def enable_hand():
    if not HAND_OBJECT_SOURCE.is_file():raise FileNotFoundError('Missing '+str(HAND_OBJECT_SOURCE))
    if not CHECKPOINT.is_file() or CHECKPOINT.stat().st_size==0:raise FileNotFoundError('Missing or empty '+str(CHECKPOINT))
    if str(HAND) not in sys.path:sys.path.insert(0,str(HAND))
    import handobdet
    if Path(handobdet.__file__).resolve().parent != (HAND/'handobdet').resolve():
        raise ImportError('A different copy of handobdet is loaded. Check local_ai.json.')
    return handobdet.HandObjectDetector
