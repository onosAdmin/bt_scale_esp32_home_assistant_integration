# Foryond BLE scale → ESP32-C3 → MQTT → Home Assistant

Setup guide for reading two Foryond Bluetooth scales with two ESP32-C3 Super Mini boards
(ESPHome), sending weight and impedance to Home Assistant over MQTT, and assigning each
weigh-in to one of four users.

## How it works

```
Foryond scale ──BLE──> ESP32-C3 (ESPHome) ──WiFi/MQTT──> Home Assistant
                                                             │
                                  automation assigns user ◄──┘
                                             │
                     sensor.peso_<name> / sensor.impedenza_<name>
                                             │
                              bodymiscale (BMI, body fat, water, ...)
```

- The scale speaks the ActiveEra BF-06 protocol (openScale): service `FFB0`, write `FFB1`,
  notify `FFB2`. The ESP32 connects, sends a configuration packet, and decodes the
  weight (`D5`) and impedance (`D6`) packets.
- The ESP32 publishes `Weight` and `Impedance` once per weigh-in, only when the weight is stable.
- Home Assistant decides which user the weigh-in belongs to, and `bodymiscale` computes
  BMI and body composition from weight + impedance + the user's profile.

## Project files

| Path | Purpose |
|---|---|
| `esphome/scale_common.yaml` | Shared ESPHome config (BLE protocol, MQTT, sensors) |
| `esphome/bilancia-1.yaml` | ESP32 #1: name and MAC of scale 1 |
| `esphome/bilancia-2.yaml` | ESP32 #2: name and MAC of scale 2, plus the Xiaomi S200 |
| `esphome/xiaomi_s200.yaml`, `esphome/xiaomi_s200.h` | Xiaomi S200 passive listener and decryption |
| `esphome/secrets.example.yaml` | Template for `secrets.yaml` (WiFi, MQTT, scale MACs, Xiaomi bindkey). `secrets.yaml` is git-ignored |
| `homeassistant/packages/bilancia.yaml` | HA package: user assignment automation + per-user sensors (generic users `user1`..`user4`) |
| `scan.py`, `explore.py`, `scale_test.py` | PC test tools (BLE scan, GATT dump, packet decoder) |
| `xiaomi_decrypt.py` | PC tool: decrypt Xiaomi S200 broadcasts |

---

## Part 1 – ESP32 firmware

### 1.1 Install ESPHome on the PC (once)

```bash
cd bilancia_bluetooth
python3 -m venv .venv-esphome
.venv-esphome/bin/pip install esphome
```

Your user must be in the `dialout` group to access `/dev/ttyACM0`
(`sudo usermod -aG dialout $USER`, then log out and back in).

### 1.2 Fill in the secrets

Copy `esphome/secrets.example.yaml` to `esphome/secrets.yaml` and fill it in. `secrets.yaml`
is git-ignored, so credentials, MAC addresses and the bindkey never end up in the repository.

```yaml
wifi_ssid: "your-wifi-name"
wifi_password: "your-wifi-password"
mqtt_broker: "192.168.1.x"
mqtt_username: "your-mqtt-user"     # "" if the broker has no login
mqtt_password: "your-mqtt-password" # "" if the broker has no login
scale_1_mac: "00:00:00:00:00:00"
scale_2_mac: "00:00:00:00:00:00"
xiaomi_s200_mac: "00:00:00:00:00:00"
xiaomi_s200_bindkey: '"00000000000000000000000000000000"'
```

### 1.3 Set the scale MAC address

Each ESP32 connects to exactly one Foryond scale. The MAC is read from `secrets.yaml`:

```yaml
# esphome/bilancia-1.yaml
substitutions:
  name: bilancia-1
  friendly_name: Bilancia 1
  scale_mac: !secret scale_1_mac
```

To find the MAC of a new scale, use one of these:

- **From an ESP32 log** (no PC Bluetooth needed): with any flashed ESP32 running, wake the
  scale by stepping on it and look for
  `Foryond scale found: MAC xx:xx:xx:xx:xx:xx` in the log (see 1.6).
- **From the PC**: wake the scale and run
  `.venv/bin/python scan.py 20` – look for `name='Foryond'`.

The scale accepts only one Bluetooth connection at a time. A scale already connected to an
ESP32 does not advertise, so a newly seen `Foryond` MAC is the other scale.

### 1.4 First flash over USB

