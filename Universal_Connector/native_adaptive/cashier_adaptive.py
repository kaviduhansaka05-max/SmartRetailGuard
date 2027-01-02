"""Rule-aware skip gate. No model output substitution, no threshold changes."""
import ast
import hashlib
import inspect
import json
import math
import textwrap
from functools import lru_cache

def signature(source):
    # AST structure is stable across line endings and Python 3.11/3.12
    # (3.12 introduced empty type_params fields on function definitions).
    def normalize(node):
        if isinstance(node,ast.AST):
            return [type(node).__name__,[[k,normalize(v)] for k,v in ast.iter_fields(node)
                    if not (k=="type_params" and not v)]]
        if isinstance(node,list):return [normalize(v) for v in node]
        return node
    return hashlib.sha256(json.dumps(normalize(ast.parse(textwrap.dedent(source))),separators=(',',':'),ensure_ascii=True).encode()).hexdigest()

KNOWN = {
    'choose_cashier': '286286d9f4a037d60ebee1a8862c7d857394e8add4cb90b4a2fc8b3a2aa4fa80',
    'process': '343ee00e2e596daffb5990bd9b077220eec0795734cff2fd1f320a0ca5304684',
}

@lru_cache(maxsize=16)
def compatible(engine_class):
    """Unknown or edited rule implementations always use full inference."""
    try:
        return all(signature(inspect.getsource(getattr(engine_class,k)))==v for k,v in KNOWN.items())
    except Exception:
        return False

def required(engine,persons,enabled):
    if not enabled:return True,'reference_profile'
    if not compatible(type(engine)):return True,'unverified_rule_version'
    # choose_cashier is a read-only function of persons and current active_id.
    # process() makes the identical choice before mutating any rule state.
    try:
        cashier=engine.choose_cashier(persons)
        if cashier is None or cashier['id'] is None:return True,'no_reliable_cashier_track'
        wrists=[cashier['joints'][k] for k in (9,10)]
        if any(w is None or len(w)!=2 or not all(math.isfinite(v) and v>0 for v in w) for w in wrists):
            return True,'missing_or_invalid_wrist'
        return False,'both_pose_wrists_available'
    except Exception:
        return True,'guard_error'
