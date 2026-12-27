"""
ARMv6-M (Thumb) instruction-set simulator with a Cortex-M0+ cycle model.

Executes a bare-metal ELF produced by clang for -mcpu=cortex-m0plus and counts
instructions and core clock cycles. Timing follows the Cortex-M0+ Technical
Reference Manual (ARM DDI 0484, instruction timing table):

    data processing, MOVS/ADDS/..., MULS (single-cycle multiplier)  1
    ADD/MOV with PC as destination                                  2
    LDR*/STR* (any single load or store, incl. literal)             2
    LDM/STM, PUSH                                                   1 + N
    POP                                                             1 + N   (3 + N if PC is popped)
    B<cond> taken / not taken                                       2 / 1
    B (unconditional), BX, BLX                                      2
    BL                                                              3

Assumes zero-wait-state memory (code fetch from flash at <=16 MHz on STM32L0,
or from SRAM). Flash wait states are handled as a separate penalty in energy.py.
"""
import struct, sys

MASK = 0xFFFFFFFF
RETURN_MAGIC = 0xFFFFFFF0  # LR value marking the return from the measured function


class Mem:
    def __init__(self):
        self.regions = []  # (base, bytearray)

    def add(self, base, size):
        self.regions.append((base, bytearray(size)))

    def _find(self, addr, n):
        for base, buf in self.regions:
            if base <= addr and addr + n <= base + len(buf):
                return buf, addr - base
        raise MemoryError(f"bad access 0x{addr:08x}")

    def read(self, addr, n):
        buf, o = self._find(addr, n)
        return int.from_bytes(buf[o:o + n], "little")

    def fetch(self, addr):
        return self.read(addr, 2)

    def write(self, addr, n, v):
        buf, o = self._find(addr, n)
        buf[o:o + n] = (v & ((1 << (8 * n)) - 1)).to_bytes(n, "little")

    def read_bytes(self, addr, n):
        buf, o = self._find(addr, n)
        return bytes(buf[o:o + n])

    def write_bytes(self, addr, data):
        buf, o = self._find(addr, len(data))
        buf[o:o + len(data)] = data


def load_elf(path, mem):
    d = open(path, "rb").read()
    assert d[:4] == b"\x7fELF" and d[4] == 1, "ELF32 expected"
    e_phoff, = struct.unpack_from("<I", d, 28)
    e_phentsize, e_phnum = struct.unpack_from("<HH", d, 42)
    for i in range(e_phnum):
        p_type, p_off, p_vaddr, p_paddr, p_filesz, p_memsz, _, _ = struct.unpack_from(
            "<8I", d, e_phoff + i * e_phentsize)
        if p_type == 1 and p_memsz:
            mem.write_bytes(p_vaddr, d[p_off:p_off + p_filesz])
            # bss part is already zero


def load_symbols(symfile):
    syms = {}
    for line in open(symfile):
        f = line.split()
        if len(f) >= 3:
            syms[f[-1]] = int(f[0], 16)
    return syms


def sx(v, bits):
    return v - (1 << bits) if v & (1 << (bits - 1)) else v