1. Connect **only one** ESP32 by USB (both would compete for `/dev/ttyACM0`).
2. Run:

   ```bash
   cd esphome
   ../.venv-esphome/bin/esphome run bilancia-1.yaml --device /dev/ttyACM0
   ```

   Use `bilancia-2.yaml` for the second board.
3. The command compiles, uploads and then shows the live log. Press Ctrl+C to exit the log.

If the upload cannot connect: hold **BOOT**, press and release **RESET**, release **BOOT**,
and run the command again.

### 1.5 Later updates over WiFi (OTA)

No cable needed once the board is on WiFi:

```bash
../.venv-esphome/bin/esphome run bilancia-1.yaml --device bilancia-1.local
```

If `.local` names do not resolve on your network, use the board's IP address instead.

### 1.6 Check that it works

```bash
../.venv-esphome/bin/esphome logs bilancia-1.yaml --device bilancia-1.local
```

Step on the scale barefoot. Expected log lines:

```
[scale] weight 72.400 kg stable=0
[scale] weight 72.400 kg stable=1
[scale] impedance state=1 raw=500
```

- `raw=0` means no impedance was measured: step on barefoot, with feet on all four metal
  pads, and stay until the display finishes. A zero impedance is not sent to Home Assistant.
- In Home Assistant the device appears automatically (MQTT discovery) as **Bilancia 1** with
  the sensors `sensor.bilancia_1_weight`, `sensor.bilancia_1_impedance` and WiFi signal.

### 1.7 Reliability notes

- WiFi and MQTT reconnect automatically. After 15 minutes without WiFi or the broker, the
  ESP32 reboots (ESPHome default `reboot_timeout: 15min`).
- A hardware watchdog resets the chip if the firmware hangs. After repeated failed boots
  ESPHome enters safe mode, where only OTA updates work.
- If WiFi is down during a weigh-in, only the last weigh-in is kept and is sent on
  reconnect, timestamped at reconnect time. A reboot (e.g. after 15 minutes offline) loses it.
  It updates the scale sensor but is not assigned to a user (see rule 6 in section 2.4).

### 1.8 Xiaomi Smart Scale S200 (on ESP32 #2)

