"""Supersampling (2x2 SSAA) patch for Hyperdimension Neptunia U: Action Unleashed (Steam Neptunia.exe).
On by default; F1 toggles it in-game.

How it works: the game draws every frame into its own off-screen render target (sized from its
internal "screen size"), then copies that to the swap-chain back buffer with one full-screen,
linearly filtered quad. This patch doubles the internal size (so every game render target is 2x)
while keeping the real back buffer at native size, so the game's own final copy does a 2:1
bilinear downscale (= 2x2 box filter). Screenshots/recordings see a normal native-size frame.

Usage: python3 ssaa_patch.py <original exe> <output exe>   (needs: pip install keystone-engine)
"""
import struct, sys, hashlib
import keystone

SRC, DST = sys.argv[1], sys.argv[2]
EXPECTED_SHA256 = "7e16ea278b289bbc9d9013436f51fed13fafc613765ad7de462a11378e0cf3fc"

d = bytearray(open(SRC, 'rb').read())
assert hashlib.sha256(d).hexdigest() == EXPECTED_SHA256, "unexpected exe version"

IMAGE_BASE = 0x400000
NEW_RVA = 0x128c000
NEW_VA = IMAGE_BASE + NEW_RVA
NEW_RAW = len(d)
NEW_SIZE = 0x1000
assert NEW_RAW == 0x41f400          # no overlay

# ---- data in new section ----
SS_WANT   = NEW_VA + 0x00   # byte: user wants SSAA (default 1)
SS_ACTIVE = NEW_VA + 0x01   # byte: internal size currently doubled
NAT_W     = NEW_VA + 0x04   # native (back buffer) size
NAT_H     = NEW_VA + 0x08
TREQ      = NEW_VA + 0x24   # doubled copy of a reset request (7 dwords)
REQ       = NEW_VA + 0x40   # toggle request (7 dwords)
CODE_VA   = NEW_VA + 0x100

# ---- game addresses ----
INT_W, INT_H = 0x7ac444, 0x7ac440   # internal render size (all game render targets use this)
PP_W, PP_H   = 0x8fef34, 0x8fef38   # D3DPRESENT_PARAMETERS.BackBufferWidth/Height
SWAPEFFECT   = 0x8fef4c
MODE_STATE   = 0x7b6954             # display-change state machine (0 = idle)
SCREEN_MODE  = 0x923ff8             # 0 windowed, 1 fullscreen, 2 borderless
REQ_INIT     = 0x5a17d0             # thiscall: fill request with current size
REQ_SUBMIT   = 0x42aa30             # cdecl(req*): queue display change
DEV_RESET    = 0x5a1810             # thiscall(req*): reset device + recreate render targets
WND_CHAIN    = 0x42b120             # original first call in WndProc
SET_INT_SIZE = 0x5a1ae0             # fastcall(ecx=w, edx=h): store startup internal size
VK_TOGGLE    = 0x70                 # F1
MAX_NATIVE   = 4096                 # don't double above this (32-bit address space)

asm = f"""
get_nat_w:
    cmp byte ptr [{SS_ACTIVE:#x}], 0
    je gw_int
    mov eax, dword ptr [{NAT_W:#x}]
    ret
gw_int:
    mov eax, dword ptr [{INT_W:#x}]
    ret

get_nat_h:
    cmp byte ptr [{SS_ACTIVE:#x}], 0
    je gh_int
    mov eax, dword ptr [{NAT_H:#x}]
    ret
gh_int:
    mov eax, dword ptr [{INT_H:#x}]
    ret

wnd_hook:
    cmp dword ptr [esp+8], 0x100
    jne wh_chain
    cmp dword ptr [esp+0xc], {VK_TOGGLE:#x}
    jne wh_chain
    test dword ptr [esp+0x10], 0x40000000
    jnz wh_chain
    call do_toggle
wh_chain:
    jmp {WND_CHAIN:#x}

do_toggle:
    pushad
    cmp dword ptr [{MODE_STATE:#x}], 0
    jne dt_out
    call get_nat_w
    mov esi, eax
    call get_nat_h
    mov edi, eax
    xor byte ptr [{SS_WANT:#x}], 1
    mov ecx, {REQ:#x}
    call {REQ_INIT:#x}
    mov dword ptr [{REQ:#x}], esi
    mov dword ptr [{REQ+4:#x}], edi
    mov eax, dword ptr [{SCREEN_MODE:#x}]
    mov dword ptr [{REQ+0x14:#x}], eax
    push {REQ:#x}
    call {REQ_SUBMIT:#x}
    add esp, 4
dt_out:
    popad
    ret

reset_hook:
    push esi
    mov esi, ecx
    mov eax, dword ptr [esi]
    mov dword ptr [{NAT_W:#x}], eax
    mov eax, dword ptr [esi+4]
    mov dword ptr [{NAT_H:#x}], eax
    mov byte ptr [{SS_ACTIVE:#x}], 0
    cmp byte ptr [{SS_WANT:#x}], 0
    je rh_go
    cmp dword ptr [{NAT_W:#x}], {MAX_NATIVE}
    ja rh_go
    cmp dword ptr [{NAT_H:#x}], {MAX_NATIVE}
    ja rh_go
    xor ecx, ecx
rh_cp:
    mov eax, dword ptr [esi+ecx*4]
    mov dword ptr [{TREQ:#x}+ecx*4], eax
    inc ecx
    cmp ecx, 7
    jb rh_cp
    shl dword ptr [{TREQ:#x}], 1
    shl dword ptr [{TREQ+4:#x}], 1
    mov esi, {TREQ:#x}
    mov byte ptr [{SS_ACTIVE:#x}], 1
rh_go:
    mov ecx, esi
    pop esi
    jmp {DEV_RESET:#x}

pp_native:
    cmp byte ptr [{SS_ACTIVE:#x}], 0
    je pp_out
    push eax
    mov eax, dword ptr [{NAT_W:#x}]
    mov dword ptr [{PP_W:#x}], eax
    mov eax, dword ptr [{NAT_H:#x}]
    mov dword ptr [{PP_H:#x}], eax
    pop eax
pp_out:
    ret

pp_reset_hook:
    mov dword ptr [{PP_W:#x}], edi
    mov dword ptr [{PP_H:#x}], ebx
    jmp pp_native

pp_init_hook:
    mov dword ptr [{SWAPEFFECT:#x}], 1
    jmp pp_native

init_hook:
    mov dword ptr [{NAT_W:#x}], ecx
    mov dword ptr [{NAT_H:#x}], edx
    mov byte ptr [{SS_ACTIVE:#x}], 0
    cmp byte ptr [{SS_WANT:#x}], 0
    je ih_go
    cmp ecx, {MAX_NATIVE}
    ja ih_go
    cmp edx, {MAX_NATIVE}
    ja ih_go
    shl ecx, 1
    shl edx, 1
    mov byte ptr [{SS_ACTIVE:#x}], 1
ih_go:
    jmp {SET_INT_SIZE:#x}
"""

