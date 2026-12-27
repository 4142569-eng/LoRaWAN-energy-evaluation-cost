/* Minimal freestanding runtime for the bare-metal benchmark image. */
#include "crypto.h"

void *memcpy(void *d, const void *s, size_t n) {
  uint8_t *dd = d; const uint8_t *ss = s;
  while (n--) *dd++ = *ss++;
  return d;
}
void *memset(void *d, int c, size_t n) {
  uint8_t *dd = d;
  while (n--) *dd++ = (uint8_t)c;
  return d;
}
/* ARM EABI aliases that clang may emit for struct copies / zeroing */
void __aeabi_memcpy(void *d, const void *s, size_t n) { memcpy(d, s, n); }
void __aeabi_memcpy4(void *d, const void *s, size_t n) { memcpy(d, s, n); }
void __aeabi_memset(void *d, size_t n, int c) { memset(d, c, n); }
void __aeabi_memclr(void *d, size_t n) { memset(d, 0, n); }
void __aeabi_memclr4(void *d, size_t n) { memset(d, 0, n); }

/* 64-bit shifts (ARMv6-M has no native 64-bit shift); written with 32-bit ops only */
typedef struct { uint32_t lo, hi; } w64;
typedef union { uint64_t v; w64 w; } u64;
uint64_t __aeabi_llsl(uint64_t a, int n) {
  u64 x, r; x.v = a; n &= 63;
  if (n == 0) return a;
  if (n >= 32) { r.w.hi = x.w.lo << (n - 32); r.w.lo = 0; }
  else { r.w.hi = (x.w.hi << n) | (x.w.lo >> (32 - n)); r.w.lo = x.w.lo << n; }
  return r.v;
}
uint64_t __aeabi_llsr(uint64_t a, int n) {
  u64 x, r; x.v = a; n &= 63;
  if (n == 0) return a;
  if (n >= 32) { r.w.lo = x.w.hi >> (n - 32); r.w.hi = 0; }
  else { r.w.lo = (x.w.lo >> n) | (x.w.hi << (32 - n)); r.w.hi = x.w.hi >> n; }
  return r.v;
}