The S200 is not connected to: the ESP32 only listens to its encrypted Bluetooth broadcasts,
so it works alongside the Foryond scale on the same board. It sends **weight only**:
the S200 has **no impedance measurement**, so body fat, water and muscle cannot be computed
for weigh-ins on it (BMI, BMR and ideal weight still work).
Where to buy: [Foryond](https://link.amazon/B0aO4H0NP), [Xiaomi Smart Scale S200](https://link.amazon/B02sptrJV).

1. Pair the scale once in the **Xiaomi Home** app (otherwise it does not broadcast weight).
2. Get its **bindkey** (32 hex characters) with the Xiaomi Cloud Tokens Extractor
   (https://github.com/PiotrMachowski/Xiaomi-cloud-tokens-extractor) – field `BLE KEY`.
3. Add it to `esphome/secrets.yaml`, **with both quote types** (it is pasted into C++ code):

   ```yaml
   xiaomi_s200_bindkey: '"00000000000000000000000000000000"'
   ```

4. Set its MAC as `xiaomi_s200_mac` in `esphome/secrets.yaml` and flash as in 1.4 / 1.5.
5. Log line on each weigh-in: `[xiaomi] S200 weight 72.40 kg profile 1 time ...`.
   Home Assistant gets `sensor.bilancia_2_xiaomi_weight`.

Notes:

- While the phone app is connected to the scale, the scale stops broadcasting. Close the
  app or turn off the phone's Bluetooth.
- Each measurement is broadcast several times; the ESP32 keeps only one per timestamp.
- To test on the PC: `.venv/bin/python xiaomi_decrypt.py <MAC> <bindkey> --live 60`.

---

## Part 2 – Home Assistant

Requirements: MQTT integration configured with the broker, HACS installed.

### 2.1 Enable packages (once)

Add to `/config/configuration.yaml` (merge with an existing `homeassistant:` section if
there is one):

```yaml
homeassistant:
  packages: !include_dir_named packages
```

### 2.2 Copy the package

Copy `homeassistant/packages/bilancia.yaml` to `/config/packages/bilancia.yaml`
(create the `packages` folder if missing), using the File editor / Studio Code Server
add-on or Samba.

### 2.3 Check and restart

1. **Developer tools → YAML → Check configuration** – must report no errors.
2. **Settings → System → Restart**.
3. Check that these entities exist (they stay `unknown` until the first weigh-in):
   - `sensor.peso_user1`, `sensor.peso_user2`, `sensor.peso_user3`, `sensor.peso_user4`
   - `sensor.impedenza_user1`, `sensor.impedenza_user2`, `sensor.impedenza_user3`, `sensor.impedenza_user4`
   - automation **Bilancia - assegna misura a utente**
4. Verify that the scale sensor IDs are `sensor.bilancia_1_weight` / `sensor.bilancia_1_impedance`
   (and `_2_` for the second scale). If they differ, update them in the package.

### 2.4 How users are assigned

Configured at the top of the automation in `bilancia.yaml`:

```yaml
max_diff: 10
users:
  user1: { min: 45, max: 60 }
  user2: { min: 60, max: 70 }
  user3: { min: 70, max: 80 }
  user4: { min: 80, max: 120 }
scales:
  sensor.bilancia_1_weight: [user1, user2, user3, user4]
  sensor.bilancia_2_weight: [user2]
  sensor.bilancia_2_xiaomi_weight: [user1, user2, user3, user4]  # Xiaomi S200 (weight only)
```

Rules:

1. Only the users listed for the scale that was used are candidates.
2. Each candidate's distance is `|weight − user's last weight|`. A user with no weight yet
   uses the distance to their range instead (0 inside the range).
3. The closest user gets the weigh-in. Gradual weight loss or gain keeps being tracked.
4. If the closest user is more than `max_diff` kg away, the weigh-in is ignored
   (guests, children, objects).
5. An impedance arriving from the same scale within 30 seconds goes to the same user.
6. A weight arriving as the scale sensor comes back from `unavailable`, or within 5 seconds of
   its previous state change, is ignored: it is normally the old reading replayed when Home
   Assistant or the ESP32 reconnects.

**Using real names.** Replace `user1`..`user4` with a short key per person (lowercase, no
spaces or accents) in all four places: `users:`, `scales:`, each sensor's
`event_data: { user: <key> }`, and each sensor's `name` / `unique_id`. The sensor name must
produce `sensor.peso_<key>`, because the automation reads the last weight from there.
Keep your personalised copy as `homeassistant/packages/bilancia.private.yaml` (git-ignored)
and copy that one to Home Assistant as `/config/packages/bilancia.yaml`.

To change users, ranges, scale lists or `max_diff`: edit the file, then
**Developer tools → YAML → Reload Automations**. No restart needed. Already stored
weights are not changed.

To fix a wrong assignment, the history of a sensor cannot be edited easily; the simplest
fix is to weigh the right person again so their last weight is correct.

### 2.5 BMI and body composition with bodymiscale

1. **HACS → search "BodyMiScale"** (dckiller51/bodymiscale) **→ Download**, then restart
   Home Assistant.
2. **Settings → Devices & services → Add integration → BodyMiScale**. Repeat once per user.
3. For each user fill in:
   - name, birth date, sex, height (cm);
   - weight sensor: `sensor.peso_<name>`;
   - impedance sensor: `sensor.impedenza_<name>`.
4. The profile can be changed later from the integration's **Configure** button.

bodymiscale creates sensors such as BMI, body fat, water, muscle mass, bone mass, visceral
fat, BMR, metabolic age and ideal weight. Its formulas were made for Xiaomi scales, so the
values are estimates and may differ from the scale's own app; trends are still meaningful.

### 2.6 Dashboard

Example card showing weight history of all users:

```yaml
type: history-graph
title: Peso
hours_to_show: 720
entities:
  - sensor.peso_user1
  - sensor.peso_user2
  - sensor.peso_user3
  - sensor.peso_user4
```

---

## Troubleshooting

| Problem | Check |
|---|---|
| No weight in the log | Scale asleep: step on it. Another device (phone app, PC script) may be connected to the scale – it accepts one connection only. |
| `impedance ... raw=0` | Barefoot, dry skin may need slightly damp feet, all four pads, wait until the display finishes. |
| Weight in `sensor.bilancia_N_weight` but not in a user sensor | Weigh-in ignored by `max_diff`, or scale not listed in `scales`. Check **Settings → Automations → Bilancia → Traces**. |
| Wrong user assigned | Adjust ranges / scale lists; weigh the right user again to reset their last weight. |
| Upload fails over USB | BOOT + RESET sequence (1.4); only one board plugged in. |
| ESP32 not reachable for OTA | Use its IP instead of `.local`; check it is on WiFi in the router. |
