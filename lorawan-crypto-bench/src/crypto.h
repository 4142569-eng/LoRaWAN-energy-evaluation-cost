#ifndef CRYPTO_H
#define CRYPTO_H
typedef unsigned char uint8_t;
typedef unsigned short uint16_t;
typedef unsigned int uint32_t;
typedef unsigned long long uint64_t;
typedef __SIZE_TYPE__ size_t;

void *memcpy(void *d, const void *s, size_t n);
void *memset(void *d, int c, size_t n);

typedef struct { uint8_t rk[240]; int Nr; } aes_ctx;
void aes_init(aes_ctx *c, const uint8_t *key, int keybits);
void aes_encrypt(const aes_ctx *c, uint8_t *block);

void aes_cmac(const aes_ctx *c, const uint8_t *msg, uint32_t len, uint8_t mac[16]);

/* LoRaWAN 1.0.x uplink protection: FRMPayload AES-CTR (spec 4.3.3) + 4-byte MIC
 * (AES-CMAC over B0 | MHDR..FRMPayload, spec 4.4). frame = MHDR|FHDR|FPort|FRMPayload */
void lorawan_encrypt_payload(const aes_ctx *appskey, uint32_t devaddr, uint32_t fcnt,
                             uint8_t dir, uint8_t *payload, uint32_t len);
void lorawan_mic(const aes_ctx *nwkskey, uint32_t devaddr, uint32_t fcnt, uint8_t dir,
                 const uint8_t *frame, uint32_t len, uint8_t mic[4]);

/* Ascon AEAD (v1.2 reference style). rate=8,b=6 -> Ascon-128; rate=16,b=8 -> Ascon-128a
 * (same rate/rounds as NIST SP 800-232 Ascon-AEAD128). Encrypts in place, writes 16-B tag. */
void ascon_aead_encrypt(int rate, int b, const uint8_t key[16], const uint8_t nonce[16],
                        const uint8_t *ad, uint32_t adlen, uint8_t *m, uint32_t mlen,
                        uint8_t tag[16]);
#endif
