import argparse, collections, json, math
from shapely import Point, box
from shapely.ops import nearest_points
from geo_check import Geography, api as base_api
import requests

def api(action, data):
    try:
        return base_api(action, data)
    except requests.HTTPError as e:
        try:
            payload = e.response.json()
            print("API diagnostic:", payload.get("diagnostic", payload.get("error", "unknown")), flush=True)
        except (ValueError, AttributeError):
            print("API returned no JSON diagnostic", flush=True)
        raise

# Conservative coastal/boundary-gap heuristic; not independent geocoding.
def resolve(geo, lat, lon):
    lat, lon = float(lat), float(lon)
    if not (-85 < lat < 85 and -179.9 < lon < 179.9) or (lat == lon == 0):
        return None, 'invalid'
    exact = geo.lookup(lat, lon)
    if exact:
        return exact, 'polygon'
    p = Point(lon, lat)
    if len({geo.codes[i] for i in geo.tree.query(p, predicate='intersects')}) > 1:
        return None, 'overlap'
    scale = math.cos(math.radians(lat))
    dy = 3000 / 110000
    dx = dy / scale
    distances = {}
    for i in geo.tree.query(box(lon-dx, lat-dy, lon+dx, lat+dy)):
        q = nearest_points(p, geo.geoms[i])[1]
        d = math.hypot((q.x-lon)*111320*scale, (q.y-lat)*110574)
        c = geo.codes[i]
        distances[c] = min(d, distances.get(c, math.inf))
    ranked = sorted(distances.items(), key=lambda x:x[1])
    if ranked and ranked[0][1] <= 150 and all(d >= 2000 for _,d in ranked[1:]):
        return ranked[0][0], 'near_polygon'
    return None, 'uncertain'

def classify(geo,row):
    resolved = [resolve(geo,p['latitude'],p['longitude']) for p in row['points']]
    codes = [c for c,_ in resolved]
    counts = collections.Counter(c for c in codes if c)
    cross = len(counts)>1
    status, country = 'review', None
    if counts and None not in codes:
        winner,n = counts.most_common(1)[0]
        exact = sum(c==winner and reason=='polygon' for c,reason in resolved)
        # Require a strict majority of all stops independently inside winner polygon.
        if n*2>len(codes) and exact*2>len(codes):
            status,country = ('crossborder' if cross else 'matched'),winner
    return dict(status=status,country=country,points=codes,crossborder=cross), resolved

def main():
    p=argparse.ArgumentParser(); p.add_argument('--boundaries',required=True); p.add_argument('--limit',type=int,default=100); p.add_argument('--apply',action='store_true'); a=p.parse_args()
    if not 1<=a.limit<=500: p.error('invalid limit')
    geo=Geography(a.boundaries); rows=api('batch',dict(mode='review',limit=a.limit))['rows']; report=[]; counts=collections.Counter()
    for row in rows:
        result,details=classify(geo,row); counts[result['status']]+=1
        saved=False
        recorded=False
        if a.apply:
            accepted=api('save',dict(row=row,result=result))['saved']
            recorded=accepted and result['status']=='review'
            saved=accepted and result['status']!='review'
            counts['recorded' if recorded else 'saved' if saved else 'skipped']+=1
        report.append(dict(id=row['id'],original=row['country'],result=result,details=details,saved=saved,recorded=recorded))
        print(row['id'],result['status'],result['country'],'saved' if saved else 'recorded' if recorded else 'skipped' if a.apply else 'preview')
    with open('geo_review_report.json','w',encoding='utf8') as f: json.dump(report,f,ensure_ascii=False,indent=2)
    print(dict(counts),'processed:',len(rows))
if __name__=='__main__': main()
