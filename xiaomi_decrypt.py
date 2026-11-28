"""Decrypt Xiaomi MiBeacon v4/v5 (service data FE95) from the Xiaomi Smart Scale S200.

Usage:
  xiaomi_decrypt.py <MAC> <bindkey> <hex packet> [...]   decrypt captured FE95 service data
  xiaomi_decrypt.py <MAC> <bindkey> --live [sec]         scan and decrypt live (step on the scale)

AES-CCM, tag 4 bytes, AAD 0x11,
nonce = reversed MAC (6) + product id (2) + frame counter (1) + extended counter (3).
"""
import asyncio
import sys

from cryptography.hazmat.primitives.ciphers.aead import AESCCM

MAC = ""  # set from the command line
FE95 = "0000fe95-0000-1000-8000-00805f9b34fb"


def decrypt(data: bytes, key: bytes, mac: str) -> bytes | None:
    fc = int.from_bytes(data[0:2], "little")
    if not fc & 0x08:
        return None  # not encrypted
    i = 5
    if fc & 0x10:
        i += 6  # MAC included
    if fc & 0x20:
        i += 1  # capability included
    mac_rev = bytes.fromhex(mac.replace(":", ""))[::-1]
    nonce = mac_rev + data[2:4] + data[4:5] + data[-7:-4]
    ct = data[i:-7] + data[-4:]  # ciphertext + 4-byte tag
    return AESCCM(key, tag_length=4).decrypt(nonce, ct, b"\x11")


def describe(plain: bytes) -> str:
    out = []
    i = 0
    while i + 3 <= len(plain):
        oid = int.from_bytes(plain[i:i + 2], "little")
        ln = plain[i + 2]
        val = plain[i + 3:i + 3 + ln]
        line = f"object 0x{oid:04X} len={ln} data={val.hex(' ')}"
        if oid == 0x4E16 and ln == 9:
            # S200 measurement: profile id, weight*100 LE, unknown u16 (impedance?), unix time LE
            import time as _t
            ts = int.from_bytes(val[5:9], "little")
            out.append(f"{line}\n    profile={val[0]} weight={int.from_bytes(val[1:3], 'little') / 100:.2f} kg "
                       f"unknown_u16={int.from_bytes(val[3:5], 'little')} "
                       f"time={_t.strftime('%Y-%m-%d %H:%M:%S', _t.localtime(ts))}")
            i += 3 + ln
            continue
        # weight guesses: little-endian 16/24-bit values / 100 at each offset
        guesses = []
        for off in range(len(val) - 1):
            v16 = int.from_bytes(val[off:off + 2], "little")
            if 1000 <= v16 <= 20000:
                guesses.append(f"u16@{off}={v16 / 100:.2f}")
        if guesses:
            line += "  weight? " + " ".join(guesses)
        out.append(line)
        i += 3 + ln
    return "\n    ".join(out) if out else f"raw {plain.hex(' ')}"


def show(hexdata: str, key: bytes):
    data = bytes.fromhex(hexdata)
    try:
        plain = decrypt(data, key, MAC)
    except Exception as e:  # wrong key -> InvalidTag
        print(f"cnt={data[4]:3d} DECRYPT FAILED ({type(e).__name__}) - wrong bindkey?")
        return
    if plain is None:
        print(f"cnt={data[4]:3d} plain beacon (no data)")
        return
    print(f"cnt={data[4]:3d} plain={plain.hex(' ')}\n    {describe(plain)}", flush=True)


async def live(key: bytes, seconds: float):
    from bleak import BleakScanner
    seen = set()

    def cb(dev, adv):
        if dev.address.upper() != MAC:
            return
        sd = adv.service_data.get(FE95)
        if sd is None or bytes(sd) in seen:
            return
        seen.add(bytes(sd))
        show(bytes(sd).hex(), key)

    async with BleakScanner(cb):
        print(f"scanning {seconds}s - step on the scale (phone Bluetooth off)", flush=True)
        await asyncio.sleep(seconds)


def main():
    global MAC
    usage = "usage: xiaomi_decrypt.py <MAC> <32-hex-char bindkey> (<hex packet> ... | --live [seconds])"
    if len(sys.argv) < 4 or len(sys.argv[1]) != 17 or len(sys.argv[2]) != 32:
        sys.exit(usage)
    MAC = sys.argv[1].upper()
    key = bytes.fromhex(sys.argv[2])
    if sys.argv[3] == "--live":
        sec = float(sys.argv[4]) if len(sys.argv) > 4 else 60
        asyncio.run(live(key, sec))
    else:
        for h in sys.argv[3:]:
            show(h, key)


main()
