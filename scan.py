"""Scan BLE devices and print name, address, RSSI, manufacturer data and service data."""
import asyncio
import sys

from bleak import BleakScanner

DURATION = float(sys.argv[1]) if len(sys.argv) > 1 else 15.0


async def main():
    seen = {}

    def cb(dev, adv):
        key = (dev.address, bytes().join(adv.manufacturer_data.get(k, b"") for k in adv.manufacturer_data),
               tuple(sorted((k, bytes(v)) for k, v in adv.service_data.items())))
        if key in seen:
            return
        seen[key] = True
        md = {f"0x{k:04x}": v.hex() for k, v in adv.manufacturer_data.items()}
        sd = {k: v.hex() for k, v in adv.service_data.items()}
        print(f"{dev.address} rssi={adv.rssi} name={adv.local_name!r} uuids={adv.service_uuids} mfr={md} svc={sd}",
              flush=True)

    async with BleakScanner(cb):
        await asyncio.sleep(DURATION)


asyncio.run(main())
