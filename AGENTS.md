# AGENTS.md

Instructions for AI coding agents working on this repository.

## Project

Bluetooth bathroom scales → ESP32-C3 Super Mini (ESPHome) → MQTT → Home Assistant.

- **Foryond** scale: GATT connection, weight + impedance.
- **Xiaomi Smart Scale S200**: passive encrypted MiBeacon broadcasts, weight only.
- Home Assistant package assigns each weigh-in to a household member; `bodymiscale`
  (HACS) computes BMI / body composition.

User-facing docs: `README.md` (overview, where to buy) and `guide.md` (step-by-step setup).
Keep both in sync with any behaviour change.

## Privacy rules (mandatory)

This repository is **public**. Never commit personal data:

- WiFi / MQTT credentials, Xiaomi bindkey or token, scale or board MAC addresses, LAN IPs;
- real names of household members, real weights / impedance values, real weight ranges;
- the maintainer's real name or personal email (commit with the repo-local identity).

Private data lives only in git-ignored files:

| File | Contains |
|---|---|
| `esphome/secrets.yaml` | WiFi, MQTT, `scale_1_mac`, `scale_2_mac`, `xiaomi_s200_mac`, `xiaomi_s200_bindkey` |
| `homeassistant/packages/*.private.yaml` | personalised HA package (real user keys, names, ranges) |
| `token_extractor/`, `token_extractor.zip` | third-party Xiaomi cloud key extractor |

Before every commit/push:

1. `git diff --cached --name-only` – make sure no ignored/private file is staged.
2. Grep the staged content for every value in `esphome/secrets.yaml` and for MAC-like
   (`([0-9a-f]{2}:){5}`), IP-like and 24+ hex-char strings. Placeholders (`00:00:...`,
   `192.168.1.x`, all-zero bindkey) are the only allowed matches.
3. Use example values in docs (e.g. 72.4 kg, 500 Ω, users `user1`..`user4`).

Never print secret values in logs or output; mask them.

## Layout

```
esphome/
  scale_common.yaml       shared firmware: WiFi, MQTT, Foryond BLE client + decoder, sensors
  bilancia-1.yaml         board 1: substitutions + package include
  bilancia-2.yaml         board 2: Foryond 2 + Xiaomi S200 package
  xiaomi_s200.yaml        S200 passive listener (esp32_ble_tracker on_ble_service_data_advertise)
  xiaomi_s200.h           S200 MiBeacon decryption + decoding (C++ header)
  secrets.example.yaml    template for secrets.yaml
homeassistant/packages/
  bilancia.yaml           generic HA package (users user1..user4)
scan.py                   BLE scan (name, RSSI, manufacturer/service data)
explore.py <MAC> [sec]    connect, dump GATT table, read chars, log notifications
scale_test.py <MAC>       Foryond: send config packet, decode packets
xiaomi_decrypt.py <MAC> <bindkey> (<hex>... | --live [sec])   decrypt S200 broadcasts
```

## Environment and commands

Run from the repository root.

```bash
# PC tools (bleak, cryptography)
python3 -m venv .venv && .venv/bin/pip install bleak cryptography pyyaml jinja2

# ESPHome
python3 -m venv .venv-esphome && .venv-esphome/bin/pip install esphome

cd esphome
../.venv-esphome/bin/esphome config  bilancia-1.yaml                      # validate
../.venv-esphome/bin/esphome compile bilancia-1.yaml                      # build
../.venv-esphome/bin/esphome upload  bilancia-1.yaml --device /dev/ttyACM0 # USB flash
../.venv-esphome/bin/esphome run     bilancia-1.yaml --device bilancia-1.local --no-logs  # OTA
../.venv-esphome/bin/esphome logs    bilancia-1.yaml --device /dev/ttyACM0 # serial log
```

- Compiling needs a filled `esphome/secrets.yaml` (copy the example for a dry build).
- Only one ESP32 on USB at a time (both enumerate as `/dev/ttyACM0`).
- Upload fails to connect → hold BOOT, tap RESET, release BOOT.
- Flashing real hardware and pushing to GitHub are outward-facing: do them only when the
  maintainer asks.

## Foryond protocol (openScale ActiveEra BF-06)

- Advertises name `Foryond`, manufacturer id `0x27ac` (bytes `AC 27`), service `FFB0`.
- Write `FFB1` (with response), notify `FFB2`. One connection at a time; a connected scale
  stops advertising.
