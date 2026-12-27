MEMORY { FLASH (rx) : ORIGIN = 0x08000000, LENGTH = 192K
         RAM (rwx)  : ORIGIN = 0x20000000, LENGTH = 20K }
ENTRY(bench)
SECTIONS {
  .text : { *(.text*) *(.rodata*) } > FLASH
  .data : { *(.data*) } > RAM AT > FLASH
  .bss  : { *(.bss*) *(COMMON) } > RAM
}
