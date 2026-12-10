import re
import collections
import json
import uuid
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

    try:
        lab_id = str(uuid.UUID(lab_id))
        latitude = float(lat.group(1))
        longitude = float(lon.group(1))
    except ValueError:
        continue

    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        continue

    records[lab_id] = {
        "id": lab_id,
        "status": status.group(1),
        "lat": latitude,
        "lon": longitude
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

# Ulozeni kompletniho katalogu

Path("keskomapa_status.json").write_text(
    json.dumps(
        list(records.values()),
        ensure_ascii=False,
        indent=2
    ),
    encoding="utf-8"
)

print("JSON uspesne vytvoren.")

# Vyber archivovanych labek

archived = [
    r["id"]
    for r in records.values()
    if r["status"] == "X"
]

print("Archivovane labky:", len(archived))

# Vytvoreni kontrolniho SQL

if archived:

    ids = ",\n".join(
        f"'{lab_id}'"
        for lab_id in archived
    )

    sql = f"""
SELECT
    a.id,
    a.external_id,
    a.title,
    a.country,
    a.is_active
FROM adventures a
LEFT JOIN archived_adventures aa
    ON aa.external_id = a.external_id
WHERE a.external_id IN (
{ids}
)
AND aa.id IS NULL
ORDER BY a.country, a.title;
"""

else:

    sql = """
SELECT 'Zadne archivovane labky' AS vysledek;
"""

Path("archive_preview.sql").write_text(
    sql.strip() + "\n",
    encoding="utf-8"
)

print("SQL pro kontrolu vytvoreno.")
print("HOTOVO")
