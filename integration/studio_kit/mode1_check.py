"""Check the studio T2b mode1 table (lab.studio.mode1.v1, OBS) against contract v0.11 (D-033).

Every read must give the same word in both slot halves and across loads. The bits contract v0.11 requires to
be 0 (BR8, BR0, ALUSAT, TRUNC: mode1_required_zero 0x0000A003) must be 0, and RND32 (bit 16) must be 0
(finding R1). The full word is also pinned, so a change on the card shows up as a failure here.
Usage: mode1_check.py TABLE [EXPECTED_HEX8]
"""
import sys

REQUIRED_ZERO, RND32 = 0x0000A003, 0x00010000
words = []
for line in open(sys.argv[1]):
    if not line.startswith("#") and line.strip():
        words += [int(w, 16) for w in line.split("\t")[2:4]]
want = int(sys.argv[2], 16) if len(sys.argv) > 2 else None
fail = []
if len(words) < 2 or len(set(words)) != 1:
    fail.append("reads differ or missing: %s" % ["%08x" % w for w in words])
for w in set(words):
    if w & REQUIRED_ZERO:
        fail.append("MODE1 %08x has required-zero bits %08x set" % (w, w & REQUIRED_ZERO))
    if w & RND32:
        fail.append("MODE1 %08x has RND32 set (contradicts R1)" % w)
    if want is not None and w != want:
        fail.append("MODE1 %08x differs from the pinned %08x" % (w, want))
print("mode1 reads %d, words %s: %s" % (len(words), sorted("%08x" % w for w in set(words)), "FAIL" if fail else "PASS"))
for f in fail:
    print("FAIL", f)
sys.exit(1 if fail else 0)
