/* Hardware validation firmware for ST B-L072Z-LRWAN1 (STM32L072CZ, Cortex-M0+),
 * e.g. FIT IoT-LAB "st-lrwan1" nodes. Runs exactly the same bench() code as the
 * ISS study and measures core cycles with SysTick (processor clock).
 *
 * Clock modes (all Range 1, 1.8 V core):
 *   M0: HSI16  16 MHz, flash 0 WS, prefetch off   -> must match the ISS base count
 *   M1: PLL    32 MHz, flash 1 WS, prefetch on    -> compare with the 1-WS estimate
 *   M2: PLL    32 MHz, flash 1 WS, prefetch off
 * Output on USART2 (PA2 TX / PA3 RX), 115200 8N1, as CSV lines:
 *   R,<mode>,<scheme>,<len>,<raw_cycles>,<noop_cycles>,<fnv1a_hash>
 * The whole sequence repeats forever (one round every ~5 s).                     */
#include "../src/crypto.h"

#define REG(a) (*(volatile uint32_t *)(a))
#define RCC_CR      REG(0x40021000u)
#define RCC_CFGR    REG(0x4002100Cu)
#define RCC_IOPENR  REG(0x4002102Cu)
#define RCC_APB1ENR REG(0x40021038u)
#define PWR_CR      REG(0x40007000u)
#define PWR_CSR     REG(0x40007004u)
#define FLASH_ACR   REG(0x40022000u)
#define GPIOA_MODER REG(0x50000000u)
#define GPIOA_AFRL  REG(0x50000020u)
#define USART2_CR1  REG(0x40004400u)
#define USART2_BRR  REG(0x4000440Cu)
#define USART2_ISR  REG(0x4000441Cu)
#define USART2_TDR  REG(0x40004428u)
#define SYST_CSR    REG(0xE000E010u)
#define SYST_RVR    REG(0xE000E014u)
#define SYST_CVR    REG(0xE000E018u)

extern uint8_t frame[]; extern uint8_t out_tag[];
void bench_setup(void); void bench_prepare(int, uint32_t); void bench(int, uint32_t);

__attribute__((noinline)) void bench_noop(int s, uint32_t n) { (void)s; (void)n; __asm volatile(""); }

static uint32_t sysclk_hz = 2097000;

static void uart_wait_tc(void) { while (!(USART2_ISR & (1u << 6))) {} }
static void uart_init(void) {
  USART2_CR1 = 0;
  USART2_BRR = sysclk_hz == 32000000 ? 278u : (sysclk_hz == 16000000 ? 139u : 18u); /* f/115200, no divider on M0+ */
  USART2_CR1 = (1u << 3) | 1u;                     /* TE | UE */
}
static void putc_(char c) { while (!(USART2_ISR & (1u << 7))) {} USART2_TDR = (uint8_t)c; }
static void puts_(const char *s) { while (*s) putc_(*s++); }
static void putu(uint32_t v) {            /* decimal print without hardware/software division */
  static const uint32_t p10[10] = {1000000000u, 100000000u, 10000000u, 1000000u, 100000u, 10000u, 1000u, 100u, 10u, 1u};
  int started = 0;
  for (int i = 0; i < 10; i++) {
    char d = '0';
    while (v >= p10[i]) { v -= p10[i]; d++; }
    if (d != '0' || started || i == 9) { putc_(d); started = 1; }
  }
}
static void puthex(uint32_t v) { for (int i = 7; i >= 0; i--) putc_("0123456789abcdef"[(v >> (4 * i)) & 15]); }