class CPU:
    def __init__(self, mem):
        self.m = mem
        self.r = [0] * 16
        self.N = self.Z = self.C = self.V = 0
        self.cycles = 0
        self.insns = 0
        self.flash_loads = 0      # data loads served from flash (S-box, constants, literals)
        self.taken = 0            # taken branches / PC writes (pipeline refill)
        self.mix = {}

    # ---- helpers -------------------------------------------------------
    def nz(self, v):
        self.N = (v >> 31) & 1
        self.Z = int(v == 0)

    def addc(self, x, y, c):
        u = x + y + c
        s = sx(x, 32) + sx(y, 32) + c
        res = u & MASK
        self.C = int(u > MASK)
        self.V = int(s != sx(res, 32))
        self.nz(res)
        return res

    def cond(self, c):
        N, Z, C, V = self.N, self.Z, self.C, self.V
        return [Z, not Z, C, not C, N, not N, V, not V,
                C and not Z, (not C) or Z, N == V, N != V,
                (not Z) and N == V, Z or N != V, True][c]

    def ld(self, addr, n):
        if 0x08000000 <= addr < 0x08030000:
            self.flash_loads += 1
        return self.m.read(addr, n)

    def tick(self, cls, cyc):
        if cls in ("BL", "BR", "BCC_T", "B", "RET"):
            self.taken += 1
        self.cycles += cyc
        self.insns += 1
        self.mix[cls] = self.mix.get(cls, 0) + 1

    def branch_to(self, addr):
        self.r[15] = addr & ~1

    # ---- run -----------------------------------------------------------
    def call(self, addr, args, sp, max_steps=50_000_000):
        for i, a in enumerate(args):
            self.r[i] = a & MASK
        self.r[13] = sp
        self.r[14] = RETURN_MAGIC | 1
        self.r[15] = addr & ~1
        c0, i0 = self.cycles, self.insns
        steps = 0
        while self.r[15] != RETURN_MAGIC:
            self.step()
            steps += 1
            if steps > max_steps:
                raise RuntimeError("step limit")
        return self.cycles - c0, self.insns - i0

    def step(self):
        r, m = self.r, self.m
        pc = r[15]
        h = m.fetch(pc)
        PC = (pc + 4) & MASK          # value read as PC in Thumb
        nxt = pc + 2
        top5 = h >> 11

        if top5 in (0b11101, 0b11110, 0b11111):          # 32-bit instruction
            h2 = m.fetch(pc + 2)
            if (h >> 11) == 0b11110 and (h2 >> 14) == 0b11 and (h2 >> 12) & 1:   # BL
                S = (h >> 10) & 1
                J1, J2 = (h2 >> 13) & 1, (h2 >> 11) & 1
                I1, I2 = 1 - (J1 ^ S), 1 - (J2 ^ S)
                imm = (S << 24) | (I1 << 23) | (I2 << 22) | ((h & 0x3FF) << 12) | ((h2 & 0x7FF) << 1)
                imm = sx(imm, 25)
                r[14] = (pc + 4) | 1
                r[15] = (pc + 4 + imm) & MASK
                self.tick("BL", 3)
                return
            raise NotImplementedError(f"32-bit insn {h:04x} {h2:04x} at {pc:08x}")

        r[15] = nxt  # default fall-through; branches override

        if top5 <= 0b00010:                                  # LSL/LSR/ASR imm
            op, imm, rm, rd = (h >> 11) & 3, (h >> 6) & 31, (h >> 3) & 7, h & 7
            v = r[rm]
            if op == 0:
                if imm:
                    self.C = (v >> (32 - imm)) & 1
                    v = (v << imm) & MASK
            elif op == 1:
                imm = imm or 32
                self.C = (v >> (imm - 1)) & 1
                v = v >> imm if imm < 32 else 0
            else:
                imm = imm or 32
                self.C = (v >> (imm - 1)) & 1 if imm < 32 else (v >> 31) & 1
                v = (sx(v, 32) >> imm) & MASK if imm < 32 else (MASK if v >> 31 else 0)
            r[rd] = v; self.nz(v); self.tick("ALU", 1)
        elif top5 == 0b00011:                                # ADD/SUB reg/imm3
            I, sub = (h >> 10) & 1, (h >> 9) & 1
            x = (h >> 6) & 7
            y = x if I else r[x]
            rn, rd = (h >> 3) & 7, h & 7
            r[rd] = self.addc(r[rn], (~y) & MASK, 1) if sub else self.addc(r[rn], y, 0)
            self.tick("ALU", 1)
        elif top5 >> 2 == 0b001:                             # MOV/CMP/ADD/SUB imm8
            op, rd, imm = (h >> 11) & 3, (h >> 8) & 7, h & 0xFF
            if op == 0:
                r[rd] = imm; self.nz(imm)
            elif op == 1:
                self.addc(r[rd], (~imm) & MASK, 1)
            elif op == 2:
                r[rd] = self.addc(r[rd], imm, 0)
            else:
                r[rd] = self.addc(r[rd], (~imm) & MASK, 1)
            self.tick("ALU", 1)
        elif (h >> 10) == 0b010000:                          # data processing
            op, rm, rdn = (h >> 6) & 15, (h >> 3) & 7, h & 7
            a, b = r[rdn], r[rm]
            if op == 0: v = a & b; self.nz(v); r[rdn] = v
            elif op == 1: v = a ^ b; self.nz(v); r[rdn] = v
            elif op in (2, 3, 4, 7):                         # LSL LSR ASR ROR (register)
                s = b & 0xFF
                if op == 2:
                    if s == 0: v = a
                    elif s < 32: self.C = (a >> (32 - s)) & 1; v = (a << s) & MASK
                    elif s == 32: self.C = a & 1; v = 0
                    else: self.C = 0; v = 0
                elif op == 3:
                    if s == 0: v = a
                    elif s < 32: self.C = (a >> (s - 1)) & 1; v = a >> s
                    elif s == 32: self.C = a >> 31; v = 0
                    else: self.C = 0; v = 0
                elif op == 4:
                    if s == 0: v = a
                    elif s < 32: self.C = (a >> (s - 1)) & 1; v = (sx(a, 32) >> s) & MASK
                    else: self.C = a >> 31; v = MASK if a >> 31 else 0
                else:
                    if s == 0: v = a
                    else:
                        s5 = s & 31
                        v = ((a >> s5) | (a << (32 - s5))) & MASK if s5 else a
                        self.C = v >> 31
                self.nz(v); r[rdn] = v
            elif op == 5: r[rdn] = self.addc(a, b, self.C)
            elif op == 6: r[rdn] = self.addc(a, (~b) & MASK, self.C)
            elif op == 8: self.nz(a & b)
            elif op == 9: r[rdn] = self.addc((~b) & MASK, 0, 1)        # RSBS #0
            elif op == 10: self.addc(a, (~b) & MASK, 1)
            elif op == 11: self.addc(a, b, 0)
            elif op == 12: v = a | b; self.nz(v); r[rdn] = v
            elif op == 13: v = (a * b) & MASK; self.nz(v); r[rdn] = v
            elif op == 14: v = a & ~b & MASK; self.nz(v); r[rdn] = v
            else: v = (~b) & MASK; self.nz(v); r[rdn] = v
            self.tick("MUL" if op == 13 else "ALU", 1)
        elif (h >> 10) == 0b010001:                          # hi-reg ops / BX / BLX
            op = (h >> 8) & 3
            rm = (h >> 3) & 15
            rd = (h & 7) | ((h >> 4) & 8)
            val = lambda k: PC if k == 15 else r[k]
            if op == 0:                                      # ADD (no flags)
                v = (val(rd) + val(rm)) & MASK
                if rd == 15: self.branch_to(v); self.tick("BR", 2)
                else: r[rd] = v; self.tick("ALU", 1)
            elif op == 1:
                self.addc(val(rd), (~val(rm)) & MASK, 1); self.tick("ALU", 1)
            elif op == 2:                                    # MOV
                v = val(rm)
                if rd == 15: self.branch_to(v); self.tick("BR", 2)
                else: r[rd] = v; self.tick("ALU", 1)
            else:
                target = val(rm)
                if (h >> 7) & 1:                             # BLX
                    r[14] = (pc + 2) | 1
                self.branch_to(target); self.tick("BR", 2)
        elif top5 == 0b01001:                                # LDR literal
            rt, imm = (h >> 8) & 7, (h & 0xFF) << 2
            r[rt] = self.ld(((pc + 4) & ~3) + imm, 4); self.tick("LD", 2)
        elif (h >> 12) == 0b0101:                            # load/store register offset
            op, rm, rn, rt = (h >> 9) & 7, (h >> 6) & 7, (h >> 3) & 7, h & 7
            addr = (r[rn] + r[rm]) & MASK
            if op == 0: m.write(addr, 4, r[rt]); self.tick("ST", 2)
            elif op == 1: m.write(addr, 2, r[rt]); self.tick("ST", 2)
            elif op == 2: m.write(addr, 1, r[rt]); self.tick("ST", 2)
            elif op == 3: r[rt] = sx(self.ld(addr, 1), 8) & MASK; self.tick("LD", 2)
            elif op == 4: r[rt] = self.ld(addr, 4); self.tick("LD", 2)
            elif op == 5: r[rt] = self.ld(addr, 2); self.tick("LD", 2)
            elif op == 6: r[rt] = self.ld(addr, 1); self.tick("LD", 2)
            else: r[rt] = sx(self.ld(addr, 2), 16) & MASK; self.tick("LD", 2)
        elif top5 in (0b01100, 0b01101, 0b01110, 0b01111, 0b10000, 0b10001):  # imm offset
            imm5, rn, rt = (h >> 6) & 31, (h >> 3) & 7, h & 7
            L = (h >> 11) & 1
            if top5 >> 1 == 0b0110: n, off = 4, imm5 << 2
            elif top5 >> 1 == 0b0111: n, off = 1, imm5
            else: n, off = 2, imm5 << 1
            addr = (r[rn] + off) & MASK
            if L: r[rt] = self.ld(addr, n); self.tick("LD", 2)
            else: m.write(addr, n, r[rt]); self.tick("ST", 2)
        elif top5 in (0b10010, 0b10011):                     # SP-relative
            rt, imm = (h >> 8) & 7, (h & 0xFF) << 2
            addr = (r[13] + imm) & MASK
            if top5 & 1: r[rt] = self.ld(addr, 4); self.tick("LD", 2)
            else: m.write(addr, 4, r[rt]); self.tick("ST", 2)
        elif top5 == 0b10100:                                # ADR
            r[(h >> 8) & 7] = (((pc + 4) & ~3) + ((h & 0xFF) << 2)) & MASK; self.tick("ALU", 1)
        elif top5 == 0b10101:                                # ADD Rd, SP, imm
            r[(h >> 8) & 7] = (r[13] + ((h & 0xFF) << 2)) & MASK; self.tick("ALU", 1)
        elif (h >> 12) == 0b1011:                            # misc
            if (h >> 8) == 0b10110000:                       # ADD/SUB SP, imm7
                imm = (h & 0x7F) << 2
                r[13] = (r[13] - imm if (h >> 7) & 1 else r[13] + imm) & MASK
                self.tick("ALU", 1)
            elif (h >> 8) == 0b10110010:                     # SXTH SXTB UXTH UXTB
                op, rm, rd = (h >> 6) & 3, (h >> 3) & 7, h & 7
                v = r[rm]
                r[rd] = [sx(v & 0xFFFF, 16) & MASK, sx(v & 0xFF, 8) & MASK, v & 0xFFFF, v & 0xFF][op]
                self.tick("ALU", 1)
            elif (h >> 9) == 0b1011010:                      # PUSH
                regs = [i for i in range(8) if (h >> i) & 1] + ([14] if (h >> 8) & 1 else [])
                sp = (r[13] - 4 * len(regs)) & MASK
                for i, k in enumerate(regs): m.write(sp + 4 * i, 4, r[k])
                r[13] = sp; self.tick("PUSH", 1 + len(regs))
            elif (h >> 9) == 0b1011110:                      # POP
                regs = [i for i in range(8) if (h >> i) & 1]
                sp = r[13]
                for i, k in enumerate(regs): r[k] = self.ld(sp + 4 * i, 4)
                sp += 4 * len(regs)
                if (h >> 8) & 1:
                    tgt = self.ld(sp, 4); sp += 4
                    r[13] = sp & MASK
                    self.branch_to(tgt); self.tick("RET", 3 + len(regs) + 1)
                else:
                    r[13] = sp & MASK; self.tick("POP", 1 + len(regs))
            elif (h >> 8) == 0b10111010:                     # REV, REV16, REVSH
                op, rm, rd = (h >> 6) & 3, (h >> 3) & 7, h & 7
                v = r[rm]
                if op == 0: r[rd] = int.from_bytes(v.to_bytes(4, "little"), "big")
                elif op == 1: r[rd] = ((v & 0x00FF00FF) << 8 | (v >> 8) & 0x00FF00FF) & MASK
                else: r[rd] = sx(((v & 0xFF) << 8) | ((v >> 8) & 0xFF), 16) & MASK
                self.tick("ALU", 1)
            elif (h >> 8) == 0b10111111:                     # hints (NOP etc.)
                self.tick("ALU", 1)
            else:
                raise NotImplementedError(f"misc {h:04x} at {pc:08x}")
        elif (h >> 12) == 0b1100:                            # STM / LDM
            L, rn = (h >> 11) & 1, (h >> 8) & 7
            regs = [i for i in range(8) if (h >> i) & 1]
            addr = r[rn]
            for i, k in enumerate(regs):
                if L: r[k] = self.ld(addr + 4 * i, 4)
                else: m.write(addr + 4 * i, 4, r[k])
            if not (L and rn in regs):
                r[rn] = (addr + 4 * len(regs)) & MASK
            self.tick("LDM" if L else "STM", 1 + len(regs))
        elif (h >> 12) == 0b1101:                            # B<cond> / SVC
            c = (h >> 8) & 15
            if c >= 14:
                raise NotImplementedError(f"udf/svc {h:04x} at {pc:08x}")
            if self.cond(c):
                r[15] = (pc + 4 + sx(h & 0xFF, 8) * 2) & MASK; self.tick("BCC_T", 2)
            else:
                self.tick("BCC_N", 1)
        elif top5 == 0b11100:                                # B
            r[15] = (pc + 4 + sx(h & 0x7FF, 11) * 2) & MASK; self.tick("B", 2)
        else:
            raise NotImplementedError(f"insn {h:04x} at {pc:08x}")


def make_machine(elf, symfile):
    mem = Mem()
    mem.add(0x08000000, 192 * 1024)
    mem.add(0x20000000, 20 * 1024)
    load_elf(elf, mem)
    return CPU(mem), load_symbols(symfile)
