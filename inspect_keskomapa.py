import re
import collections
import json
from pathlib import Path

text = Path("vars.js").read_text(encoding="utf-8-sig")

pattern = re.compile(
    r'wp\["([0-9a-fA-F-]{36})"\]\s*=\s*\{(.*?)\};',
    re.DOTALL
)

counts = collections.Counter()
records = {}

for lab_id, body in pattern.findall(text):
    status = re.search(r'\bstatus\s*:\s*"([^"]*)"', body)
    lat = re.search(r'\blat\s*:\s*"([^"]*)"', body)
    lon = re.search(r'\blon\s*:\s*"([^"]*)"', body)

    if not all((status, lat, lon)):
        continue

    records[lab_id] = {
        "id": lab_id,
        "status": status.group(1),
        "lat": float(lat.group(1)),
        "lon": float(lon.group(1))
    }

if not records:
    raise RuntimeError("Katalog je prazdny nebo neznamy.")

for record in records.values():
    counts[record["status"]] += 1

print("Celkem labek:", len(records))
print("Stavy:", dict(counts))

print("Latitude MIN:", min(r["lat"] for r in records.values()))
print("Latitude MAX:", max(r["lat"] for r in records.values()))
print("Longitude MIN:", min(r["lon"] for r in records.values()))
print("Longitude MAX:", max(r["lon"] for r in records.values()))

Path("keskomapa_status.json").write_text(
    json.dumps(list(records.values()), ensure_ascii=False),
    encoding="utf-8"
)

print("JSON uspesne vytvoren.")
