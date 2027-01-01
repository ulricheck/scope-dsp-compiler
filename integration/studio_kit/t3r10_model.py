"""Standalone model of the T3 round 10 output-pairs check (module/OUTPUT-PAIRS.md s.6, D-055), written from the pin's
arithmetic in OUTPUT-PAIRS.md s.1 and the kernels' sources; it does not use lab::v17, the module writer or the pin.

kout3 (module/kernels/kmod/kout3.s): c += d each sample (c = 0 in the image), y0 = c, y1 = 2c, y2 = 3c, each stored
with DM(_out<j>, I7). kread (kread.s): y = DM(x, I7). On DSP 3 the chain runs in load order: reader-before, kout3,
reader-after; both readers' input 0 is linked to kout3's sync output 1 (its local word; no slot).

Sample n (I7 = n & 1; c(n) = d (n + 1), kout3's counter after sample n):
- reader after kout3: y1 of the same sample, 2 c(n) (delay 0; run C, the control);
- reader before kout3, default layout: it reads word 5 + 1 + I7(n), last written in sample n - 1 by the neighbour,
  y0 on I7 = 0 samples (c(n - 1)) and y2 on I7 = 1 samples (3 c(n - 1)) (run A);
- reader before kout3, --output-pairs: output 1 owns words 7 and 8, so it reads y1 of sample n - 2, 2 c(n - 2)
  (delay 2; run B).
"""
M32 = 0xFFFFFFFF


def c_after(n, d=1):
    """kout3's counter after sample n."""
    return d * (n + 1) & M32


def reader_after(n, d=1):
    return 2 * c_after(n, d) & M32


def reader_before(n, layout, d=1):
    if layout == "pairs":
        return 2 * c_after(n - 2, d) & M32 if n >= 2 else 0
    if layout != "default":
        raise ValueError(layout)
    if n < 1:
        return 0
    return c_after(n - 1, d) if n & 1 == 0 else 3 * c_after(n - 1, d) & M32


def sequences(samples, layout, d=1):
    """(reader-before, reader-after) for samples 0 .. samples - 1."""
    return ([reader_before(n, layout, d) for n in range(samples)], [reader_after(n, d) for n in range(samples)])
