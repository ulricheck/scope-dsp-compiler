# SPDX-License-Identifier: GPL-3.0-or-later
# Behaviour model after VCV Fundamental (© VCV, GPL-3.0-or-later); see reference-models/NOTICE.md.
"""Print binary32 effect figures quoted in research/vcv/REPORT.md (long runs, ~1 min).

Usage: python3 -I -B reference-models/tools/binary32_effects.py
Deterministic; no inputs. Not part of CTest because of run time.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from vcvref.binary32 import (euler_stall, legato_onset_samples, phase_after, predicted_stall_gap,
                             slew_ramp_samples, slew_step_error)

FS = 48000.0


def main() -> None:
    print(f"legato onset @48k: {legato_onset_samples(FS)} high samples (nominal 48)")
    print(f"slew 0.1 V/s step error @9.5 V: {slew_step_error(9.5, 0.1, FS):+.4f}")
    n = slew_ramp_samples(10.0, 0.1, FS)
    print(f"slew 0->10 V @0.1 V/s: {n} samples vs ideal {int(10 / 0.1 * FS)} ({n / (10 / 0.1 * FS) - 1:+.4f})")
    e, k = euler_stall(1.0, 0.5, 10.0, FS)
    print(f"ADSR decay tau=10 s toward 0.5: stalls at e={e:.7f} (gap {e - 0.5:.5f}, predicted "
          f"{predicted_stall_gap(0.5, 10.0, FS):.5f}) after {k / FS:.1f} s")
    e, k = euler_stall(1.0, 0.0, 10.0, FS, limit=int(400 * FS))
    print(f"ADSR release tau=10 s toward 0: e={e:.3e} after {k / FS:.1f} s (no stall before limit)")
    p, w = phase_after(256.0, 2.0 ** -8, FS)
    print(f"LFO 2^-8 Hz after one nominal period (256 s): phase {p:.4f}, wraps {w}")


if __name__ == "__main__":
    main()
