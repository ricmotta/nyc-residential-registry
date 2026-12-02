# Recorded 2020 NTA response

`scope.geojson` is the body Socrata returned on 2026-12-02 for the collector's request:

    GET https://data.cityofnewyork.us/resource/9nt8-h7nd.geojson
        ?$where=nta2020 in ('MN0701', 'MN0702', 'MN0703', 'QN0201')
        &$order=nta2020&$limit=1000

`scope.headers.json` holds the response headers the fake server replays (Content-Type,
ETag, Last-Modified). Tests never call the real API (ADR 0007).
