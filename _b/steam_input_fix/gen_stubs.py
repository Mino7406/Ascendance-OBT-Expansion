"""Read the export table of a system DLL (winmm.dll) and write the .def file and the jump code (stubs.c) of the proxy DLL.

Every export is one `jmp [g_stubTbl+i*8]`; proxy.c fills the table in DllMain with the addresses of the real DLL.
Forwarding in the .def file is not used (some programs dislike an address that points into another DLL).
Exports without a name (ordinal only) keep their ordinal.

Use: python gen_stubs.py <original DLL> <LIBRARY name> <output .def> <output stubs.c>
"""
import struct
import sys


def read_exports(path):
    """[(ordinal, name or None)] in ordinal order, without empty slots."""
    data = open(path, "rb").read()
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    nsec = struct.unpack_from("<H", data, pe + 6)[0]
    opt_size = struct.unpack_from("<H", data, pe + 20)[0]
    opt = pe + 24
    if struct.unpack_from("<H", data, opt)[0] != 0x20B:
        raise SystemExit("not a 64-bit DLL")
    exp_rva = struct.unpack_from("<I", data, opt + 112)[0]
    secs = []
    for i in range(nsec):
        s = opt + opt_size + i * 40
        vsize, va, rsize, raw = struct.unpack_from("<IIII", data, s + 8)
        secs.append((va, max(vsize, rsize), raw))

    def off(rva):
        for va, size, raw in secs:
            if va <= rva < va + size:
                return rva - va + raw
        raise ValueError(hex(rva))

    e = off(exp_rva)
    base, nfuncs, nnames, funcs, names, ords = struct.unpack_from("<IIIIII", data, e + 16)
    named = {}
    for i in range(nnames):
        o = off(struct.unpack_from("<I", data, off(names) + i * 4)[0])
        idx = struct.unpack_from("<H", data, off(ords) + i * 2)[0]
        named[idx] = data[o:data.index(b"\0", o)].decode("ascii")
    out = []
    for idx in range(nfuncs):
        if struct.unpack_from("<I", data, off(funcs) + idx * 4)[0] == 0:
            continue
        out.append((base + idx, named.get(idx)))
    return out


def main():
    src, lib, def_out, stubs_out = sys.argv[1:5]
    exports = read_exports(src)
    lines = ["LIBRARY " + lib, "EXPORTS"]
    c_names, asm = [], []
    for i, (ordinal, name) in enumerate(exports):
        sym = name if name else "Ord%d" % ordinal
        if name:
            lines.append("    %s @%d" % (name, ordinal))
            c_names.append('    { "%s", 0 },' % name)
        else:
            lines.append("    %s @%d NONAME" % (sym, ordinal))
            c_names.append("    { 0, %d }," % ordinal)
        asm.append('    ".globl %s\\n%s: jmp *g_stubTbl+%d(%%rip)\\n"' % (sym, sym, i * 8))
    with open(def_out, "w", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    out = ["// Made by gen_stubs.py. Do not edit.",
           "#define STUB_COUNT %d" % len(exports),
           "struct StubName { const char *name; unsigned short ordinal; };",
           "const struct StubName g_stubNames[STUB_COUNT] = {"]
    out += c_names
    out += ["};", "void *g_stubTbl[STUB_COUNT];", "__asm__(", '    ".text\\n"']
    out += asm
    out.append(");")
    with open(stubs_out, "w", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    print("%d exports (%d by ordinal only)" % (len(exports), sum(1 for _, n in exports if not n)))


if __name__ == "__main__":
    main()
