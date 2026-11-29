#!/usr/bin/env python3
"""Serve the Frndly TV guide as XMLTV, without logging in.

Needs only requests. Uses an undocumented endpoint which could start
requiring a login at any time.
"""
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.etree import ElementTree as ET

import requests

MAP_URL = 'https://i.mjh.nz/frndly_tv/app.json'
GUIDE_URL = 'https://frndlytv-tvguideapi.revlet.net/service/api/v1/static/tvguide'
HEADERS = {
    'user-agent': 'okhttp/3.12.5',
    'box-id': 'SHIELD30X8X4X0',
    'tenant-code': 'frndlytv',
}
TIMEOUT = 30
RETRY_SECS = 60 * 60
# control characters which would make the XML invalid
BAD_XML = re.compile('[\x00-\x08\x0b\x0c\x0e-\x1f]')

# names which don't come out right when derived from the slug
NAMES = {
    'a_e': 'A&E',
    'aspiretv': 'AspireTV',
    'byutv': 'BYUtv',
    'cleo_tv': 'Cleo TV',
    'fetv': 'FETV',
    'frndlyyulelog': 'Frndly Yule Log',
    'fyi': 'FYI',
    'heroes___icons': 'Heroes & Icons',
    'insp': 'INSP',
    'lmn': 'LMN',
    'me_tv': 'MeTV',
    'me_tv_plus': 'MeTV Plus',
    'metv_toons': 'MeTV Toons',
    'qvc': 'QVC',
    'start_tv': 'Start TV',
    'story_tv': 'Story TV',
    'thegrio': 'TheGrio',
    'up_tv': 'UP TV',
}


def env_int(name, default, low, high):
    return min(high, max(low, int(os.getenv(name) or default)))


PORT = env_int('PORT', 8080, 1, 65535)
DAYS = env_int('DAYS', 3, 1, 7)
REFRESH_SECS = env_int('REFRESH_HOURS', 24, 6, 24) * 60 * 60
CACHE_FILE = os.getenv('CACHE_FILE', 'epg.xml')

epg = None  # latest good XMLTV document, as bytes


def get_json(url, **kwargs):
    # the guide endpoint answered urllib with a 405, so use requests
    return requests.get(url, timeout=TIMEOUT, **kwargs).json()


def channel_name(channel_id, data):
    """The channel map has no display names, so derive one from the slug."""
    slug = data.get('slug') or ''
    if slug in NAMES:
        return NAMES[slug]
    words = slug.replace('_', ' ').split()
    return ' '.join(w.capitalize() for w in words) or 'Frndly {}'.format(channel_id)


def xmltv_time(millis):
    return time.strftime('%Y%m%d%H%M%S +0000', time.gmtime(int(millis) // 1000))


def build_epg():
    channels = get_json(MAP_URL)
    programmes = {}  # (channel id, start) -> (stop, title); removes overlap between days
    now = int(time.time())

    for day in range(DAYS):
        start = now + day * 86400
        params = {
            'channel_ids': ','.join(channels),
            'page': 0,
            'start_time': start * 1000,
            'end_time': (start + 86400) * 1000,
        }
        data = get_json(GUIDE_URL, params=params, headers=HEADERS)
        if 'response' not in data:
            raise Exception('Guide request failed: {}'.format(data.get('error', data)))

        for row in data['response']['data']:
            for program in row['programs']:
                display = program['display']
                markers = display['markers']
                key = (str(row['channelId']), int(markers['startTime']['value']))
                programmes[key] = (int(markers['endTime']['value']), BAD_XML.sub('', display['title']))

        time.sleep(1)

    if not programmes:
        raise Exception('Guide returned no programmes')

    tv = ET.Element('tv', {'generator-info-name': 'frndly-guide'})
    ids = sorted({key[0] for key in programmes}, key=int)
    for channel_id in ids:
        channel = ET.SubElement(tv, 'channel', id='frndly-{}'.format(channel_id))
        ET.SubElement(channel, 'display-name').text = channel_name(channel_id, channels.get(channel_id) or {})

    for (channel_id, start), (stop, title) in sorted(programmes.items(), key=lambda x: (int(x[0][0]), x[0][1])):
        programme = ET.SubElement(tv, 'programme', channel='frndly-{}'.format(channel_id),
                                  start=xmltv_time(start), stop=xmltv_time(stop))
        ET.SubElement(programme, 'title').text = title

    print('Built guide: {} channels, {} programmes'.format(len(ids), len(programmes)), flush=True)
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(tv, encoding='utf-8')


def refresh_loop():
    global epg
    wait = 0

    # reuse a saved guide so restarts don't fetch it again
    try:
        age = time.time() - os.path.getmtime(CACHE_FILE)
        with open(CACHE_FILE, 'rb') as f:
            epg = f.read()
        wait = max(0, REFRESH_SECS - age)
        print('Loaded saved guide', flush=True)
    except OSError:
        pass

    while True:
        time.sleep(wait)
        try:
            epg = build_epg()
            wait = REFRESH_SECS
        except Exception as e:
            print('Refresh failed, will retry in an hour: {}'.format(e), flush=True)
            wait = RETRY_SECS
            continue

        try:
            with open(CACHE_FILE + '.tmp', 'wb') as f:
                f.write(epg)
            os.replace(CACHE_FILE + '.tmp', CACHE_FILE)
        except OSError as e:
            print('Failed to save guide: {}'.format(e), flush=True)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.split('?')[0] != '/epg.xml':
            self.send_error(404)
        elif epg is None:
            self.send_error(503, 'Guide not available yet, check the logs')
        else:
            body = epg
            self.send_response(200)
            self.send_header('content-type', 'application/xml; charset=utf-8')
            self.send_header('content-length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)


if __name__ == '__main__':
    threading.Thread(target=refresh_loop, daemon=True).start()
    print('Serving /epg.xml on port {}'.format(PORT), flush=True)
    ThreadingHTTPServer(('0.0.0.0', PORT), Handler).serve_forever()
