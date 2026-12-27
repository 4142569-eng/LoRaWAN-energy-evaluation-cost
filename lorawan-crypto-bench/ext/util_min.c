/* memcpy1/memset1/memcpyr copied in behaviour from LoRaMac-node src/boards/mcu/utilities.c (byte loops) */
#include <stdint.h>
void memcpy1( uint8_t *dst, const uint8_t *src, uint16_t size ) { while( size-- ) { *dst++ = *src++; } }
void memset1( uint8_t *dst, uint8_t value, uint16_t size ) { while( size-- ) { *dst++ = value; } }
void SoftSeHalGetUniqueId( uint8_t *id ) { (void)id; }
/* AEABI unsigned division (ARMv6-M has no divide instruction); shift-and-subtract with normalisation.
 * Quotient is returned in r0 and remainder in r1. Used by aes_set_key of LoRaMac-node. */
uint64_t __aeabi_uidivmod( uint32_t n, uint32_t d )
{
    uint32_t q = 0, b = 1;
    while( d < n && !( d >> 31 ) ) { d <<= 1; b <<= 1; }
    do { if( n >= d ) { n -= d; q |= b; } d >>= 1; b >>= 1; } while( b );
    return ( ( uint64_t )n << 32 ) | q;
}
