// Decrypt and decode Xiaomi Smart Scale S200 MiBeacon v5 (service data FE95).
// AES-CCM, tag 4, AAD 0x11, nonce = reversed MAC + product id + frame counter + ext counter.
// Measurement object 0x4E16 (9 bytes): profile, weight*100 LE (u16), unknown u16, unix time LE (u32).
#pragma once
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
#include "esphome/components/ble_device_base/ble_aes_ccm.h"  // ESPHome software AES-CCM (no mbedtls needed)

inline bool s200_decode(const std::vector<uint8_t> &d, const std::string &mac_str, const std::string &key_hex,
                        float &weight, uint32_t &ts, uint8_t &profile) {
  if (d.size() < 12 || key_hex.size() != 32 || mac_str.size() != 17) return false;
  uint16_t fc = d[0] | (d[1] << 8);
  if (!(fc & 0x08) || !(fc & 0x40)) return false;  // not encrypted or no object
  size_t i = 5;
  if (fc & 0x10) i += 6;  // MAC included
  if (fc & 0x20) i += 1;  // capability included
  if (d.size() < i + 7 + 12) return false;
  size_t ct_len = d.size() - 7 - i;
  uint8_t out[32];
  if (ct_len > sizeof(out)) return false;

  uint8_t key[16];
  for (int k = 0; k < 16; k++) key[k] = strtoul(key_hex.substr(2 * k, 2).c_str(), nullptr, 16);
  uint8_t nonce[12];
  for (int k = 0; k < 6; k++) nonce[k] = strtoul(mac_str.substr(3 * (5 - k), 2).c_str(), nullptr, 16);
  nonce[6] = d[2];
  nonce[7] = d[3];
  nonce[8] = d[4];
  memcpy(nonce + 9, &d[d.size() - 7], 3);
  const uint8_t aad = 0x11;

  if (!esphome::ble_device_base::aes_ccm_auth_decrypt(key, nonce, sizeof(nonce), &aad, 1, &d[i], ct_len, out,
                                                      &d[d.size() - 4], 4))
    return false;

  if ((out[0] | (out[1] << 8)) != 0x4E16 || out[2] != 9) return false;
  profile = out[3];
  weight = (out[4] | (out[5] << 8)) / 100.0f;
  ts = out[8] | (out[9] << 8) | (out[10] << 16) | ((uint32_t) out[11] << 24);
  return true;
}
