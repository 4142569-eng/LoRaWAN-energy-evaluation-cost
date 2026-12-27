/* Host-side: (1) check primitives against official test vectors,
 * (2) emit reference outputs of bench() for every (scheme,len) so the ISS
 * results can be compared byte-for-byte. */
#include "crypto.h"
int printf(const char *, ...);
int strcmp(const char *, const char *);
extern uint8_t frame[]; extern uint8_t out_tag[];
void bench_setup(void); void bench_prepare(int, uint32_t); void bench(int, uint32_t);

static void hex(char *o, const uint8_t *b, int n) {
  static const char *h = "0123456789abcdef";
  for (int i = 0; i < n; i++) { o[2*i] = h[b[i] >> 4]; o[2*i+1] = h[b[i] & 15]; } o[2*n] = 0;
}
static int unhex(uint8_t *b, const char *s) {
  int n = 0; for (; s[0] && s[1]; s += 2) {
    int a = s[0] <= '9' ? s[0]-'0' : (s[0]|32)-'a'+10, c = s[1] <= '9' ? s[1]-'0' : (s[1]|32)-'a'+10;
    b[n++] = (uint8_t)(a * 16 + c); } return n;
}
static int fails = 0;
static void check(const char *name, const uint8_t *got, int n, const char *exp) {
  char g[600]; hex(g, got, n);
  int ok = strcmp(g, exp) == 0; fails += !ok;
  printf("%-34s %s\n", name, ok ? "PASS" : "FAIL");
  if (!ok) printf("   got %s\n   exp %s\n", g, exp);
}

int main(int argc, char **argv) {
  aes_ctx c; uint8_t k[32], b[64], mac[16], n[16], tag[16];
  /* FIPS-197 Appendix C.1 / C.3 */
  unhex(k, "000102030405060708090a0b0c0d0e0f"); unhex(b, "00112233445566778899aabbccddeeff");
  aes_init(&c, k, 128); aes_encrypt(&c, b);
  check("AES-128 FIPS-197 C.1", b, 16, "69c4e0d86a7b0430d8cdb78070b4c55a");
  unhex(k, "000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f");
  unhex(b, "00112233445566778899aabbccddeeff");
  aes_init(&c, k, 256); aes_encrypt(&c, b);
  check("AES-256 FIPS-197 C.3", b, 16, "8ea2b7ca516745bfeafc49904b496089");
  /* RFC 4493 examples 1-4 */
  unhex(k, "2b7e151628aed2a6abf7158809cf4f3c"); aes_init(&c, k, 128);
  uint8_t m[64]; unhex(m, "6bc1bee22e409f96e93d7e117393172aae2d8a571e03ac9c9eb76fac45af8e5130c81c46a35ce411e5fbc1191a0a52eff69f2445df4f9b17ad2b417be66c3710");
  aes_cmac(&c, m, 0, mac);  check("AES-CMAC RFC4493 ex1 (len 0)", mac, 16, "bb1d6929e95937287fa37d129b756746");
  aes_cmac(&c, m, 16, mac); check("AES-CMAC RFC4493 ex2 (len 16)", mac, 16, "070a16b46b4d4144f79bdd9dd04a287c");
  aes_cmac(&c, m, 40, mac); check("AES-CMAC RFC4493 ex3 (len 40)", mac, 16, "dfa66747de9ae63030ca32611497c827");
  aes_cmac(&c, m, 64, mac); check("AES-CMAC RFC4493 ex4 (len 64)", mac, 16, "51f0bebf7e3b9d92fc49741779363cfe");
  /* Ascon v1.2 KAT, Count 1: key = nonce = 00..0f, empty AD and PT */
  unhex(k, "000102030405060708090a0b0c0d0e0f"); unhex(n, "000102030405060708090a0b0c0d0e0f");
  ascon_aead_encrypt(8, 6, k, n, 0, 0, b, 0, tag);
  check("Ascon-128 v1.2 KAT count 1", tag, 16, "e355159f292911f794cb1432a0103a8a");
  ascon_aead_encrypt(16, 8, k, n, 0, 0, b, 0, tag);
  check("Ascon-128a v1.2 KAT count 1", tag, 16, "7a834e6f09210957067b10fd831f0078");
  printf("test-vector failures: %d\n", fails);

  if (argc > 1) {  /* reference dump: scheme len frame_hex tag_hex */
    static const uint32_t lens9[] = {12, 24, 32, 51, 64, 115, 128, 192, 222};
    static uint32_t lensall[238];
    const uint32_t *lens = lens9; int nl = 9;
    if (argv[1][0] == 'a') { for (int i = 0; i < 238; i++) lensall[i] = i + 1; lens = lensall; nl = 238; }
    char h1[600], h2[40];
    bench_setup();
    for (int s = 0; s < 10; s++)
      for (int i = 0; i < nl; i++) {
        if (nl > 9 && !(s == 0 || s == 5)) continue;
        bench_prepare(s, lens[i]); for (int j = 0; j < 16; j++) out_tag[j] = 0;
        bench(s, lens[i]);
        hex(h1, frame, 9 + lens[i]); hex(h2, out_tag, 16);
        printf("REF %d %u %s %s\n", s, lens[i], h1, h2);
      }
  }
  return fails != 0;
}
