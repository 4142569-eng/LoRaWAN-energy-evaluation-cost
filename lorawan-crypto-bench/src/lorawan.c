/* AES-CMAC (RFC 4493) and LoRaWAN 1.0.x frame protection. */
#include "crypto.h"

static void dbl(uint8_t *k) {
  uint8_t carry = k[0] >> 7;
  for (int i = 0; i < 15; i++) k[i] = (uint8_t)((k[i] << 1) | (k[i + 1] >> 7));
  k[15] = (uint8_t)((k[15] << 1) ^ (carry ? 0x87 : 0));
}

void aes_cmac(const aes_ctx *c, const uint8_t *msg, uint32_t len, uint8_t mac[16]) {
  uint8_t k[16], x[16];
  uint32_t n = (len + 15) / 16, i, j;
  int complete;
  memset(k, 0, 16); aes_encrypt(c, k); dbl(k);           /* K1 */
  if (n == 0) { n = 1; complete = 0; } else complete = (len % 16) == 0;
  if (!complete) dbl(k);                                   /* K2 */
  memset(x, 0, 16);
  for (i = 0; i + 1 < n; i++) {
    for (j = 0; j < 16; j++) x[j] ^= msg[16 * i + j];
    aes_encrypt(c, x);
  }
  uint32_t rem = len - 16 * (n - 1);
  for (j = 0; j < 16; j++) {
    uint8_t b = j < rem ? msg[16 * (n - 1) + j] : (j == rem ? 0x80 : 0);
    x[j] ^= b ^ k[j];
  }
  aes_encrypt(c, x);
  memcpy(mac, x, 16);
}

static void put32(uint8_t *p, uint32_t v) { p[0] = v; p[1] = v >> 8; p[2] = v >> 16; p[3] = v >> 24; }

void lorawan_encrypt_payload(const aes_ctx *k, uint32_t devaddr, uint32_t fcnt,
                             uint8_t dir, uint8_t *p, uint32_t len) {
  uint8_t a[16];
  uint32_t i, j, blk = 1;
  for (i = 0; i < len; i += 16, blk++) {
    a[0] = 0x01; a[1] = a[2] = a[3] = a[4] = 0; a[5] = dir;
    put32(a + 6, devaddr); put32(a + 10, fcnt); a[14] = 0; a[15] = (uint8_t)blk;
    aes_encrypt(k, a);
    for (j = 0; j < 16 && i + j < len; j++) p[i + j] ^= a[j];
  }
}

void lorawan_mic(const aes_ctx *k, uint32_t devaddr, uint32_t fcnt, uint8_t dir,
                 const uint8_t *frame, uint32_t len, uint8_t mic[4]) {
  static uint8_t buf[16 + 256];
  uint8_t mac[16];
  buf[0] = 0x49; buf[1] = buf[2] = buf[3] = buf[4] = 0; buf[5] = dir;
  put32(buf + 6, devaddr); put32(buf + 10, fcnt); buf[14] = 0; buf[15] = (uint8_t)len;
  memcpy(buf + 16, frame, len);
  aes_cmac(k, buf, 16 + len, mac);
  memcpy(mic, mac, 4);
}
