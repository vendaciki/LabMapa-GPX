import argparse, collections, json, math, os, time
import requests, pycountry
from geo_check import api, Geography, territory, result_for

class Reverse:
    def __init__(self):
        self.key=os.environ['GEOAPIFY_KEY']; self.session=requests.Session(); self.calls=0; self.cache={}
        if not self.key: raise RuntimeError('Missing GEOAPIFY_KEY')
    def lookup(self, lat, lon):
        try: lat,lon=float(lat),float(lon)
        except (TypeError, ValueError): return None
        if not (-90<=lat<=90 and -180<=lon<=180) or (lat==lon==0): return None
        key=(lat,lon)
        if key in self.cache: return self.cache[key]
        if self.calls>=600: raise RuntimeError('Run request budget exhausted; rerun later')
        self.calls+=1; time.sleep(.25)
        try:
            r=self.session.get('https://api.geoapify.com/v1/geocode/reverse',params=dict(lat=lat,lon=lon,limit=1,format='json',apiKey=self.key),timeout=30)
        except requests.RequestException:
            raise RuntimeError('Geoapify connection failed') from None
        if r.status_code!=200: raise RuntimeError(f'Geoapify HTTP {r.status_code}; no attempt recorded for current lab')
        results=r.json()['results']; code=None
        if results:
            x=results[0]; iso=pycountry.countries.get(alpha_2=str(x.get('country_code','')).upper())
            # Require a nearby address, not a remote city/country centroid.
            if iso and x.get('result_type') in ('building','amenity','street') and isinstance(x.get('distance'),(int,float)) and 0<=x['distance']<=250:
                code=territory(iso.alpha_3,lat,lon)
        self.cache[key]=code; return code

def classify(row,geo,reverse):
    def resolve(p):
        exact=geo.lookup(p['latitude'],p['longitude'])
        found=reverse.lookup(p['latitude'],p['longitude']) if not exact else None
        return exact or found, dict(polygon=exact,reverse=found)
    main, main_detail=resolve(row)
    resolved=[resolve(p) for p in row['points']]
    return result_for(main,[c for c,_ in resolved]),dict(main=main_detail,stops=[d for _,d in resolved])

def main():
    p=argparse.ArgumentParser(); p.add_argument('--boundaries',required=True); p.add_argument('--limit',type=int,default=100); p.add_argument('--apply',action='store_true'); a=p.parse_args()
    if not 1<=a.limit<=100: p.error('limit 1–100')
    reverse=Reverse(); geo=Geography(a.boundaries); rows=api('batch',dict(mode='review',limit=a.limit,after=0))['rows']; report=[]; counts=collections.Counter()
    try:
        for row in rows:
            result,details=classify(row,geo,reverse); counts[result['status']]+=1
            saved=api('save',dict(row=row,result=result))['saved'] if a.apply else False
            counts['recorded']+=int(saved); report.append(dict(id=row['id'],result=result,details=details,recorded=saved)); print(row['id'],result['status'],result['country'],'recorded' if saved else 'preview' if not a.apply else 'skipped',flush=True)
    finally:
        with open('geo_reverse_report.json','w') as f: json.dump(report,f,indent=2)
        print(dict(counts),'requests:',reverse.calls,flush=True)
if __name__=='__main__': main()