- After subscribing to `FFB2`, write a 20-byte config packet, otherwise nothing is sent:
  `AC 27 | unix time u32 BE | 04 | unit (0=kg) | user 01 | height cm | weight*100 u16 BE | age |
  sex (1=M,2=F) | target*100 u16 BE | 03 00 D0 | checksum` where
  checksum = sum(bytes[2..16]) & 0xFF. The profile fields do not affect the output
  (placeholders are used).
- Notifications: 20 bytes, `AC 27`, packet type at byte 18:
  - `D5` weight: byte 2 flags (`0x80` stable), weight = (u24 BE bytes 3–5 & 0x3FFFF) / 1000 kg.
  - `D6` impedance: byte 2 == 1 valid, impedance = u16 BE bytes 4–5 (Ω); `0` = not measured
    (shoes/socks). Byte 17 = algorithm id (`0x03` on tested units → scale computes nothing).
  - `D7` heart rate, `D0` balance, `D8` history exist in the protocol; not sent by tested units.
- Firmware publishes weight once per weigh-in (first stable packet), impedance once when
  non-zero; an unstable packet starts a new weigh-in.

## Xiaomi S200 protocol

- Model `xiaomi.scales.ms111`, MiBeacon v5 on service data `FE95`, product id `0x4C04`.
- GATT is Xiaomi secure auth only – do not try to read data over a connection.
- Weight is broadcast only after pairing in the Xiaomi Home app, and only while no phone is
  connected to the scale.
- Encrypted frames (frame control `0x5948`, no MAC in frame): AES-128-CCM, tag 4, AAD `0x11`,
  nonce = reversed MAC (6) + product id (2) + frame counter (1) + extended counter (3, the
  3 bytes before the tag). Ciphertext sits between byte 5 (+6 if MAC flag `0x10`, +1 if
  capability flag `0x20`) and the last 7 bytes.
- Plaintext object `0x4E16`, length 9: `[0]` profile id, `[1-2]` weight*100 u16 LE,
  `[3-4]` always 0 (no impedance), `[5-8]` unix time u32 LE. Each measurement is repeated
  several times → de-duplicate by timestamp.
- **Do not use `mbedtls/ccm.h`** in ESPHome lambdas/headers: mbedtls is not linked in
  ESPHome 2026.x builds (link error). Use
  `esphome::ble_device_base::aes_ccm_auth_decrypt()` from
  `esphome/components/ble_device_base/ble_aes_ccm.h`.
- The bindkey secret must be a quoted C++ literal: `xiaomi_s200_bindkey: '"<32 hex>"'`.

## Home Assistant package logic

- Automation triggers on `sensor.bilancia_1_weight`, `sensor.bilancia_2_weight`,
  `sensor.bilancia_2_xiaomi_weight` (ESPHome MQTT discovery entity IDs). ESPHome sensors use
  `force_update: true` so repeated equal weights still trigger.
- Candidates = users listed for that scale in `scales:`. Distance = |weight − last weight|
  (from `sensor.peso_<key>`), or distance to the user's `users:` range if no history.
  Closest wins; ignored if > `max_diff` kg.
- Weights arriving from `unavailable`, or within 5 s of the sensor's previous state change, are
  ignored: retained MQTT values are replayed when HA or a board reconnects.
- Result is fired as event `bilancia_peso` / `bilancia_impedenza`; trigger-based template
  sensors `sensor.peso_<key>` / `sensor.impedenza_<key>` store it. Impedance is accepted
  only from the same scale within 30 s.
- A user key must appear consistently in `users:`, `scales:`, `event_data`, sensor `name`
  and `unique_id`; the sensor name must slugify to `sensor.peso_<key>`.
- Test template logic offline with jinja2 (add `is_number` / `float` filters and a `states()`
  stub) before shipping changes.

## Conventions

- Docs, comments and commit messages in English. Entity names use Italian words
  (`Peso`, `Impedenza`, `bilancia`) – keep them for compatibility.
- Keep changes minimal and match existing style; no new features beyond the request.
- Commits: repo-local identity (`git config user.name` / `user.email` set to the GitHub
  account's no-reply address), end messages with the Co-Authored-By line given by the
  harness.
- Push (no stored git credentials on the dev machine):
  `git -c credential.helper= -c credential.helper='!gh auth git-credential' push`
