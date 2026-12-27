/* Second benchmark image (bench.c and its image are unchanged): production stack crypto,
 * Ascon-AEAD128 of SP 800-232, and known-answer-test entry points.
 *  0 LoRaMac-node uplink (PayloadEncrypt + ComputeCmacB0)  1 PayloadEncrypt only  2 MIC only
 *  3 Ascon-AEAD128 (own code)   4 Ascon-AEAD128 (ascon-c "ref")
 * LoRaMacCrypto.c is included as a whole to reach its static functions; it is not modified. */
#include "LoRaMacCrypto.c"
#include "secure-element-nvm.h"
#undef MIN
void aes_cmac_unused(void);
void ascon_aead128_encrypt(const uint8_t *, const uint8_t *, const uint8_t *, uint32_t, uint8_t *, uint32_t, uint8_t *);
void ascon_aead_encrypt(int, int, const uint8_t *, const uint8_t *, const uint8_t *, uint32_t, uint8_t *, uint32_t, uint8_t *);
int crypto_aead_encrypt(unsigned char *, unsigned long long *, const unsigned char *, unsigned long long,
                        const unsigned char *, unsigned long long, const unsigned char *, const unsigned char *,
                        const unsigned char *);
static const uint8_t K[32] = {
  0x2b,0x7e,0x15,0x16,0x28,0xae,0xd2,0xa6,0xab,0xf7,0x15,0x88,0x09,0xcf,0x4f,0x3c,
  0x60,0x3d,0xeb,0x10,0x15,0xca,0x71,0xbe,0x2b,0x73,0xae,0xf0,0x85,0x7d,0x77,0x81};
static const uint8_t NONCE[16] = {0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15};
#define DEVADDR 0x26011BDAu
static SecureElementNvmData_t nvm;
uint8_t frame[9 + 256], out_tag[16], kat_buf[320], kat_key[16], kat_nonce[16], kat_ad[64];
void bench_setup(void) {
  SecureElementInit(&nvm);
  SecureElementSetKey(APP_S_KEY, (uint8_t *)K);
  SecureElementSetKey(NWK_S_ENC_KEY, (uint8_t *)K + 16);
}
void bench_prepare(int s, uint32_t len) {
  (void)s; frame[0] = 0x40; frame[1] = 0xDA; frame[2] = 0x1B; frame[3] = 0x01; frame[4] = 0x26;
  frame[5] = 0; frame[6] = 1; frame[7] = 0; frame[8] = 1;
  for (uint32_t i = 0; i < len; i++) frame[9 + i] = (uint8_t)(i * 7 + 3);
}
static void mic(uint32_t len) {
  uint32_t m; ComputeCmacB0(frame, 9 + len, NWK_S_ENC_KEY, false, UPLINK, DEVADDR, 1, &m);
  out_tag[0] = m; out_tag[1] = m >> 8; out_tag[2] = m >> 16; out_tag[3] = m >> 24;
}
void bench(int s, uint32_t len) {
  unsigned long long cl;
  switch (s) {
  case 0: PayloadEncrypt(frame + 9, len, APP_S_KEY, DEVADDR, UPLINK, 1); mic(len); break;
  case 1: PayloadEncrypt(frame + 9, len, APP_S_KEY, DEVADDR, UPLINK, 1); break;
  case 2: mic(len); break;
  case 3: ascon_aead128_encrypt(K, NONCE, frame, 9, frame + 9, len, out_tag); break;
  case 4: crypto_aead_encrypt(kat_buf, &cl, frame + 9, len, frame, 9, 0, NONCE, K); break;
  }
}
/* alg 0 Ascon-128 v1.2, 1 Ascon-128a v1.2, 2 Ascon-AEAD128: in-place on kat_buf, tag appended */
void kat(int alg, uint32_t adlen, uint32_t mlen) {
  if (alg == 0) ascon_aead_encrypt(8, 6, kat_key, kat_nonce, kat_ad, adlen, kat_buf, mlen, kat_buf + mlen);
  if (alg == 1) ascon_aead_encrypt(16, 8, kat_key, kat_nonce, kat_ad, adlen, kat_buf, mlen, kat_buf + mlen);
  if (alg == 2) ascon_aead128_encrypt(kat_key, kat_nonce, kat_ad, adlen, kat_buf, mlen, kat_buf + mlen);
}
