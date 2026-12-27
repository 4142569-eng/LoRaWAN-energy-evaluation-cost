/* Benchmark entry points. The same file is compiled for the host (reference
 * outputs) and for Cortex-M0+ (cycle measurement in the ISS). The ISS calls
 * bench_setup() once (not timed), then bench(scheme, len) per measurement. */
#include "crypto.h"

enum {
  S_LW_AES128 = 0,  /* LoRaWAN 1.0.x uplink: FRMPayload AES-CTR + CMAC MIC (AES-128) */
  S_LW_CTR128,      /* only the FRMPayload encryption part */
  S_LW_MIC128,      /* only the MIC part */
  S_LW_AES256,      /* same construction with AES-256 (as proposed in Nouar et al.) */
  S_ASCON128,       /* Ascon-128 AEAD, AD = MHDR|FHDR|FPort (9 B), 16-B tag */
  S_ASCON128A,      /* Ascon-128a AEAD (rate/rounds of NIST SP 800-232 Ascon-AEAD128) */
  S_KEYEXP128,      /* AES-128 key schedule (once per session key) */
  S_KEYEXP256,
  S_BLOCK128,       /* one AES-128 block */
  S_BLOCK256,
  S_N
};

static const uint8_t K[32] = {
  0x2b,0x7e,0x15,0x16,0x28,0xae,0xd2,0xa6,0xab,0xf7,0x15,0x88,0x09,0xcf,0x4f,0x3c,
  0x60,0x3d,0xeb,0x10,0x15,0xca,0x71,0xbe,0x2b,0x73,0xae,0xf0,0x85,0x7d,0x77,0x81};
static const uint8_t NONCE[16] = {0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15};
#define DEVADDR 0x26011BDAu
#define FCNT    0x00000001u

aes_ctx app128, nwk128, app256, nwk256, tmp;
uint8_t frame[9 + 256];          /* MHDR | FHDR(7) | FPort | FRMPayload */
uint8_t out_tag[16];
volatile uint32_t sink;

void bench_setup(void) {
  aes_init(&app128, K, 128); aes_init(&nwk128, K + 16, 128);
  aes_init(&app256, K, 256); aes_init(&nwk256, K, 256);
}

static void fill(uint32_t len) {
  frame[0] = 0x40;                                   /* unconfirmed data up */
  frame[1] = (uint8_t)DEVADDR; frame[2] = (uint8_t)(DEVADDR >> 8); frame[3] = (uint8_t)(DEVADDR >> 16); frame[4] = (uint8_t)(DEVADDR >> 24);
  frame[5] = 0x00; frame[6] = FCNT; frame[7] = FCNT >> 8; frame[8] = 1;
  for (uint32_t i = 0; i < len; i++) frame[9 + i] = (uint8_t)(i * 7 + 3);
}

/* returns nothing; results are left in frame[] and out_tag[] for verification */
void bench_prepare(int scheme, uint32_t len) { (void)scheme; fill(len); }

void bench(int scheme, uint32_t len) {
  uint8_t blk[16];
  switch (scheme) {
  case S_LW_AES128:
    lorawan_encrypt_payload(&app128, DEVADDR, FCNT, 0, frame + 9, len);
    lorawan_mic(&nwk128, DEVADDR, FCNT, 0, frame, 9 + len, out_tag);
    break;
  case S_LW_CTR128:
    lorawan_encrypt_payload(&app128, DEVADDR, FCNT, 0, frame + 9, len);
    break;
  case S_LW_MIC128:
    lorawan_mic(&nwk128, DEVADDR, FCNT, 0, frame, 9 + len, out_tag);
    break;
  case S_LW_AES256:
    lorawan_encrypt_payload(&app256, DEVADDR, FCNT, 0, frame + 9, len);
    lorawan_mic(&nwk256, DEVADDR, FCNT, 0, frame, 9 + len, out_tag);
    break;
  case S_ASCON128:
    ascon_aead_encrypt(8, 6, K, NONCE, frame, 9, frame + 9, len, out_tag);
    break;
  case S_ASCON128A:
    ascon_aead_encrypt(16, 8, K, NONCE, frame, 9, frame + 9, len, out_tag);
    break;
  case S_KEYEXP128: aes_init(&tmp, K, 128); break;
  case S_KEYEXP256: aes_init(&tmp, K, 256); break;
  case S_BLOCK128: memcpy(blk, frame + 9, 16); aes_encrypt(&app128, blk); memcpy(out_tag, blk, 16); break;
  case S_BLOCK256: memcpy(blk, frame + 9, 16); aes_encrypt(&app256, blk); memcpy(out_tag, blk, 16); break;
  }
}
