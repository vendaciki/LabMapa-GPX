import os, re, json, uuid, collections, urllib.parse
import requests
import xml.etree.ElementTree as ET

URL = "https://api.lab2gpx.gcutils.de/download"

data = {
    "version": 2,
    "locale": "en",
    "radius": 100,
    "coordinates": {
        "lat": 18.2208,
        "lon": -66.5901
    },
    "limit": 100,
    "cacheType": "Lab Cache",
    "linear": "default",
    "prefix": "LC",
    "stageSeparator": True,
    "customCodeTemplate": None,
    "userGuid": None,
    "completionStatuses": ["0", "1", "2"],
    "includeQuestion": False,
    "includeWaypointDescription": True,
    "includeCacheDescription": True,
    "excludeOwner": None,
    "excludeNames": None,
    "excludeUuids": None,
    "quirksL4Ctype": False,
    "outputFormat": "gpx"
}

def parse(content):
    groups = collections.defaultdict(list)
    totals = {}
    for w in ET.fromstring(content).findall('{*}wpt'):
        a = w.find('{https://lab2gpx.gcutils.de/ns/lab2gpx/1}adventureLab')
        if a is None: raise ValueError('Missing Lab2Gpx metadata')
        lab = str(uuid.UUID(a.findtext('{*}uuid')))
        total = int(a.findtext('{*}stagesTotal'))
        if lab in totals and totals[lab] != total: raise ValueError('Inconsistent total')
        totals[lab] = total
        order = int(re.fullmatch(r'S(\d+)\s+.+', w.findtext('{*}urlname')).group(1))
        stage = str(uuid.UUID(w.findtext('{*}wptExtension/{*}Guid')))
        groups[lab].append(dict(id=stage, order=order, title=w.findtext('{*}desc').strip(), lat=float(w.attrib['lat']), lon=float(w.attrib['lon'])))
    result = []
    for lab, points in groups.items():
        points.sort(key=lambda p:p['order'])
        if [p['order'] for p in points] != list(range(1,totals[lab]+1)) or len({p['id'] for p in points}) != len(points):
            print('Incomplete or duplicate, skipped:',lab); continue
        result.append(dict(id=lab,points=points))
    return result

def main():
    from import_labgpx import api
    print(api('ping'))
    r=requests.post(URL,json=data,timeout=180); r.raise_for_status()
    groups=parse(r.content)
    if not groups: raise RuntimeError('No complete labs')
    action=os.environ.get('LAB2GPX_MODE','preview')
    if action not in ('preview','fill'): raise ValueError('Invalid mode')
    counts=collections.Counter()
    for group in groups:
        result=api(action,{'payload':json.dumps(group,ensure_ascii=False)})
        if result.get('ok') is not True: raise RuntimeError('API failed')
        print(group['id'],result,flush=True); counts[result['status']]+=1
    print('Summary:',dict(counts))

if __name__=='__main__': main()
