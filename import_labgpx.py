import os, sys, time, urllib.parse, requests
BASE=os.environ['LABMAPA_API_URL'].rstrip('/')
KEY=os.environ['LABMAPA_KEY']
S=requests.Session(); S.headers.update({'X-LabMapa-Key':KEY,'User-Agent':'LabMapa authorized importer/3.0'})
def api(action, data=None):
    r=S.post(BASE+'?action='+action,data=data or {},timeout=35)
    r.raise_for_status()
    if 'application/json' not in r.headers.get('Content-Type',''):
        raise RuntimeError('API did not return JSON; check HTTPS and hosting protection')
    return r.json()
def fetch(url, data=None):
    r=requests.post(url,data=data,timeout=25) if data else requests.get(url,timeout=25)
    r.raise_for_status()
    if len(r.content)>4_000_000: raise RuntimeError('GPX too large')
    return r.text
def is_gpx(text):
    import re
    return bool(re.search(r'<gpx(?:\s|>)',text,re.I))
def get_gpx(id):
    url='https://labgpx.cz/down.php?id='+urllib.parse.quote(id)
    gpx=fetch(url)
    if is_gpx(gpx): return gpx
    response=fetch('https://labgpx.cz/lab_search.php',{'f':'makeGpx','fn':id,'country':'','sendexists':'sendexists'})
    if is_gpx(response): return response
    time.sleep(1)
    gpx=fetch(url)
    if not is_gpx(gpx): raise RuntimeError('GPX not returned')
    return gpx
def main():
    ids=api('queue').get('ids',[])
    print('Queued:',len(ids))
    errors=0
    for id in ids:
        try:
            gpx=get_gpx(id)
            result=api('upload',{'id':id,'gpx':gpx})
            print(id,result.get('action','OK'))
        except Exception as exc:
            errors+=1; print(id,type(exc).__name__,str(exc)[:180],file=sys.stderr)
            if errors>=2: raise RuntimeError('Stopped after 2 failures')
        time.sleep(2)
    if errors: sys.exit(1)
if __name__=='__main__': main()
