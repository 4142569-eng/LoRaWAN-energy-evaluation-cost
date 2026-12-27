/* Minimal Cortex-M0+ startup for STM32L072 (vector table + reset handler). */
typedef unsigned int u32;
extern u32 _sidata, _sdata, _edata, _sbss, _ebss, _estack;
int main(void);

void Reset_Handler(void) {
  u32 *s = &_sidata, *d = &_sdata;
  while (d < &_edata) *d++ = *s++;
  for (d = &_sbss; d < &_ebss;) *d++ = 0;
  main();
  for (;;) {}
}
void Default_Handler(void) { for (;;) {} }

__attribute__((section(".isr_vector"), used))
const void *vectors[48] = {
  &_estack, (void *)Reset_Handler,
  (void *)Default_Handler, (void *)Default_Handler,   /* NMI, HardFault */
};
