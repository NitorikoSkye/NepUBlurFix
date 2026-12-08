"""Add an F1 supersampling (2x2 SSAA) toggle to Hyperdimension Neptunia U: Action Unleashed (Neptunia.exe).
Usage: python3 ssaa_patch.py <original exe> <output exe>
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
NEW_RAW = len(d)            # 0x41f400, no overlay
NEW_SIZE = 0x1000
assert NEW_RAW == 0x41f400

# ---- data layout in new section ----
SS_WANT   = NEW_VA + 0x00   # byte: user wants SSAA
SS_ACTIVE = NEW_VA + 0x01   # byte: backbuffer currently doubled
NAT_W     = NEW_VA + 0x04
NAT_H     = NEW_VA + 0x08
TMP       = NEW_VA + 0x0c   # IDirect3DSurface9* native-size RT
BBSURF    = NEW_VA + 0x10   # IDirect3DSurface9* backbuffer (temp)
RC        = NEW_VA + 0x14   # RECT {0,0,nat_w,nat_h}
TREQ      = NEW_VA + 0x24   # 7-dword doubled copy of reset request
REQ       = NEW_VA + 0x40   # 7-dword toggle request
CODE_VA   = NEW_VA + 0x100

# ---- game addresses ----
DEV          = 0x8feeec     # IDirect3DDevice9*
BB_W, BB_H   = 0x7ac444, 0x7ac440
SWAPEFFECT   = 0x8fef4c     # D3DPRESENT_PARAMETERS.SwapEffect
BB_FORMAT    = 0x8fef3c     # D3DPRESENT_PARAMETERS.BackBufferFormat
MODE_STATE   = 0x7b6954     # display-change state machine (0 = idle)
SCREEN_MODE  = 0x923ff8     # 0 windowed, 1 exclusive fullscreen, 2 borderless
REQ_INIT     = 0x5a17d0     # thiscall: fill request with current size
REQ_SUBMIT   = 0x42aa30     # cdecl(req*): queue display change
DEV_RESET    = 0x5a1810     # thiscall(req*): reset device + recreate RTs
WND_CHAIN    = 0x42b120     # original first call in WndProc
SET_BB_SIZE  = 0x5a1ae0     # fastcall(ecx=w, edx=h): store startup backbuffer size
EXCL_FS_FLAG = 0x8fef6c     # byte: 1 = exclusive fullscreen

asm = f"""
get_nat_w:
    cmp byte ptr [{SS_ACTIVE:#x}], 0
    je gw_bb
    mov eax, dword ptr [{NAT_W:#x}]
    ret
gw_bb:
    mov eax, dword ptr [{BB_W:#x}]
    ret

get_nat_h:
    cmp byte ptr [{SS_ACTIVE:#x}], 0
    je gh_bb
    mov eax, dword ptr [{NAT_H:#x}]
    ret
gh_bb:
    mov eax, dword ptr [{BB_H:#x}]
    ret

wnd_hook:
    cmp dword ptr [esp+8], 0x100
    jne wh_chain
    cmp dword ptr [esp+0xc], 0x70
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
    cmp dword ptr [{SCREEN_MODE:#x}], 1
    je dt_out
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
    mov eax, dword ptr [{TMP:#x}]
    test eax, eax
    jz rh_norel
    push eax
    mov edx, dword ptr [eax]
    call dword ptr [edx+8]
    mov dword ptr [{TMP:#x}], 0
rh_norel:
    mov eax, dword ptr [esi]
    mov dword ptr [{NAT_W:#x}], eax
    mov eax, dword ptr [esi+4]
    mov dword ptr [{NAT_H:#x}], eax
    mov byte ptr [{SS_ACTIVE:#x}], 0
    mov dword ptr [{SWAPEFFECT:#x}], 1
    cmp byte ptr [{SS_WANT:#x}], 0
    je rh_go
    cmp dword ptr [esi+0x14], 1
    je rh_go
    cmp dword ptr [{NAT_W:#x}], 4096
    ja rh_go
    cmp dword ptr [{NAT_H:#x}], 4096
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
    mov dword ptr [{SWAPEFFECT:#x}], 3
rh_go:
    mov ecx, esi
    pop esi
    jmp {DEV_RESET:#x}

init_hook:
    mov dword ptr [{NAT_W:#x}], ecx
    mov dword ptr [{NAT_H:#x}], edx
    mov byte ptr [{SS_ACTIVE:#x}], 0
    cmp byte ptr [{SS_WANT:#x}], 0
    je ih_go
    cmp byte ptr [{EXCL_FS_FLAG:#x}], 1
    je ih_go
    cmp ecx, 4096
    ja ih_go
    cmp edx, 4096
    ja ih_go
    shl ecx, 1
    shl edx, 1
    mov byte ptr [{SS_ACTIVE:#x}], 1
ih_go:
    jmp {SET_BB_SIZE:#x}

swap_hook:
    mov dword ptr [{SWAPEFFECT:#x}], 1
    cmp byte ptr [{SS_ACTIVE:#x}], 0
    je sw_out
    mov dword ptr [{SWAPEFFECT:#x}], 3
sw_out:
    ret

present_hook:
    push ebx
    push esi
    mov esi, dword ptr [{DEV:#x}]
    cmp byte ptr [{SS_ACTIVE:#x}], 0
    je ph_plain
    mov dword ptr [{RC:#x}], 0
    mov dword ptr [{RC+4:#x}], 0
    mov eax, dword ptr [{NAT_W:#x}]
    mov dword ptr [{RC+8:#x}], eax
    mov eax, dword ptr [{NAT_H:#x}]
    mov dword ptr [{RC+12:#x}], eax
    cmp dword ptr [{TMP:#x}], 0
    jne ph_have
    push 0
    push {TMP:#x}
    push 0
    push 0
    push 0
    push dword ptr [{BB_FORMAT:#x}]
    push dword ptr [{NAT_H:#x}]
    push dword ptr [{NAT_W:#x}]
    push esi
    mov eax, dword ptr [esi]
    call dword ptr [eax+0x70]
    test eax, eax
    jns ph_have
    mov dword ptr [{TMP:#x}], 0
    jmp ph_plain
ph_have:
    mov dword ptr [{BBSURF:#x}], 0
    push {BBSURF:#x}
    push 0
    push 0
    push 0
    push esi
    mov eax, dword ptr [esi]
    call dword ptr [eax+0x48]
    test eax, eax
    js ph_plain
    push 2
    push 0
    push dword ptr [{TMP:#x}]
    push 0
    push dword ptr [{BBSURF:#x}]
    push esi
    mov eax, dword ptr [esi]
    call dword ptr [eax+0x88]
    mov ebx, eax
    test ebx, ebx
    js ph_relbb
    push 0
    push {RC:#x}
    push dword ptr [{BBSURF:#x}]
    push 0
    push dword ptr [{TMP:#x}]
    push esi
    mov eax, dword ptr [esi]
    call dword ptr [eax+0x88]
    mov ebx, eax
ph_relbb:
    mov eax, dword ptr [{BBSURF:#x}]
    push eax
    mov edx, dword ptr [eax]
    call dword ptr [edx+8]
    test ebx, ebx
    js ph_plain
    push 0
    push 0
    push 0
    push {RC:#x}
    push esi
    mov eax, dword ptr [esi]
    call dword ptr [eax+0x44]
    pop esi
    pop ebx
    ret
ph_plain:
    push 0
    push 0
    push 0
    push 0
    push esi
    mov eax, dword ptr [esi]
    call dword ptr [eax+0x44]
    pop esi
    pop ebx
    ret
"""

ks = keystone.Ks(keystone.KS_ARCH_X86, keystone.KS_MODE_32)
enc, _ = ks.asm(asm, CODE_VA)
code = bytes(enc)
assert len(code) < NEW_SIZE - 0x100

# resolve label addresses by assembling prefixes
def label_va(name):
    idx = asm.index(name + ":")
    e, _ = ks.asm(asm[:idx], CODE_VA)
    return CODE_VA + len(e)
L = {n: label_va(n) for n in ["get_nat_w", "get_nat_h", "wnd_hook", "reset_hook", "present_hook", "init_hook", "swap_hook"]}

# ---- PE header edits ----
e_lfanew = struct.unpack_from('<I', d, 0x3c)[0]
fh = e_lfanew + 4
nsec = struct.unpack_from('<H', d, fh + 2)[0]
opt = fh + 20
opt_size = struct.unpack_from('<H', d, fh + 16)[0]
assert nsec == 5
struct.pack_into('<H', d, fh + 2, nsec + 1)
struct.pack_into('<I', d, opt + 56, NEW_RVA + NEW_SIZE)            # SizeOfImage
dllch = struct.unpack_from('<H', d, opt + 70)[0]
struct.pack_into('<H', d, opt + 70, dllch & ~0x0040)                # no ASLR: fixed base
sh = opt + opt_size + nsec * 40
assert d[sh:sh + 40] == b'\0' * 40
d[sh:sh + 40] = struct.pack('<8sIIIIIIHHI', b'.ssaa', NEW_SIZE, NEW_RVA, NEW_SIZE,
                            NEW_RAW, 0, 0, 0, 0, 0xE0000060)
sec = bytearray(NEW_SIZE)
sec[0] = 1                  # SS_WANT: enabled by default
sec[0x100:0x100 + len(code)] = code
d += sec

# ---- code patches in .text ----
def text_off(va): return va - 0x401000 + 0x400
def patch(va, old, new):
    o = text_off(va)
    assert bytes(d[o:o + len(old)]) == old, (hex(va), d[o:o + len(old)].hex())
    assert len(new) == len(old)
    d[o:o + len(new)] = new
def call(at, target): return b'\xe8' + struct.pack('<i', target - (at + 5))

patch(0x42a3f6, call(0x42a3f6, WND_CHAIN), call(0x42a3f6, L["wnd_hook"]))
patch(0x42ad10, call(0x42ad10, DEV_RESET), call(0x42ad10, L["reset_hook"]))
patch(0x5a2f10, bytes.fromhex('a1ecee8f006a008b086a006a006a0050ff5144'),
      call(0x5a2f10, L["present_hook"]) + b'\x90' * 14)
patch(0x42a90c, call(0x42a90c, SET_BB_SIZE), call(0x42a90c, L["init_hook"]))
patch(0x5a9135, bytes.fromhex('c7054cef8f0001000000'), call(0x5a9135, L["swap_hook"]) + b'\x90' * 5)
for at, orig, new in [(0x42ab3c, 0x401240, L["get_nat_h"]), (0x42ab42, 0x401230, L["get_nat_w"]),
                      (0x42ab8b, 0x401240, L["get_nat_h"]), (0x42ab91, 0x401230, L["get_nat_w"])]:
    patch(at, call(at, orig), call(at, new))

open(DST, 'wb').write(d)
print("code bytes:", len(code), {k: hex(v) for k, v in L.items()})
