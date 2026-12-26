#!/usr/bin/env python3
"""Route 1 (experimental): mechanical ILP32->LP64 rewrite of a COPY of g21k binutils.

SHARC Lab original code (2026-12-26). Run it only on a scratch copy outside the
repository. It edits third-party files in place, so the result is a derivative of
the g21k sources (GPL-2.0-or-later per binutils/README); see LICENSE-REVIEW.md.

Rewrite rules (applied to *.c and *.h under the given binutils directory):
  1. the C type keyword `long` -> `int` (so every former long is 32-bit again;
     `long long` and `long double` are left alone; `long int` -> `int`);
  2. printf/scanf length modifier `%l[dioxXu]` -> `%[dioxXu]`;
  3. config.h: SIZEOF_LONG 8 -> 4 (the guard in include/reloc.h; reloc.h itself
     already forces SIZEOF_CHAR_P to 4);
  4. eight targeted fixes (TARGETED below) where 32-bit storage meets a 64-bit
     libc type or a pointer is round-tripped through int;
  5. build_native.sh force-includes lp64_compat.h (our file), which supplies
     libc and release.c prototypes so no pointer-returning call is implicit.
Result: a21000, cdump, coffdump and mem21k use the 32-bit on-disk layout; ld21k does
NOT (its in-memory SYMENT holds a 64-bit pointer), so route native excludes the linker.
Pointers stay 64-bit. Any pointer<->integer cast is therefore reported by GCC
(-Wpointer-to-int-cast / -Wint-to-pointer-cast); build_native.sh fails if any appear.
"""
import pathlib
import re
import sys

root = pathlib.Path(sys.argv[1])
n_files = n_long = n_fmt = 0
for p in sorted(list(root.rglob("*.c")) + list(root.rglob("*.h"))):
    s = p.read_text(encoding="latin-1")
    t = re.sub(r"\blong\s+long\b", "\0LL\0", s)
    t = re.sub(r"\blong\s+double\b", "\0LD\0", t)
    t, a = re.subn(r"\blong\s+int\b", "int", t)
    t, b = re.subn(r"\blong\b", "int", t)
    t = t.replace("\0LL\0", "long long").replace("\0LD\0", "long double")
    t, c = re.subn(r"%(-?[0-9]*)l([dioxXu])", r"%\1\2", t)
    if t != s:
        p.write_text(t, encoding="latin-1")
        n_files += 1
        n_long += a + b
        n_fmt += c
TARGETED = [
    # time() writes a 64-bit time_t; the COFF field is 32-bit.
    ("asm/object.c", "time( &(header.f_timdat) );", "header.f_timdat = (int) time( 0 );"),
    # ctime() needs a time_t, the header field is 32-bit.
    ("cdump/cdump.c", "ctime(&file_header.f_timdat)", "ctime(&(time_t){file_header.f_timdat})"),
    # pointer arithmetic through int would truncate 64-bit heap pointers.
    ("link/syms.c", "((int) extra_sym_ptr[", "((char *) extra_sym_ptr["),
    ("link/syms.c", "((int) extra_aux_ptr[", "((char *) extra_aux_ptr["),
    # lex table pointer comparisons through int.
    ("asm/lex_yy.c", "(int)yyt > (int)yycrank", "(char *)yyt > (char *)yycrank"),
    ("asm/lex_yy.c", "(int)yyt < (int)yycrank", "(char *)yyt < (char *)yycrank"),
    # The symbol union overlays a live char* on the 4-byte on-disk name slot. On LP64 that
    # makes SYMENT 26 bytes instead of 18. Only the linker (-DLINK) uses the pointer, so
    # non-linker programs get a 32-bit placeholder; ld21k stays unusable on this route.
    ("include/syms.h", "\t\tchar *_n_nptr;      /* allows for overlaying */",
     "#ifdef LINK\n\t\tchar *_n_nptr;      /* allows for overlaying */\n#else\n\t\tint _n_nptr_lp64_unused;\n#endif"),
    # K&R-style atof declaration conflicts with the <stdlib.h> prototype.
    ("asm/lexical.h", "extern double atof( char *nptr );", "/* atof from <stdlib.h> */"),
]
for rel, old, new in TARGETED:
    p = root / rel
    s = p.read_text(encoding="latin-1")
    if s.count(old) != 1:
        raise SystemExit("targeted fix not applicable: %s: %r (found %d)" % (rel, old, s.count(old)))
    p.write_text(s.replace(old, new), encoding="latin-1")
cfg = root / "config.h"
s = cfg.read_text()
cfg.write_text(s.replace("#define SIZEOF_LONG 8", "#define SIZEOF_LONG 4"))
print("files=%d long=%d formats=%d" % (n_files, n_long, n_fmt))
