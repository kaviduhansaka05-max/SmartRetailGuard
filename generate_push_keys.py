"""Generate one permanent VAPID key. Run only on the owner's computer."""
import base64
import re
from cryptography.hazmat.primitives.asymmetric import ec

def encode(b):return base64.urlsafe_b64encode(b).decode().rstrip('=')
if __name__=='__main__':
    email=input('Contact email for your SmartRetailGuard push service: ').strip()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email):raise SystemExit('Enter a valid contact email.')
    key=ec.generate_private_key(ec.SECP256R1())
    private=encode(key.private_numbers().private_value.to_bytes(32,'big'))
    print('\nCopy these TWO variables directly to Railway → service → Variables → Raw Editor.')
    print('Do not post the private key in chat, GitHub or screenshots. Keep the same key across deployments.\n')
    print('VAPID_PRIVATE_KEY='+private+'\nVAPID_SUBJECT=mailto:'+email)
