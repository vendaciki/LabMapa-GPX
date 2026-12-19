import os, json, time, secrets, hashlib, hmac, argparse, collections
import requests, shapefile
from shapely import Point, STRtree, make_valid
from shapely.geometry import shape
from shapely.ops import nearest_points
from math import cos, radians, hypot

class Geography:
    def __init__(self,path):
        self.geoms=[]; self.codes=[]
        with shapefile.Reader(path) as reader:
            for record in reader.iterShapeRecords():
                code=record.record['shapeGroup']
                if len(code)!=3 or not code.isalpha(): continue
                geom=shape(record.shape.__geo_interface__)
                if not geom.is_valid: geom=make_valid(geom)
                for part in getattr(geom,'geoms',[geom]):
                    if part.geom_type=='Polygon' and not part.is_empty:
                        self.geoms.append(part); self.codes.append(code)
        self.tree=STRtree(self.geoms)
    def lookup(self,lat,lon):
        lat,lon=float(lat),float(lon)
        if not (-90<=lat<=90 and -180<=lon<=180) or (lat==0 and lon==0): return None
        p=Point(lon,lat)
        hits={self.codes[i] for i in self.tree.query(p,predicate='intersects')}
        if len(hits)==1:return next(iter(hits))
        return None
    def classify(self,row):
        points=[self.lookup(p['latitude'],p['longitude']) for p in row['points']]
        counts=collections.Counter(c for c in points if c is not None)
        crossborder=len(counts)>1
        status,code='review',None
        if counts and None not in points:
            winner,n=counts.most_common(1)[0]
            if n*2>len(points):
                status,code=('crossborder' if crossborder else 'matched'),winner
        return dict(status=status,country=code,points=points,crossborder=crossborder)

def api(action,data):
    body=json.dumps(data,separators=(',',':'),ensure_ascii=False).encode(); ts=str(int(time.time())); nonce=secrets.token_hex(16)
    sig=hmac.new(os.environ['LABMAPA_KEY'].encode(),f'POST\n{action}\n{ts}\n{nonce}\n{hashlib.sha256(body).hexdigest()}'.encode(),hashlib.sha256).hexdigest()
    r=requests.post(os.environ['GEO_API_URL'],params={'action':action},data=body,headers={'Content-Type':'application/json','X-LabMapa-Time':ts,'X-LabMapa-Nonce':nonce,'X-LabMapa-Signature':sig},timeout=60);r.raise_for_status();return r.json()

def main():
    p=argparse.ArgumentParser();p.add_argument('--boundaries',required=True);p.add_argument('--limit',type=int,default=100);p.add_argument('--mode',choices=['pending','review'],default='pending');p.add_argument('--after',type=int,default=0);p.add_argument('--apply',action='store_true');a=p.parse_args()
    if not 1<=a.limit<=500: p.error('limit 1–500')
    geo=Geography(a.boundaries); rows=api('batch',dict(limit=a.limit,mode=a.mode,after=a.after))['rows']; counts=collections.Counter(); report=[]
    for row in rows:
        result=geo.classify(row); counts[result['status']]+=1
        saved=api('save',dict(row=row,result=result))['saved'] if a.apply else False
        report.append(dict(id=row['id'],original=row['country'],**result,saved=saved)); print(row['id'],result['status'],result['country'], 'saved' if saved else ('skipped' if a.apply else 'preview'))
    with open('geo_report.json','w',encoding='utf8') as f:json.dump(report,f,ensure_ascii=False,indent=2)
    print(dict(counts),'last ID:',rows[-1]['id'] if rows else a.after)
if __name__=='__main__':main()
