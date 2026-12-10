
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

print("Stahuji Adventure Labs - Puerto Rico")

response = requests.post(
    URL,
    json=data,
    timeout=180
)

print("HTTP status:", response.status_code)

response.raise_for_status()

root = ET.fromstring(response.content)

if root.tag.split("}")[-1] != "gpx":
    raise ValueError("Odpoved neni platny GPX")

with open("puerto_rico.gpx", "wb") as f:
    f.write(response.content)

print("GPX uspesne stazeno.")
print("Velikost:", len(response.content), "B")

waypoints = root.findall(".//{*}wpt")

labs = []
stages = []

for wpt in waypoints:
    typ = wpt.findtext("{*}type", "")
    name = wpt.findtext("{*}desc", "")

    if typ.startswith("Geocache|"):
        labs.append(wpt)
        print("LAB:", name)

    elif typ.startswith("Waypoint|"):
        stages.append(wpt)

print("-------------------------")
print("Labky:", len(labs))
print("Stanoviste:", len(stages))
print("Celkem bodu:", len(waypoints))
print("-------------------------")
