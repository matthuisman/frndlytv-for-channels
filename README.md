# Frndly TV for Channels

https://www.matthuisman.nz/2021/11/frndly-tv-for-channels.html

## Guide-only server

`guide_only/` is a standalone server which provides only the TV listings, as XMLTV at `/epg.xml`. It needs no Frndly login and provides no playlist or video.

```bash
cd guide_only
docker compose up -d --build
```

The guide is then at `http://<docker-host-ip>:8184/epg.xml`. Optional settings are `HOST_PORT` (default 8184), `DAYS` (1-7, default 3) and `REFRESH_HOURS` (6-24, default 24).

It calls an undocumented Frndly endpoint without logging in, which could stop working at any time. Whether Frndly's terms allow this has not been checked. Listings only have titles and times, and channel names are derived from the channel map, so some are rough or only numbered.
