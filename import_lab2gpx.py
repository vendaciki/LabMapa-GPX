import os, re, json, uuid, collections, urllib.parse, time, math
from pathlib import Path
import shapefile
from shapely.geometry import shape, Point
from shapely.strtree import STRtree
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

def country_lookup():
    reader = shapefile.Reader(str(Path(__file__).with_name('ne_10m_admin_0_countries.zip')))
    rows = list(reader.iterShapeRecords())
    geometries = [shape(row.shape.__geo_interface__) for row in rows]
    names = [row.record['ADMIN'] for row in rows]
    aliases = {'United States of America':'United States', 'Czechia':'Czech Republic'}
    tree = STRtree(geometries)
    def lookup(lat, lon):
        matches = {aliases.get(names[i], names[i]) for i in tree.query(Point(lon, lat), predicate='covered_by')}
        return next(iter(matches)) if len(matches)==1 else None
    return lookup

def parse(content):
    groups = collections.defaultdict(list)
    totals = {}
    metadata = {}
    for w in ET.fromstring(content).findall('{*}wpt'):
        a = w.find('{https://lab2gpx.gcutils.de/ns/lab2gpx/1}adventureLab')
        if a is None: raise ValueError('Missing Lab2Gpx metadata')
        lab = str(uuid.UUID(a.findtext('{*}uuid')))
        total = int(a.findtext('{*}stagesTotal'))
        if lab in totals and totals[lab] != total: raise ValueError('Inconsistent total')
        totals[lab] = total
        match = re.fullmatch(r'S(\d+)\s+(.+)', w.findtext('{*}urlname'))
        order = int(match.group(1))
        info = (match.group(2).strip(), w.findtext('{*}url'))
        if lab in metadata and metadata[lab] != info: raise ValueError('Inconsistent lab metadata')
        metadata[lab] = info
        stage = str(uuid.UUID(w.findtext('{*}wptExtension/{*}Guid')))
        groups[lab].append(dict(id=stage, order=order, title=w.findtext('{*}desc').strip(), lat=float(w.attrib['lat']), lon=float(w.attrib['lon'])))
    result = []
    for lab, points in groups.items():
        points.sort(key=lambda p:p['order'])
        if [p['order'] for p in points] != list(range(1,totals[lab]+1)) or len({p['id'] for p in points}) != len(points):
            print('Incomplete or duplicate, skipped:',lab); continue
        result.append(dict(id=lab,points=points,title=metadata[lab][0],url=metadata[lab][1]))
    return result

def main():
    from import_labgpx import api
    action=os.environ.get('LAB2GPX_MODE','preview')
    if action not in ('preview','fill','new','sync'): raise ValueError('Invalid mode')
    lat=float(os.environ.get('LAB2GPX_LAT','49.1951')); lon=float(os.environ.get('LAB2GPX_LON','16.6068'))
    radius=int(os.environ.get('LAB2GPX_RADIUS','20')); limit=int(os.environ.get('LAB2GPX_LIMIT','100'))
    if not (-90<=lat<=90 and -180<=lon<=180 and 1<=radius<=100 and 1<=limit<=100): raise ValueError('Invalid area or limit')
    data.update(radius=radius,limit=limit,coordinates={'lat':lat,'lon':lon})
    print(api('ping'))
    r=requests.post(URL,json=data,timeout=180); r.raise_for_status()
    groups=parse(r.content)
    lookup=country_lookup()
    counts=collections.Counter(); report=[]
    for group in groups:
        countries={lookup(p['lat'],p['lon']) for p in group['points']}
        group['country']=next(iter(countries)) if len(countries)==1 else None
        result=api(action,{'payload':json.dumps(group,ensure_ascii=False)})
        if result.get('ok') is not True: raise RuntimeError('API failed')
        print(group['title'],group['id'],result,flush=True); counts[result['status']]+=1
        report.append({'id':group['id'],'title':group['title'],**result})
        Path('lab2gpx-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        time.sleep(0.5)
    print('Summary:',dict(counts))

if __name__=='__main__': main()
