import os
import re
import json
import uuid
import time
import collections
import requests

from import_labgpx import api

SOURCE = "https://labgpx.cz/Keskomapa/GeoGet/vars.js"

MODE = os.environ.get("KESKOMAPA_MODE", "preview")

BATCH_SIZE = 50
MAX_BYTES = 20_000_000


def download_catalog():

    with requests.get(
        SOURCE,
        timeout=(15, 120),
        stream=True
    ) as response:

        response.raise_for_status()

        content = bytearray()

        for chunk in response.iter_content(65536):
            content.extend(chunk)

            if len(content) > MAX_BYTES:
                raise RuntimeError("Katalog je prilis velky")

    return content.decode("utf-8-sig")


def parse_catalog(text):

    pattern = re.compile(
        r'wp\["([0-9a-fA-F-]{36})"\]\s*=\s*\{(.*?)\};',
        re.DOTALL
    )

    records = {}

    for lab_id, body in pattern.findall(text):

        lab_id = str(uuid.UUID(lab_id))

        status = re.search(
            r'\bstatus\s*:\s*"([^"]*)"',
            body
        )

        source_id = re.search(
            r'\blabId\s*:\s*"([^"]*)"',
            body
        )

        if not status or not source_id:
            raise RuntimeError("Neuplny zaznam katalogu")

        if str(uuid.UUID(source_id.group(1))) != lab_id:
            raise RuntimeError("Neshoda UUID")

        value = status.group(1)

        if lab_id in records and records[lab_id] != value:
            raise RuntimeError("Rozpor ve stavech katalogu")

        records[lab_id] = value

    if len(records) < 8000:
        raise RuntimeError(
            "Podezrele maly katalog - archivace zastavena"
        )

    return records


def main():

    if MODE not in ("preview", "sync"):
        raise RuntimeError("Neplatny rezim")

    print("Rezim:", MODE)

    ping = api("ping")

    if ping.get("ok") is not True:
        raise RuntimeError("HMAC verification failed")

    print(ping)

    text = download_catalog()
    records = parse_catalog(text)

    statuses = collections.Counter(records.values())

    print("Celkem labek:", len(records))
    print("Stavy:", dict(statuses))

    archived = sorted(
        lab_id
        for lab_id, status in records.items()
        if status == "X"
    )

    print("Archivovane ve zdroji:", len(archived))

    if len(archived) > 1500:
        raise RuntimeError(
            "Neobvykle vysoky pocet archivovanych - "
            "nutna rucni kontrola"
        )

    totals = collections.Counter()

    for start in range(0, len(archived), BATCH_SIZE):

        batch = archived[start:start + BATCH_SIZE]

        result = api(
            MODE,
            {
                "payload": json.dumps(batch)
            }
        )

        if result.get("ok") is not True:
            raise RuntimeError("API nepotvrdilo zpracovani")

        counts = result.get("counts", {})

        if sum(counts.values()) != len(batch):
            raise RuntimeError("Nesouhlasi pocet zaznamu")

        totals.update(counts)

        for detail in result.get("details", []):
            print(
                detail["status"],
                detail["title"],
                detail["id"],
                flush=True
            )

        print(
            f"Zpracovano: "
            f"{start + len(batch)}/{len(archived)}",
            flush=True
        )

        time.sleep(1)

    print("Summary:", dict(totals))
    print("HOTOVO")


if __name__ == "__main__":
    main()