static void clock_hsi16(void) {
  RCC_CR |= 1u; while (!(RCC_CR & (1u << 2))) {}
  RCC_CFGR = (RCC_CFGR & ~3u) | 1u; while (((RCC_CFGR >> 2) & 3u) != 1u) {}
  FLASH_ACR &= ~((1u << 0) | (1u << 1));           /* 0 WS, prefetch off (after slowing down) */
  (void)FLASH_ACR;
  sysclk_hz = 16000000;
}
static void clock_pll32(int prefetch) {
  FLASH_ACR = (FLASH_ACR & ~((1u << 0) | (1u << 1))) | 1u | (prefetch ? (1u << 1) : 0u);
  while (!(FLASH_ACR & 1u)) {}                      /* 1 WS before speeding up */
  if (!(RCC_CR & (1u << 25))) {
    RCC_CFGR = (RCC_CFGR & ~((1u << 16) | (0xFu << 18) | (3u << 22))) | (1u << 18) | (1u << 22); /* HSI16 x4 /2 */
    RCC_CR |= 1u << 24; while (!(RCC_CR & (1u << 25))) {}
  }
  RCC_CFGR |= 3u; while (((RCC_CFGR >> 2) & 3u) != 3u) {}
  sysclk_hz = 32000000;
}

static uint32_t measure(void (*f)(int, uint32_t), int s, uint32_t n) {
  SYST_CVR = 0;
  uint32_t a = SYST_CVR;
  f(s, n);
  uint32_t b = SYST_CVR;
  return (a - b) & 0xFFFFFFu;
}

static uint32_t fnv(uint32_t len) {
  uint32_t h = 2166136261u;
  for (uint32_t i = 0; i < 9 + len; i++) { h ^= frame[i]; h *= 16777619u; }
  for (uint32_t i = 0; i < 16; i++) { h ^= out_tag[i]; h *= 16777619u; }
  return h;
}

static const uint32_t LENS[9] = {12, 24, 32, 51, 64, 115, 128, 192, 222};

static void run_mode(int mode) {
  uart_wait_tc();
  if (mode == 0) clock_hsi16(); else clock_pll32(mode == 1);
  uart_init();
  puts_("M,"); putu(mode); puts_(","); putu(sysclk_hz); puts_(",ACR="); puthex(FLASH_ACR); puts_("\r\n");
  for (int s = 0; s < 10; s++)
    for (int i = 0; i < 9; i++) {
      uint32_t n = LENS[i], noop, raw;
      bench_prepare(s, n);
      for (int j = 0; j < 16; j++) out_tag[j] = 0;
      noop = measure(bench_noop, s, n);
      raw = measure(bench, s, n);
      puts_("R,"); putu(mode); putc_(','); putu(s); putc_(','); putu(n); putc_(',');
      putu(raw); putc_(','); putu(noop); putc_(','); puthex(fnv(n)); puts_("\r\n");
    }
}

int main(void) {
  RCC_APB1ENR |= (1u << 28) | (1u << 17);           /* PWR, USART2 */
  RCC_IOPENR |= 1u;                                  /* GPIOA */
  PWR_CR = (PWR_CR & ~(3u << 11)) | (1u << 11);      /* Range 1 */
  while (PWR_CSR & (1u << 4)) {}
  GPIOA_MODER = (GPIOA_MODER & ~(0xFu << 4)) | (0xAu << 4);   /* PA2, PA3 alternate */
  GPIOA_AFRL = (GPIOA_AFRL & ~(0xFFu << 8)) | (0x44u << 8);   /* AF4 = USART2 */
  clock_hsi16(); uart_init();
  SYST_RVR = 0xFFFFFFu; SYST_CVR = 0; SYST_CSR = 5u; /* processor clock, enabled, no IRQ */
  bench_setup();
  for (uint32_t round = 0;; round++) {
    puts_("\r\nBEGIN,"); putu(round); puts_(",lwbench-hw-v1\r\n");
    for (int m = 0; m < 3; m++) run_mode(m);
    puts_("END,"); putu(round); puts_("\r\n");
    uart_wait_tc(); clock_hsi16(); uart_init();
    for (volatile uint32_t d = 0; d < 4000000u; d++) {}
  }
}
