import os, time, urllib.parse, requests, hashlib, hmac, secrets, uuid
import xml.etree.ElementTree as ET
BASE=os.environ['LABMAPA_API_URL'].rstrip('/')
KEY=os.environ['LABMAPA_KEY']
class InvalidGPX(RuntimeError): pass
class ApiHTTPError(RuntimeError):
    def __init__(self,response):
        self.status=response.status_code
        super().__init__(f'API HTTP {self.status}')
def api(action,data=None):
    body=urllib.parse.urlencode(data or {}).encode('ascii')
    ts=str(int(time.time())); nonce=secrets.token_hex(16)
    msg='\n'.join(['POST',action,ts,nonce,hashlib.sha256(body).hexdigest()])
    sig=hmac.new(KEY.encode('utf-8'),msg.encode('ascii'),hashlib.sha256).hexdigest()
    r=requests.post(BASE+'?action='+action,data=body,headers={'Connection':'close','Content-Type':'application/x-www-form-urlencoded','X-LabMapa-Time':ts,'X-LabMapa-Nonce':nonce,'X-LabMapa-Signature':sig},timeout=35,allow_redirects=False)
    if r.status_code!=200: raise ApiHTTPError(r)
    return r.json()
def valid_gpx(text):
    try:
        root=ET.fromstring(text)
        return root.tag.split('}')[-1]=='gpx' and any(e.tag.split('}')[-1]=='wpt' for e in root.iter())
    except ET.ParseError: return False
def fetch(url,data=None):
    with requests.request('POST' if data is not None else 'GET',url,data=data,headers={'User-Agent':'LabMapa authorized importer/5.0'},timeout=30,stream=True,allow_redirects=False) as r:
        if r.status_code!=200: raise RuntimeError(f'LabGPX HTTP {r.status_code}; import zastaven')
        content=bytearray()
        for chunk in r.iter_content(65536):
            content.extend(chunk)
            if len(content)>4_000_000: raise RuntimeError('GPX exceeds size limit')
        return content.decode('utf-8-sig')
def import_one(lab_id,run):
    lab_id=str(uuid.UUID(lab_id)); print('Import:',lab_id,flush=True)
    url='https://labgpx.cz/down.php?id='+urllib.parse.quote(lab_id)
    gpx=fetch(url)
    if not valid_gpx(gpx):
        print('GPX neni pripraven; zadam o vytvoreni.',flush=True); time.sleep(2)
        response=fetch('https://labgpx.cz/lab_search.php',{'f':'makeGpx','fn':lab_id,'country':'','sendexists':'sendexists'})
        if valid_gpx(response): gpx=response
        else: time.sleep(3); gpx=fetch(url)
    if not valid_gpx(gpx): raise InvalidGPX('LabGPX nevratil platny GPX s waypointy')
    payload={'id':lab_id,'gpx':gpx,'run_id':run}
    try: result=api('upload',payload)
    except (requests.ConnectionError,requests.Timeout):
        time.sleep(30)
        ids=api('queue').get('ids')
        if not isinstance(ids,list) or lab_id not in ids: raise RuntimeError('Ulozeni nelze potvrdit; zastavuji bez opakovani')
        result=api('upload',payload)
    if result.get('ok') is not True: raise RuntimeError('API nepotvrdilo ulozeni')
    print('IMPORT OK:',result,flush=True)
def main():
    print(api('ping'),flush=True)
    run=api('start')['run_id']; done=set(); skipped=0; failed=False; message=''; current=None
    try:
        while len(done)<20:
            ids=api('queue').get('ids')
            if not isinstance(ids,list): raise RuntimeError('Neplatna odpoved fronty')
            if not ids: break
            pending=[i for i in dict.fromkeys(ids) if i not in done]
            if not pending: raise RuntimeError('Fronta se neposunula')
            for lab_id in pending[:20-len(done)]:
                if done: time.sleep(10)
                current=lab_id
                try:
                    import_one(lab_id,run)
                except InvalidGPX as exc:
                    api('error',{'run_id':run,'id':lab_id,'message':str(exc)})
                    skipped+=1
                    print('Preskoceno:',lab_id,flush=True)
                done.add(lab_id); current=None
                print(f'Zpracovano {len(done)}/20; chyby {skipped}',flush=True)
    except Exception as exc:
        failed=True; message=str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__
        if current:
            try: api('error',{'run_id':run,'id':current,'message':message})
            except Exception: print('Zapis chyby selhal',flush=True)
        raise
    finally:
        link=f"https://github.com/{os.getenv('GITHUB_REPOSITORY','')}/actions/runs/{os.getenv('GITHUB_RUN_ID','')}"
        try: print('Historie:',api('finish',{'run_id':run,'failed':int(failed),'message':message+' '+link}),flush=True)
        except Exception:
            if not failed: raise
            print('Ukonceni historie selhalo',flush=True)
if __name__=='__main__': main()
