# BLE scales → ESP32-C3 → MQTT → Home Assistant

Read Bluetooth bathroom scales with ESP32-C3 boards running ESPHome, send the measurements to
Home Assistant over MQTT, and assign each weigh-in to a household member automatically.

Supported scales:

- **Foryond** (ActiveEra BF-06 protocol, BLE service `FFB0`): weight and impedance, read over a
  GATT connection. No cloud or account needed.
- **Xiaomi Smart Scale S200** (`xiaomi.scales.ms111`): weight only, read passively from its
  encrypted MiBeacon broadcasts. Needs the scale's bindkey from the Xiaomi cloud.

Home Assistant side:

- automation that assigns each weigh-in to the closest user (by last weight, per-scale user
  lists, outliers ignored);
- per-user weight and impedance sensors with history;
- BMI and body composition via the [bodymiscale](https://github.com/dckiller51/bodymiscale)
  custom integration.

What a user looks like in Home Assistant (bodymiscale device page, values blurred):

![Home Assistant bodymiscale sensors](docs/home_assistant_bodymiscale.png)

See **[guide.md](guide.md)** for flashing, configuration and Home Assistant setup.

## Where to buy

| Scale | Measures | Link |
|---|---|---|
| Foryond BLE scale | weight + impedance (body composition) | [Amazon](https://link.amazon/B0aO4H0NP) |
| Xiaomi Smart Scale S200 | **weight only – no impedance**, so no body fat, water or muscle | [Amazon](https://link.amazon/B02sptrJV) |

With the S200 you still get BMI, BMR and ideal weight (computed from weight and the user's
profile), but not the values that need impedance. Choose the Foryond if you want body
composition.

Credentials, MAC addresses and bindkeys live in `esphome/secrets.yaml`, which is git-ignored;
start from `esphome/secrets.example.yaml`.

The Foryond protocol details come from the
[openScale](https://github.com/oliexdev/openScale) ActiveEra BF-06 driver.
