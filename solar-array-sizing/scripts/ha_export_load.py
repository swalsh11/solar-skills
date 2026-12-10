#!/usr/bin/env python3
"""Export hourly energy stats from Home Assistant to CSV for pv_size.py --ha-csv.

  HA_URL=ws://homeassistant.local:8123 HA_TOKEN=<long-lived token> \
  ha_export_load.py --start 2026-01-01T00:00:00Z --load sensor.x_consumption --pv sensor.x_production -o ha_hourly.csv

Entities must be cumulative kWh (statistics 'change' per hour). Needs: pip install websockets.
Columns written: hour_utc, load, pv (pv optional). NOTE: 'load' must be GROSS consumption
(incl. what PV already supplied), not grid import, if you already have PV.
"""
import argparse, asyncio, csv, datetime as dt, json, os, websockets

async def main(a):
    url = os.environ.get("HA_URL", "ws://homeassistant.local:8123") + "/api/websocket"
    ids = {"load": a.load, **({"pv": a.pv} if a.pv else {})}
    async with websockets.connect(url, max_size=None) as w:
        await w.recv(); await w.send(json.dumps({"type": "auth", "access_token": os.environ["HA_TOKEN"]})); await w.recv()
        await w.send(json.dumps({"id": 1, "type": "recorder/statistics_during_period", "start_time": a.start,
                                 "statistic_ids": list(ids.values()), "period": "hour", "types": ["change"]}))
        r = json.loads(await w.recv())["result"]
    rows = {}
    for k, sid in ids.items():
        for p in r.get(sid, []):
            t = dt.datetime.fromtimestamp(p["start"] / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H:00Z")
            rows.setdefault(t, {})[k] = p.get("change")
    with open(a.o, "w", newline="") as f:
        wr = csv.writer(f); wr.writerow(["hour_utc", *ids])
        for t in sorted(rows): wr.writerow([t, *[rows[t].get(k) for k in ids]])
    print(len(rows), "hours ->", a.o)

p = argparse.ArgumentParser(); p.add_argument("--start", required=True); p.add_argument("--load", required=True)
p.add_argument("--pv"); p.add_argument("-o", default="ha_hourly.csv")
asyncio.run(main(p.parse_args()))