ks = keystone.Ks(keystone.KS_ARCH_X86, keystone.KS_MODE_32)
code = bytes(ks.asm(asm, CODE_VA)[0])
assert len(code) < NEW_SIZE - 0x100

def label_va(name):
    e, _ = ks.asm(asm[:asm.index("\n" + name + ":\n")], CODE_VA)
    return CODE_VA + len(e or [])
L = {n: label_va(n) for n in ["get_nat_w", "get_nat_h", "wnd_hook", "reset_hook",
                              "pp_reset_hook", "pp_init_hook", "init_hook"]}

# ---- PE header: add section, fixed base ----
e_lfanew = struct.unpack_from('<I', d, 0x3c)[0]
fh = e_lfanew + 4
nsec = struct.unpack_from('<H', d, fh + 2)[0]
opt = fh + 20
opt_size = struct.unpack_from('<H', d, fh + 16)[0]
assert nsec == 5
struct.pack_into('<H', d, fh + 2, nsec + 1)
struct.pack_into('<I', d, opt + 56, NEW_RVA + NEW_SIZE)                 # SizeOfImage
struct.pack_into('<H', d, opt + 70, struct.unpack_from('<H', d, opt + 70)[0] & ~0x0040)  # no ASLR
sh = opt + opt_size + nsec * 40
assert d[sh:sh + 40] == b'\0' * 40
d[sh:sh + 40] = struct.pack('<8sIIIIIIHHI', b'.ssaa', NEW_SIZE, NEW_RVA, NEW_SIZE,
                            NEW_RAW, 0, 0, 0, 0, 0xE0000060)
sec = bytearray(NEW_SIZE)
sec[0] = 1                                   # SS_WANT: on by default
sec[0x100:0x100 + len(code)] = code
d += sec

# ---- hooks in .text ----
def text_off(va): return va - 0x401000 + 0x400
def patch(va, old, new):
    o = text_off(va)
    assert bytes(d[o:o + len(old)]) == old, (hex(va), d[o:o + len(old)].hex())
    assert len(new) == len(old)
    d[o:o + len(new)] = new
def call(at, target): return b'\xe8' + struct.pack('<i', target - (at + 5))

patch(0x42a3f6, call(0x42a3f6, WND_CHAIN), call(0x42a3f6, L["wnd_hook"]))          # WndProc: hotkey
patch(0x42ad10, call(0x42ad10, DEV_RESET), call(0x42ad10, L["reset_hook"]))         # mode change: 2x internal
patch(0x42a90c, call(0x42a90c, SET_INT_SIZE), call(0x42a90c, L["init_hook"]))       # startup: 2x internal
patch(0x5a9135, bytes.fromhex('c7054cef8f0001000000'),                              # CreateDevice: native back buffer
      call(0x5a9135, L["pp_init_hook"]) + b'\x90' * 5)
patch(0x5a186e, bytes.fromhex('893d34ef8f00891d38ef8f00'),                          # Reset: native back buffer
      call(0x5a186e, L["pp_reset_hook"]) + b'\x90' * 7)
for at, orig, new in [(0x42ab3c, 0x401240, L["get_nat_h"]), (0x42ab42, 0x401230, L["get_nat_w"]),
                      (0x42ab8b, 0x401240, L["get_nat_h"]), (0x42ab91, 0x401230, L["get_nat_w"])]:
    patch(at, call(at, orig), call(at, new))                                        # device-lost: native size

open(DST, 'wb').write(d)
print("code bytes:", len(code), {k: hex(v) for k, v in L.items()})
