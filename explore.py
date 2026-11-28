"""Connect to a BLE device, dump its GATT table, read readable chars, log every notification/indication.

Usage: explore.py <MAC> [seconds_to_listen]
"""
import asyncio
import sys
import time

from bleak import BleakClient, BleakScanner

ADDR = sys.argv[1]
LISTEN = float(sys.argv[2]) if len(sys.argv) > 2 else 60.0


async def main():
    print(f"waiting for {ADDR} to advertise...", flush=True)
    dev = await BleakScanner.find_device_by_address(ADDR, timeout=30)
    if dev is None:
        sys.exit("device not found")
    async with BleakClient(dev) as client:
        print("connected", flush=True)
        notify_chars = []
        for svc in client.services:
            print(f"[service] {svc.uuid} {svc.description}")
            for ch in svc.characteristics:
                line = f"  [char] {ch.uuid} handle={ch.handle} props={ch.properties} {ch.description}"
                if "read" in ch.properties:
                    try:
                        val = await client.read_gatt_char(ch)
                        line += f" value={val.hex()} ascii={val.decode('ascii', 'replace')!r}"
                    except Exception as e:
                        line += f" read_err={e}"
                print(line, flush=True)
                if "notify" in ch.properties or "indicate" in ch.properties:
                    notify_chars.append(ch)

        t0 = time.monotonic()

        def make_cb(uuid):
            def cb(_, data: bytearray):
                print(f"{time.monotonic() - t0:7.2f}s NOTIFY {uuid} {data.hex(' ')}", flush=True)
            return cb

        for ch in notify_chars:
            try:
                await client.start_notify(ch, make_cb(ch.uuid))
                print(f"subscribed {ch.uuid}", flush=True)
            except Exception as e:
                print(f"subscribe failed {ch.uuid}: {e}", flush=True)

        print(f"listening {LISTEN}s ...", flush=True)
        await asyncio.sleep(LISTEN)


asyncio.run(main())
