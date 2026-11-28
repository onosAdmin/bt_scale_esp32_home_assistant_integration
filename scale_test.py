"""Test reader for Foryond / ActiveEra BF-06 style BLE scale (service FFB0, write FFB1, notify FFB2).

Protocol based on openScale ActiveEraBF06Handler.kt (GPL-3.0).
All packets are 20 bytes, byte 0 = 0xAC, byte 1 = 0x27, packet type at byte 18.

Usage: scale_test.py <MAC> [seconds] [--height 175] [--age 40] [--sex m|f] [--weight 75]
"""
import argparse
import asyncio
import math
import time

from bleak import BleakClient, BleakScanner

CHR_WRITE = "0000ffb1-0000-1000-8000-00805f9b34fb"
CHR_NOTIFY = "0000ffb2-0000-1000-8000-00805f9b34fb"

ap = argparse.ArgumentParser()
ap.add_argument("mac")
ap.add_argument("seconds", type=float, nargs="?", default=90)
ap.add_argument("--height", type=int, default=175)
ap.add_argument("--age", type=int, default=40)
ap.add_argument("--sex", choices="mf", default="m")
ap.add_argument("--weight", type=float, default=75.0)
ap.add_argument("--unit", type=int, default=0, help="0=kg 1=lb 2=st")
args = ap.parse_args()


def config_packet() -> bytes:
    p = bytearray(20)
    p[0], p[1] = 0xAC, 0x27
    p[2:6] = int(time.time()).to_bytes(4, "big")
    p[6] = 0x04
    p[7] = args.unit
    p[8] = 0x01  # scale user id
    p[9] = args.height
    w = max(0, min(0xFFFF, math.ceil(args.weight * 100)))
    p[10:12] = w.to_bytes(2, "big")
    p[12] = args.age
    p[13] = 0x01 if args.sex == "m" else 0x02
    p[14:16] = w.to_bytes(2, "big")  # target weight = current
    p[16], p[17], p[18] = 0x03, 0x00, 0xD0
    p[19] = sum(p[2:17]) & 0xFF
    return bytes(p)


state = {"stable_kg": None}
t0 = time.monotonic()


def u16(b, i):
    return int.from_bytes(b[i:i + 2], "big")


def u24(b, i):
    return int.from_bytes(b[i:i + 3], "big")


def decode(p: bytes) -> str:
    if len(p) != 20 or p[0] != 0xAC:
        return "?? unknown frame"
    t = p[18]
    if t == 0xD5:
        flags = p[2]
        kg = (u24(p, 3) & 0x3FFFF) / 1000
        stable = bool(flags & 0x80)
        if stable:
            state["stable_kg"] = kg
        return f"WEIGHT {kg:.3f} kg stable={stable} hr_support={bool(flags & 0x02)} ph_support={bool(flags & 0x04)}"
    if t == 0xD6:
        if p[2] != 1:
            return f"IMPEDANCE (state={p[2]}, ignored)"
        raw = u16(p, 4)
        imp = raw
        if raw >= 1500 and state["stable_kg"]:
            imp = (((raw - 1000.0) + ((state["stable_kg"] * 10.0) * -0.4)) / 0.6) / 10.0
        return f"IMPEDANCE raw={raw} corrected={imp:.1f} ohm algo=0x{p[17]:02x}"
    if t == 0xD7:
        return f"HEART RATE {p[3]} bpm"
    if t == 0xD0:
        left = u16(p, 3) / 100
        lp = u16(p, 5) / 10
        return f"BALANCE final={p[2] == 1} left={left:.2f} kg left%={lp:.1f} right%={100 - lp:.1f}"
    if t == 0xD8:
        ts = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(u24(p, 3)))
        return (f"HISTORY ts_raw={u24(p, 3)} ({ts}) weight={(u24(p, 8) & 0x3FFFF) / 1000:.3f} kg "
                f"left={u16(p, 11) / 100:.2f} kg hr={p[13]} adc={u16(p, 15)}")
    return f"type 0x{t:02x} (unknown)"


def on_notify(_, data: bytearray):
    b = bytes(data)
    print(f"{time.monotonic() - t0:7.2f}s {b.hex(' ')}  ->  {decode(b)}", flush=True)


async def main():
    print(f"waiting for {args.mac}...", flush=True)
    dev = await BleakScanner.find_device_by_address(args.mac, timeout=60)
    if dev is None:
        raise SystemExit("device not found (step on scale to wake it)")
    async with BleakClient(dev) as client:
        print("connected", flush=True)
        await client.start_notify(CHR_NOTIFY, on_notify)
        pkt = config_packet()
        print(f"write config {pkt.hex(' ')}", flush=True)
        await client.write_gatt_char(CHR_WRITE, pkt, response=True)
        print(f"listening {args.seconds}s - stay on scale barefoot", flush=True)
        await asyncio.sleep(args.seconds)


asyncio.run(main())
