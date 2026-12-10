import os
import math
import json
import time
import collections
import hashlib
import hmac
import secrets
import urllib.parse
from pathlib import Path

import requests
import xml.etree.ElementTree as ET

from import_lab2gpx import URL, data, parse, country_lookup
from import_labgpx import api


BASE = os.environ['LABMAPA_API_URL']
STATE_URL = BASE.rsplit('/', 1)[0] + '/lab2gpx_world_api.php'
KEY = os.environ['LABMAPA_KEY']


def state_api(action, fields=None):

    body = urllib.parse.urlencode(fields or {}).encode('ascii')

    ts = str(int(time.time()))
    nonce = secrets.token_hex(16)

    msg = '\n'.join([
        'POST',
        action,
        ts,
        nonce,
        hashlib.sha256(body).hexdigest()
    ])

    sig = hmac.new(
        KEY.encode(),
        msg.encode(),
        hashlib.sha256
    ).hexdigest()

    r = requests.post(
        STATE_URL,
        params={'action': action},
        data=body,
        headers={
            'Content-Type': 'application/x-www-form-urlencoded',
            'X-LabMapa-Time': ts,
            'X-LabMapa-Nonce': nonce,
            'X-LabMapa-Signature': sig
        },
        timeout=35,
        allow_redirects=False
    )

    r.raise_for_status()

    result = r.json()

    if result.get('ok') is not True:
        raise RuntimeError(result)

    return result


def grid():

    for i in range(180):

        south = -90 + i
        north = south + 1

        c = math.cos(
            math.radians(
                min(abs(south), abs(north))
                if south * north >= 0 else 0
            )
        )

        n = max(
            1,
            math.ceil(360 * 111.32 * c / 85)
        )

        for j in range(n):

            yield [
                south,
                north,
                -180 + 360 * j / n,
                -180 + 360 * (j + 1) / n,
                0
            ]


def request_area(cell):

    s, n, w, e, depth = cell

    lat = (s + n) / 2
    lon = (w + e) / 2

    c = math.cos(
        math.radians(
            min(abs(s), abs(n))
            if s * n >= 0 else 0
        )
    )

    radius = max(
        1,
        math.ceil(
            112 * (
                (n - s) / 2 +
                c * (e - w) / 2
            )
        )
    )

    if radius > 100:
        raise RuntimeError('Radius exceeds API limit')

    print(
        f"Stahuji: lat={lat}, lon={lon}, radius={radius}",
        flush=True
    )

    payload = {
        **data,
        'radius': radius,
        'limit': 100,
        'coordinates': {
            'lat': lat,
            'lon': lon
        }
    }

    r = requests.post(
        URL,
        json=payload,
        timeout=(15, 180)
    )

    print(
        "HTTP status:",
        r.status_code,
        flush=True
    )

    if r.status_code != 200:

        print(
            "Odpoved Lab2Gpx:",
            r.text[:2000],
            flush=True
        )

        r.raise_for_status()

    root = ET.fromstring(r.content)

    if root.tag.split('}')[-1] != 'gpx':
        raise ValueError('Not GPX')

    ids = {
        a.findtext('{*}uuid')
        for a in root.findall(
            '{*}wpt/'
            '{https://lab2gpx.gcutils.de/ns/lab2gpx/1}'
            'adventureLab'
        )
    }

    groups = parse(r.content)

    if len(groups) != len(ids):
        raise ValueError('Incomplete GPX')

    return groups, len(ids), radius


def split(cell):

    s, n, w, e, d = cell

    m = (s + n) / 2
    k = (w + e) / 2

    return [
        [a, b, c, f, d + 1]
        for a, b in [(s, m), (m, n)]
        for c, f in [(w, k), (k, e)]
    ]


def main():

    mode = os.environ.get(
        'WORLD_MODE',
        'preview'
    )

    budget = int(
        os.environ.get('WORLD_BATCH', '3')
    )

    if mode not in ('preview', 'sync'):
        raise ValueError('Invalid mode')

    if not 1 <= budget <= 50:
        raise ValueError('Invalid batch size')

    print('Rezim:', mode, flush=True)
    print('Velikost davky:', budget, flush=True)

    print(api('ping'))

    row = state_api('world_get')

    state = row['state']
    rev = row['revision']

    cells = list(grid())

    lookup = country_lookup()

    print(
        'Base cells:', len(cells),
        'Cycle:', state['cycle'],
        'Cursor:', state['cursor'],
        flush=True
    )

    if state['finished']:

        if time.time() - state['finished'] < 7 * 86400:

            print('Waiting for next cycle')

            return

        state.update(
            cursor=0,
            stack=[],
            cycle=state['cycle'] + 1,
            finished=None,
            counts={},
            blocked=[]
        )

    report = []
    seen = set()

    start = time.monotonic()

    for _ in range(budget):

        if time.monotonic() - start > 600:
            break

        if (
            not state['stack']
            and state['cursor'] >= len(cells)
        ):

            state['finished'] = (
                int(time.time())
                if not state['blocked']
                else None
            )

            if state['finished']:

                print('Cycle complete')

            else:

                print(
                    'Blocked cells require review:',
                    state['blocked']
                )

            break

        from_stack = bool(state['stack'])

        if from_stack:

            cell = state['stack'][-1]

        else:

            cell = cells[state['cursor']]

        groups, count, radius = request_area(cell)

        print(
            'Cell:', cell,
            'Radius:', radius,
            'Labs:', count,
            flush=True
        )

        saturated = count >= 100

        counts = collections.Counter(
            state['counts']
        )

        for group in groups:

            if group['id'] in seen:
                continue

            countries = {
                lookup(p['lat'], p['lon'])
                for p in group['points']
            }

            group['country'] = (
                next(iter(countries))
                if len(countries) == 1
                else None
            )

            result = api(
                mode,
                {
                    'payload': json.dumps(
                        group,
                        ensure_ascii=False
                    )
                }
            )

            if result.get('ok') is not True:
                raise RuntimeError(result)

            seen.add(group['id'])

            counts[result['status']] += 1

            report.append({
                'id': group['id'],
                'title': group['title'],
                **result
            })

            print(
                result['status'],
                group['title'],
                flush=True
            )

            Path('world-report.json').write_text(
                json.dumps(
                    report,
                    ensure_ascii=False,
                    indent=2
                ),
                encoding='utf-8'
            )

            time.sleep(0.5)

        if from_stack:

            state['stack'].pop()

        else:

            state['cursor'] += 1

        if saturated:

            if radius <= 1 or cell[-1] >= 10:

                state['blocked'].append(cell)

            else:

                state['stack'].extend(
                    reversed(split(cell))
                )

        state['counts'] = dict(counts)

        if (
            not state['stack']
            and state['cursor'] == len(cells)
            and not state['blocked']
        ):

            state['finished'] = int(time.time())

        if mode == 'sync':

            rev = state_api(
                'world_save',
                {
                    'revision': rev,
                    'payload': json.dumps(
                        state,
                        separators=(',', ':')
                    )
                }
            )['revision']

        print(
            'Progress:',
            state['cursor'],
            '/',
            len(cells),
            'Pending subdivisions:',
            len(state['stack']),
            'Counts:',
            state['counts'],
            flush=True
        )

        time.sleep(2)

    if mode == 'preview':

        print('Preview: no checkpoint saved')

    else:

        print('Checkpoint saved after each completed cell')


if __name__ == '__main__':

    main()
