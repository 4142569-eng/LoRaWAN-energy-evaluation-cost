/* Ascon-AEAD128 as specified in NIST SP 800-232 (little-endian, updated IV), written in the same
 * reference style as ascon.c (rate 16, a=12, b=8) so that the two cycle counts are comparable. */
#include "crypto.h"
typedef struct { uint64_t x[5]; } st_t;
static uint64_t ror(uint64_t x, int n) { return (x >> n) | (x << (64 - n)); }
static uint64_t load64(const uint8_t *b, int n) {
  uint64_t x = 0; for (int i = 0; i < n; i++) x |= (uint64_t)b[i] << (8 * i); return x;
}
static void store64(uint8_t *b, uint64_t x, int n) {
  for (int i = 0; i < n; i++) b[i] = (uint8_t)(x >> (8 * i));
}
static uint64_t pad(int i) { return 0x01ull << (8 * i); }
static void round_(st_t *s, uint8_t c) {
  uint64_t *x = s->x, t0, t1, t2, t3, t4;
  x[2] ^= c;
  x[0] ^= x[4]; x[4] ^= x[3]; x[2] ^= x[1];
  t0 = ~x[0] & x[1]; t1 = ~x[1] & x[2]; t2 = ~x[2] & x[3]; t3 = ~x[3] & x[4]; t4 = ~x[4] & x[0];
  x[0] ^= t1; x[1] ^= t2; x[2] ^= t3; x[3] ^= t4; x[4] ^= t0;
  x[1] ^= x[0]; x[0] ^= x[4]; x[3] ^= x[2]; x[2] = ~x[2];
  x[0] ^= ror(x[0], 19) ^ ror(x[0], 28);
  x[1] ^= ror(x[1], 61) ^ ror(x[1], 39);
  x[2] ^= ror(x[2], 1) ^ ror(x[2], 6);
  x[3] ^= ror(x[3], 10) ^ ror(x[3], 17);
  x[4] ^= ror(x[4], 7) ^ ror(x[4], 41);
}
static void perm(st_t *s, int rounds) {
  for (int i = 12 - rounds; i < 12; i++) round_(s, (uint8_t)(((0xf - i) << 4) | i));
}
static void absorb_blk(st_t *s, const uint8_t *in, int n) {
  int a = n < 8 ? n : 8;
  s->x[0] ^= load64(in, a);
  if (n > 8) s->x[1] ^= load64(in + 8, n - 8);
}
void ascon_aead128_encrypt(const uint8_t key[16], const uint8_t nonce[16], const uint8_t *ad,
                           uint32_t adlen, uint8_t *m, uint32_t mlen, uint8_t tag[16]) {
  st_t s;
  uint64_t K0 = load64(key, 8), K1 = load64(key + 8, 8);
  s.x[0] = 0x00001000808c0001ull; s.x[1] = K0; s.x[2] = K1;
  s.x[3] = load64(nonce, 8); s.x[4] = load64(nonce + 8, 8);
  perm(&s, 12);
  s.x[3] ^= K0; s.x[4] ^= K1;
  if (adlen) {
    while (adlen >= 16) { absorb_blk(&s, ad, 16); perm(&s, 8); ad += 16; adlen -= 16; }
    absorb_blk(&s, ad, adlen);
    if (adlen < 8) s.x[0] ^= pad(adlen); else s.x[1] ^= pad(adlen - 8);
    perm(&s, 8);
  }
  s.x[4] ^= 0x8000000000000000ull;
  while (mlen >= 16) {
    absorb_blk(&s, m, 16);
    store64(m, s.x[0], 8); store64(m + 8, s.x[1], 8);
    perm(&s, 8); m += 16; mlen -= 16;
  }
  absorb_blk(&s, m, mlen);
  if (mlen < 8) { store64(m, s.x[0], mlen); s.x[0] ^= pad(mlen); }
  else { store64(m, s.x[0], 8); store64(m + 8, s.x[1], mlen - 8); s.x[1] ^= pad(mlen - 8); }
  s.x[2] ^= K0; s.x[3] ^= K1;
  perm(&s, 12);
  s.x[3] ^= K0; s.x[4] ^= K1;
  store64(tag, s.x[3], 8); store64(tag + 8, s.x[4], 8);
}
