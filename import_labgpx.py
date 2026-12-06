import os, sys, time, urllib.parse, requests
BASE=os.environ['LABMAPA_API_URL'].rstrip('/')
KEY=os.environ['LABMAPA_KEY']
import hashlib, hmac, secrets
S=requests.Session()
def api(action, data=None):
    body=urllib.parse.urlencode(data or {}).encode('ascii')
    ts=str(int(time.time())); nonce=secrets.token_hex(16)
    msg='\n'.join(['POST',action,ts,nonce,hashlib.sha256(body).hexdigest()])
    sig=hmac.new(KEY.encode('utf-8'),msg.encode('ascii'),hashlib.sha256).hexdigest()
    r=S.post(BASE+'?action='+action,data=body,headers={'Content-Type':'application/x-www-form-urlencoded','X-LabMapa-Time':ts,'X-LabMapa-Nonce':nonce,'X-LabMapa-Signature':sig},timeout=35,allow_redirects=False)
    if r.status_code != 200: raise RuntimeError(f'API HTTP {r.status_code}: {r.text[:500]}')
    return r.json()
if __name__=='__main__':
    print(api('ping'))
    ids = api('queue').get('ids', [])
    print(f'Pocet polozek ve zkusebni davce: {len(ids)}')
    if ids:
        print(f'Prvni cekajici ID: {ids[0]}')
    print('Databazovy test dokoncen. Zadna data nebyla zmenena.')
