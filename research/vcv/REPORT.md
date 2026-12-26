# A7 — VCV Rack / Fundamental algorithm analysis

SHARC Lab research lane A7 · branch `lab/vcv` · base `aad6c51` · 26 December 2026

Scope: independent description of the signal-processing behaviour of the ten
priority VCV modules, the Rack engine conventions they rely on, likely SCOPE
atom equivalents, behavioural risks, and requirements for a native SHARC
implementation. Offline analysis only: no Rack build, no hardware, no
STUDIOPC contact. Reference models live in `reference-models/`.

## 0. Sources, pins and evidence notation

| Tag | Source | Pin |
|---|---|---|
| `F:` | VCV Fundamental, `master` | `ce3326407eb49ba188509b07912d58772b22e284` (2026-11-08, `plugin.json` version `2.6.5.rc1`, unreleased) |
| `F264:` | VCV Fundamental, tag `v2.6.4` (latest release tag) | `e0ade9a23a9b41124ea3f4ec9aa2cb0b98c2529e` |
| `R:` | VCV Rack, tag `v2.6.6` (= `HEAD` of `v2` default branch at clone time) | `061ccf63c1758599396ac1bb10d47345d9d34076` |
| `TR` | ADSP-21065L SHARC DSP Technical Reference | sha256 `2395faeb5375f76c399404f8222e67f296c55b2a2ec732d4d0b3b353c0814c69` |
| `CAT` | Private STUDIOPC catalog export `reference/dsp-catalog.json`, 24 Dec snapshot, 1,098 entries (untrusted metadata, planning input only) | sha256 `ae0c1ca0…eaf698` |
| `MAP` | Private 39-row Rack→SCOPE mapping `reference/fundamental.csv` (planning input) | sha256 `d39bd551…ae47d4e` |

Evidence classes follow SPEC.md. `DOC F:VCA-1.cpp:47` means: the statement is
read from that file and line at the pinned commit. `OBS CAT` means a field in
the catalog export (metadata only; it cannot establish a transfer function).
`TEST` refers to `reference-models` tests at the commit given in HANDOFF.md,
run with `LAB_JOBS=4 bash scripts/test.sh` (GCC 13.3.0, CMake 3.28.3,
Python 3.11 via `${Python3_EXECUTABLE}`; no seeds needed, all tests are
deterministic). `HYP` marks an assumption with its falsifying experiment.

Clones were made with `git clone --depth 50` into a scratch directory, read
as data, never built or executed. Diff between `F264` and `F` over `src/`
touches only `VCF.cpp` and `VCO.cpp` (DOC, `git diff --stat v2.6.4 HEAD -- src/`);
every other module below is identical in the released and master versions.
**Which Fundamental version the VCV-on-SCOPE host actually runs is unknown**
and must be recorded in every mismatch record (VCF/VCO differ materially).

### 0.1 Licence implications (DOC `F:LICENSE.md`, `R:LICENSE.md`)

* Fundamental source: © VCV, GPL-3.0-or-later. Rack source: GPL-3.0-or-later
  plus the "VCV Rack Non-Commercial Plugin License Exception" (GPLv3 §7) and a
  separate commercial option.
* Fundamental panel graphics: CC BY-NC-ND 4.0 (no derivatives, no commercial
  use). Rack Component Library graphics: CC BY-NC 4.0. VCV logo/icon may not
  be used in derivative works; the "VCV" name is a trademark.
* Consequences for a SHARC port:
  1. A native SHARC kernel that is a *translation* of Fundamental C++ (same
     structure, constants, approximation polynomials) is very likely a
     derivative work → it must be distributed under GPL-3.0-or-later with
     corresponding source. If the SCOPE module container or loader cannot be
     shipped alongside GPL source (e.g. proprietary SDK object files linked in),
     GPL compatibility must be checked before any distribution.
  2. Mathematical behaviour (equations, voltage laws, thresholds) is not
     protected by copyright; an implementation written from the independent
     descriptions in this report avoids copying expression. Short numeric
     constants that are behaviourally necessary (thresholds 0.1 V/1 V/2 V,
     base 50, 10000:1 time range) are facts of the interface. The polynomial
     coefficients of Rack's approximations (e.g. `exp2_taylor5`) are
     implementation choices — a SHARC port should derive its own
     approximations to a stated error bound instead of copying them.
  3. No VCV graphics, names or logos in SCOPE panels. Use neutral names
     (e.g. "Attenuverter 8", not "8vert") unless VCV agrees otherwise.
  4. This repository contains no VCV source or assets; the reference models
     are independent reimplementations from §2 text (quoted constants only,
     with citations).
* Not legal advice; a project-owner decision is needed before publishing any
  port (recorded as an open item in HANDOFF.md).

## 1. Rack engine and voltage conventions (apply to every module)

1.1 **Units.** Port values are binary32 volts. Conventions used by the
modules analysed: audio ±5 V (VCO/LFO outputs are `5 V × shape`,
DOC `F:VCO.cpp:758-761`, `F:LFO.cpp:161`), unipolar CV 0..10 V (VCA CV is
divided by 10 V and clamped, DOC `F:VCA-1.cpp:47`), pitch 1 V/oct with 0 V =
C4 = 261.6256 Hz (DOC `R:include/dsp/common.hpp:17`), gates and triggers
0/10 V (DOC `R:src/core/MIDI_CV.cpp:76,79`). There is **no output clipping**
anywhere in the engine except removal of non-finite values: each cable copies
`isfinite(v) ? v : 0` (DOC `R:src/engine/Engine.cpp:353-355,376-378`).
Voltages above ±10 V propagate unchanged (Mixer can produce 60 V,
TEST `refmodel.mixer`).

1.2 **Scheduling.** Each sample, all modules are stepped, then all cables
are copied (DOC `R:src/engine/Engine.cpp:452-458`). Every cable therefore
adds exactly **one sample of latency**; a chain of k modules has k samples of
delay. Stacked cables into one input are summed (DOC
`R:src/engine/Engine.cpp:385-417`). SCOPE graph latency must be measured and
compared against this, not against zero.

1.3 **Parameter changes.** A knob moved in the UI is smoothed in the engine
with a one-pole filter, λ = 60 s⁻¹ (DOC `R:src/engine/Engine.cpp:439-449`),
snapping when float granularity stops progress. Switches/buttons are not
smoothed. Inside modules, parameters are read per sample unless stated
(ADSR reads CV/params every 16 samples, §2.5).

1.4 **Edge detection.** Scalar Schmitt trigger: states LOW/HIGH/UNKNOWN,
initial UNKNOWN; event only on LOW→HIGH with `x >= high`; HIGH→LOW when
`x <= low` (both thresholds inclusive); from UNKNOWN it settles silently, so
an input already high at start does not fire (DOC
`R:include/dsp/digital.hpp:107-126`). The SIMD variant initialises to HIGH
and is behaviourally equivalent for this purpose (DOC
`R:include/dsp/digital.hpp:66-75`). Default thresholds 0/1 V; modules pass
their own (0.1/1, 0.1/2). Reimplemented in `vcvref.common.SchmittTrigger`
(TEST `refmodel.common`).

1.5 **Unpatched inputs.** `getPolyVoltage` on an unpatched input returns
0 V; `getNormalVoltage(v)` returns the module's normal `v` (DOC
`R:include/engine/Port.hpp:55-66`). Several modules use non-zero normals
(attenuverter 10 V, CV Mix 10 V, VCA-1 CV "normalled to full gain").

1.6 **Polyphony.** Up to 16 channels per cable; modules process in
`float_4` SIMD groups. SCOPE has no equivalent of a dynamic channel count;
the MAP plan treats voices as separate lanes. Mono is assumed everywhere below
unless noted.

1.7 **Build flags.** Rack is compiled with `-O3 -funsafe-math-optimizations`
(DOC `R:compile.mk:17`), so Rack outputs are not bit-reproducible across
compilers/CPUs; golden comparisons against Rack need tolerances, never bit
equality. (Lab code must not use fast-math, AGENTS.md.)

1.8 **exp2.** Rack's exponential pitch/rate conversion `exp2_taylor5` splits
x into integer and fraction, builds 2^floor(x) by writing the exponent field,
and multiplies by a degree-5 polynomial in the fraction; stated maximum
relative error 6e-6, exact at integers (DOC
`R:include/dsp/approx.hpp:112-132`). A native implementation needs:
float→int truncation, exponent insertion (SHARC `SCALB Fx BY Ry`,
DOC TR p. B-36) or `FIX`/`FLOAT` (DOC TR p. B-39, B-41), and ~5 multiply-adds.
Pitch error of 6e-6 relative ≈ 0.01 cent: inaudible, but **not bit-exact**;
golden tolerances must allow it.

## 2. Per-module analysis

Each subsection: model, conventions, parameter mapping, state, sample-rate
dependence, precision, cost, SCOPE candidates, risks, native requirements.
"Cost" counts scalar operations per sample per voice (M = multiply,
A = add/sub, C = compare/select).

### 2.1 Attenuverter — `8vert` (also `CVMix`, `Rescale`)

*Model.* y = g · x_eff, g ∈ [−1, 1] linear knob, default 0 (DOC
`F:8vert.cpp:26,50`). Row normalling: an unpatched row uses the input of the
nearest patched row above; with none above it uses a constant **10 V** —
only in channel 0, other poly channels are 0 V (DOC `F:8vert.cpp:35,40-42`).
So an unpatched 8vert is a ±10 V DC source per row. The display switches
between % and V units accordingly (DOC `F:8vert.cpp:64-84`); no DSP effect.
*Related.* CV Mix: three inputs normalled to 10 V, gains ∈ [−1, 1], summed
(DOC `F:CVMix.cpp:27,51-55`). Rescale: y = clamp(g·m·x + offset, min, max)
with g ∈ [−1, 1], multiplier m (context menu, default 1), offset ±10 V,
optional reflection at the limits (DOC `F:Rescale.cpp:48-51,71-117`).
*State.* None. *Sample rate.* Independent.
*Precision.* One binary32 multiply; exact for dyadic gains. Fixed-point
1.31 gain cannot represent +1.0 exactly (max 1 − 2⁻³¹) and cannot
represent −1.0 × −FS without overflow (HYP, depends on SCOPE format).
*Cost.* 1 M per row.
*SCOPE.* `LINVOL` (In, Vol sync, Vol range 0..2³¹−1 → non-negative gain only,
OBS CAT) + `SINVERT` for the sign; DC source for the 10 V normal (MAP lists
"calibrated constant source"). `ADDSAS` can add an async offset (Rescale).
*Risks.* (a) Signed gain: LINVOL alone cannot go negative (OBS CAT Vol min 0);
a sign switch makes a discontinuity at g = 0 unless crossfaded.
(b) 10 V normal requires knowing the SCOPE full-scale ↔ volt mapping.
(c) Gain law must be linear in knob position; any taper in the SCOPE control
path changes it (see mismatch record §4).
*Native.* mul; for the normal a constant register; for signed gain a
bipolar multiply (float `Fn = Fx * Fy`, DOC TR p. B-62; the fixed-point
multiplier forms are not needed if signals are float).
*Model.* `vcvref.attenuverter` (TEST `refmodel.attenuverter`).

### 2.2 VCA — `VCA-1` ("VCA") and `VCA` ("VCA-2", deprecated)

*VCA-1 model.* G = L if CV unpatched; else u = clamp(cv/10 V, 0, 1) and
G = L·u (linear, **default**) or G = L·u⁴ ("Exponential", context menu)
(DOC `F:VCA-1.cpp:28-29,45-51`; the switch labels are {Exponential, Linear}
with default value 1 = Linear, DOC `F:VCA-1.cpp:29`). y = G·x.
L ∈ [0, 1], linear knob, default 1. Note "exponential" is a quartic power
law, not an exponential: at u = 0.5 it is −24.1 dB, at u = 0.1 −80 dB.
*VCA-2 model.* Per channel G = L · clamp(cv_lin/10, 0, 1) ·
(50^clamp(cv_exp/10, 0, 1) − 1)/49; unpatched CV terms are 1 (DOC
`F:VCA.cpp:53-95`, base 50 at `:77`). The exp curve is 0 at 0 V,
(5√2 − 1)/49 ≈ 0.1239 (−18.1 dB) at 5 V, 1 at 10 V. Polyphony: a mono CV
applies to all channels; a poly CV per channel.
*State.* None (VCA-1 stores last gains for the meter only).
*Sample rate.* Independent. *Latency.* None inside the module.
*Precision.* binary32; the u⁴ law has dynamic range issues near 0
(u = 0.01 → 10⁻⁸): in 1.31 fixed point gains below 2⁻³¹ ≈ −187 dB vanish,
harmless. The 50^u law needs exp/pow: exp2(u·log2 50).
*Cost.* VCA-1 linear: 1 M + 1 M + clamp (2 C); quartic: +2 M. VCA-2:
exp2 (~8 ops) + 4 M.
*SCOPE.* `LINVOL` (linear law; In and Vol sync, OBS CAT), `EXPVOL` (In, Vol
sync, Slope async; OBS CAT). MAP marks VCA-1 "First" priority.
*Risks.* (a) Which law LINVOL implements and how Vol maps from volts
(full-scale scaling, unipolar clamp at 0 and 10 V) — **the first mismatch
record, §4**. (b) EXPVOL "Slope" is an unknown family; neither u⁴ nor
(50^u−1)/49 is implied. (c) Unpatched CV must be normalled to full gain
(= 10 V), not to 0. (d) CV above 10 V must clamp to unity, below 0 to zero;
Rack does **not** clamp the audio input or output.
*Native.* mul, min/max clamp (`Fn = MIN/MAX`, DOC TR p. B-47/B-48, or
`CLIP`, p. B-49), constant 0.1 scaling; exp2 for VCA-2.
*Model.* `vcvref.vca.vca1`, `vca2` (TEST `refmodel.vca`).

### 2.3 Mixer — `Mixer` ("Mix") and `VCMixer` ("VCA Mix"); also `Unity`

*Mix model.* y = s·L·Σᵢ xᵢ over six inputs, unpatched = 0 V; L ∈ [0, 1]
linear knob, default 1; invert (s = −1) and average (÷ max(1, #patched))
are context-menu options (DOC `F:Mixer.cpp:29,37-68`). Output channels =
max input channels.
*VCA Mix model.* Strip i: g_i = F_i² · w(cv_i), fader F ∈ [0, √2] so
gain ≤ 2 (+6 dB), w(cv) = max(0, cv/10) **without upper clamp**, optional
w⁴ (DOC `F:VCMixer.cpp:36-41,84-93`). Strip outputs carry the strip
signal; mix = M · Σ strips · w(mix_cv), M ∈ [0, 2] linear (DOC
`F:VCMixer.cpp:110-125`). Unpatched strip inputs contribute 0.
*Unity.* Two groups of six inputs summed, optional average by connected
count, inverted output, group link (DOC `F:Unity.cpp:32-75`).
*State.* None (VU meters only). *Sample rate.* Independent.
*Precision.* Summation of six ±5 V signals: binary32 headroom is unlimited
in practice; error ≤ 6 ulps. In fixed point a sum of 6 full-scale inputs
needs ~3 guard bits — **headroom is the main risk**.
*Cost.* Mix: 5 A + 1 M (+1 divide-by-constant per block for average).
VCA Mix: per strip 2–4 M, plus 4 A + 2 M for the mix.
*SCOPE.* `ADD6L` (6 sync inputs, async Gain, OBS CAT), `16MIX`, `ADD4L` +
`LINVOL` for VCA Mix, `ADD2L` for Unity (MAP).
*Risks.* (a) ADDnL Gain is async (OBS CAT): the master level is not
sample-accurate. (b) Headroom/saturation vs Rack's unbounded sum. (c) Average
mode needs the count of *patched* inputs — not observable on SCOPE without
graph knowledge. (d) Square-law faders and the unclamped CV (> 10 V → > 1)
of VCA Mix.
*Native.* add, mul, optional reciprocal of a small integer (table of 1/1…1/6;
no hardware divide: `RECIPS` gives an 8-bit seed, DOC TR p. B-42, Newton
steps needed).
*Model.* `vcvref.mixer.mix6`, `vcmixer` (TEST `refmodel.mixer`).

### 2.4 LFO — `LFO`

*Model.* Unclocked: f = 2^(p + c·k) Hz with knob p ∈ [−8, 10] (default 1 →
2 Hz), FM input c in V, FM attenuverter k ∈ [−1, 1]; clocked: base becomes
clock_freq/2 where clock_freq = 1/period measured between Schmitt events
(0.1/2 V), accepted only in [0.001, 1000] Hz (DOC `F:LFO.cpp:72-73,111-134`).
Phase φ in cycles: φ ← φ + min(f/fs, 0.5); φ ← φ − trunc(φ); reset Schmitt
(0.1/2 V) sets φ = 0 *after* the advance (DOC `F:LFO.cpp:142-149`).
Waveforms (×5 V), unipolar is the **default** (offset switch default 1,
DOC `F:LFO.cpp:55`): sine sin 2πφ (unipolar: sin 2π(φ−¼) + 1, starts at 0 V);
triangle 4|q − round(q)| − 1 with q = φ + ¼ (bipolar) or q = φ (unipolar, +1);
saw 2(q − round(q)) with q = φ (bipolar) or φ − ½ (unipolar, +1);
square ±1 by φ < pw, pw ∈ [0.01, 0.99] + PWM/10·k (DOC `F:LFO.cpp:151-195`).
Invert negates before the offset. No band-limiting (LFO use).
*State.* φ per voice, Schmitt states, clock timer.
*Sample rate.* Δφ = f/fs; clamp at 0.5 cycles/sample.
*Precision.* binary32 phase in [0, 1) has ulp 2⁻²⁴ ≈ 6e-8 in [½, 1). At the
slowest setting (p = −8 → 2⁻⁸ Hz) and 48 kHz, Δφ = 8.1e-8 ≈ 1.37 ulp, so each
increment in [½, 1) rounds to 1 ulp (−26.8 %) and in [¼, ½) to 3 half-size
ulps (+9.8 %). Strict binary32 emulation reaches only φ = 0.8747 after one
nominal period of 256 s, i.e. **≈ 12.5 % low frequency** (TEST
`refmodel.binary32`; full run `tools/binary32_effects.py`). Rack itself is
compiled with `-funsafe-math-optimizations` (DOC `R:compile.mk:17`), so its
exact rounding may differ, but the effect is inherent to binary32 phase:
HYP that Rack's LFO runs measurably slow at the bottom of its range; falsify
with a long Rack capture. A 32-bit integer (wrap-around) phase accumulator
avoids this on SHARC.
The round-half-even used by SIMD round (DOC
`R:include/simd/functions.hpp:185-186`) decides the saw value exactly at
φ = 0 (0 V vs 10 V in unipolar mode); TEST `refmodel.lfo` pins it.
*Cost.* exp2 (~8) + 2 A + per waveform 2–4 ops; sine needs a polynomial or
table (Rack uses an SSE sin of ~float precision).
*SCOPE.* `MLFO3` (sync f, async Sel/Gain/Gate/start phase, OBS CAT),
`TINYLFO` (async F, sine only).
*Risks.* Reset/gate are async on MLFO3 (OBS CAT) → reset jitter of up to one
control period; waveform phase alignment between outputs (Rack generates all
four from one φ simultaneously; MLFO3 has one output per instance → several
instances must share reset); unipolar default; 1 V/oct FM vs SCOPE frequency
units.
*Native.* exp2, phase add with wrap (integer add or `Fn = Fx − TRUNC`),
compare, sine polynomial (~6 M/A) or table + interpolation.
*Model.* `vcvref.lfo.LFO` (unclocked) (TEST `refmodel.lfo`).

### 2.5 ADSR — `ADSR`

*Model.* e ← e + (T − e)·λ·Δt per sample (forward Euler of a one-pole),
output 10 V·e (DOC `F:ADSR.cpp:150,156`). Attack: T = 1.2 and attack ends
when e ≥ 1 (DOC `F:ADSR.cpp:46,146,153`); decay: T = S while gate high;
release: T = 0. λ = 1/τ, τ(k) = 1 ms · 10000^k, k ∈ [0, 1] (1 ms .. 10 s)
(DOC `F:ADSR.cpp:43-45,118-120`); k = knob + CV/10·attenuverter, clamped
(DOC `F:ADSR.cpp:108-116`). Sustain S ∈ [0, 1] linear.
Attack duration from 0 to 1: t = τ·ln 6 ≈ 1.79 τ (continuous); decay/release
are exponential (63 % in τ, never exactly reaching target).
*Gate.* High when gate ≥ 1 V, **no hysteresis** (DOC `F:ADSR.cpp:134`);
rising gate starts attack; retrigger input uses a Schmitt trigger with
default thresholds 0/1 V and restarts attack only while the gate is high
(DOC `F:ADSR.cpp:136-143`). Push button forces the gate.
*Control rate.* λ and S are recomputed **every 16 samples** (DOC
`F:ADSR.cpp:83,95`, ClockDivider fires on the 16th call,
DOC `R:include/dsp/digital.hpp:249-256`) and are zero before the first
update: after reset the envelope is frozen for 15 samples (TEST
`refmodel.adsr`, `test_frozen_until_first_control_update`). CV modulation of
A/D/S/R is thus sampled at fs/16 (3 kHz at 48 kHz).
*State.* e, gate, attacking flag, Schmitt state, 3 λ + S per voice.
*Sample rate.* λΔt = 1/(τ fs); at 48 kHz the fastest segment has
λΔt = 0.0208 (stable; Euler is non-oscillating while λΔt ≤ 1). The discrete
pole 1 − λΔt differs from the exact exp(−λΔt) by < 0.02 % at 48 kHz:
segment times scale with fs only through this approximation.
*Precision.* Release toward 0 is relative and does not stall in binary32.
Decay toward a non-zero sustain does: the update vanishes once
|S − e|·λΔt < ½ ulp(e). For τ = 10 s at 48 kHz and S = 0.5, strict binary32
Euler stalls at e = 0.51431, i.e. **0.143 V above the sustain level**
(after 34 s), matching the estimate ulp(e)/(2λΔt) (TEST `refmodel.binary32`
for τ = 1 s; `tools/binary32_effects.py` for τ = 10 s). Rack has no snap in
this loop (unlike `ExponentialFilter`, DOC `R:include/dsp/filter.hpp:79`).
A SHARC port should use 40-bit extended float (DOC TR p. C-4) or fixed point
with guard bits for the envelope state, and must decide whether to
reproduce the stall (Rack-faithful) or not.
*Cost.* 3 A + 2 M + 3 C per sample; every 16 samples 3 × pow (exp2) per voice.
*SCOPE.* `ADSR-EG5` (Gate and A/D/S/R async, Slope async, 2 outputs:
`ESYN` async and `out` sync; OBS CAT). MAP: "Output index 1 is synchronous".
*Risks.* (a) Check output type and index first (SPEC: "Check ADSR-EG5 output
type and index"); OBS CAT lists output 0 `ESYN` async, output 1 `out` sync.
(b) Gate async → onset jitter (control-rate quantised). (c) Curve shape:
Rack attack is an exponential toward 1.2 (concave), decay/release exponential;
EG5 "Slope" may be linear/exponential — unknown. (d) Time law 1 ms·10⁴ᵏ vs
SCOPE parameter units. (e) Retrigger semantics and minimum gate length.
*Native.* mul, add, compare, select; exp2 at control rate; per-voice state
(5 words).
*Model.* `vcvref.adsr.ADSR` including the 16-sample control schedule (TEST
`refmodel.adsr`).

### 2.6 VCO — `VCO`

*Common model.* f = 261.6256 Hz · 2^(p/12 + V_oct + c·k) in exponential FM
mode; linear FM adds 261.6256·c·k Hz after the exponential (DOC
`F:VCO.cpp:722,739-749`); knob p ∈ [−76, 76] semitones (DOC `F:VCO.cpp:694`);
f clamped to [0, fs/2]. Pulse width = knob + PW CV/10·k, clamped [0.01, 0.99].
Outputs ×5 V.
*Master (`F`, unreleased).* Phase φ ∈ [0, 1), Δφ = clamp(f/fs, 0, 0.49)
(DOC `F:VCO.cpp:410`); naive shapes sqr = ±1 by φ < pw, saw = 2·frac(φ+½) − 1,
tri = 1 − 4·min(|φ − ¼|, 1¼ − φ), sin = 9th-order odd polynomial in 2φ − 1
(max abs error 6.5e-6, DOC `F:VCO.cpp:6-16,627-640`). Discontinuities are
corrected by minBLEP (steps) and minBLAMP (slope changes) with Z = 16
zero crossings, 16× oversampled table, linear interpolation, inserted at the
exact sub-sample crossing time (DOC `F:VCO.cpp:226-313,356-358,448-495`).
Hard and soft sync on a rising zero crossing of the sync input (no Schmitt;
sub-sample position −s₀/(s₁−s₀), DOC `F:VCO.cpp:512-517`). All outputs pass a
one-pole DC-blocking high-pass at 20 Hz (DOC `F:VCO.cpp:383,600-619`).
*Release (`F264`).* Different engine: Δφ ≤ 0.35, `MinBlepGenerator`, "analog"
shaping with a rational `expCurve` for saw/triangle, Padé sine, square
high-passed at 20 Hz and scaled ×0.95 (DOC `F264:VCO.cpp:9-25,62,166-229,325`).
The two versions are **not waveform-compatible**.
*State.* φ, sync direction, last sync, last square state, 4 × 32-sample
minBLEP ring buffers, 4 DC filter states — ~140 words per voice.
*Sample rate.* Δφ = f/fs, minBLEP is defined in samples, DC filter cutoff
20/fs (approximate rational mapping, DOC `F:VCO.cpp:49-52`).
*Precision.* binary32 phase: at 48 kHz and 20 Hz, Δφ ≈ 4.2e-4, frequency
error from phase rounding ~1e-4 relative (0.2 cent) — acceptable; a 32-bit
integer accumulator is better. exp2 relative 6e-6.
*Cost.* Without discontinuities ~30 ops/sample/output; each crossing adds a
32-tap multiply-add into the buffer (≈ 64 ops), i.e. at most a few per sample.
*SCOPE.* `MMOSC6`, `MMOSC6SE` (with sync), `MMOSC6ME` (sync out); one waveform
per instance via async Sel (OBS CAT).
*Risks.* Aliasing (unknown SCOPE band-limiting), 1 V/oct calibration at the
SCOPE f input, phase coherence among four outputs needs one instance per
waveform with a common sync, DC filter at 20 Hz (master), sync semantics
(soft sync = direction reversal, not a SCOPE convention), version ambiguity.
*Native.* exp2, phase accumulator, compare, select, polynomial sine, minBLEP
table (16×36 floats ×2 ≈ 1.2 k words), per-voice circular buffer, a divide
for the crossing sub-sample position (reciprocal via RECIPS + 2 Newton steps,
DOC TR p. B-42).
*Model.* None in this lane (out of the requested minimum; band-limited
behaviour needs a spectral test design first).

### 2.7 VCF — `VCF`

*Common.* Cutoff f_c = 261.6256 Hz · 2^(10k − 5 + c·k_cv) (knob k, backwards
compatible scaling, DOC `F:VCF.cpp:277-284,322-324,352-353`); input scaled
by 1/5 V and multiplied by drive gain (1 + d)⁵, d ∈ [−1, 1] (gain 0…32,
DOC `F:VCF.cpp:288-292,333-340`); resonance r ∈ [0, 1] mapped to 10 r²
feedback (DOC `F:VCF.cpp:347-349`); ±1e-6 uniform noise added to bootstrap
self-oscillation (DOC `F:VCF.cpp:343`, **non-deterministic**: any golden
comparison must remove or seed it); outputs ×5 V; LP and HP.
*Master (`F`).* 4-pole transistor-ladder model, 2× oversampled with a
polyphase IIR half-band (two 3-section allpass branches), trapezoidal
integrators with per-stage tanh slopes linearised once per sample, input
tanh with clamp to [−4, 4], outputs soft-clipped to ±2 (±10 V) by
2·tanh(v/2); HP is the binomial combination of input and poles; cutoff
prewarped by a rational tan; per-pole f_c clamped to 0.499·fs (DOC
`F:VCF.cpp:62-241,353`).
*Release (`F264`).* Nonlinear ODE ladder integrated with one RK4 step per
sample, clip(x) = Padé tanh with clamp ±3, cutoff clamped to [1 Hz, 0.18 fs],
HP formula differs (DOC `F264:VCF.cpp:7-61,174`). Materially different
responses (the master commit log calls the released HP formula broken,
DOC `git log 581d54a`).
*State.* Master: 4 integrator states + 4 previous outputs + 3×(2×3) allpass
states ≈ 26 words per voice.
*Sample rate.* g = tan(π f_c/(2 fs)) at the oversampled rate; resonance and
drive are rate-independent; the half-band filter is defined relative to fs.
*Precision.* binary32 adequate; the trapezoidal solver needs 4 divides per
oversampled step (8 per sample) → reciprocal approximations on SHARC.
*Cost.* Master ≈ 150–200 ops/sample/voice including 2× oversampling, 8
divides, ~12 rational tanh evaluations.
*SCOPE.* `MMF12S` (2-pole, sync CF, async Res, OBS CAT), `MMF2PSR4`
(2-pole, async Res). Both are 12 dB/oct; Rack is 24 dB/oct ladder with
LP/HP only (no BP).
*Risks.* Slope mismatch (12 vs 24 dB/oct) cannot be fixed by mapping; two
cascaded 2-pole sections approximate but do not reproduce the ladder's
resonance/feedback topology. SPEC: distinguish cutoff (sync) and resonance
(async) update rates on MMF12S. Drive/saturation, self-oscillation amplitude,
version ambiguity.
*Native.* mul/add, reciprocal (RECIPS + Newton), clamp, rational tanh, tan
approximation, half-band allpass, state memory.
*Model.* None in this lane.

### 2.8 Sample & Hold — `Process` (S&H, T&H, H&T) and `SHASR`

*Process model.* Gate with hysteresis: rises at ≥ 2 V (or button), falls at
≤ 0.1 V (DOC `F:Process.cpp:107-126`). Rising edge: sample₂ ← sample₁,
sample₁ ← x, hold ← x; falling edge: hold ← x. Outputs: S&H 1 and 2 are the
sampled values **passed through the shared slew limiter** (§2.9);
T&H = hold while high else x; H&T = x while high else hold (DOC
`F:Process.cpp:128-155`). The number of channels follows the *signal*
input; with no signal patched the module outputs nothing (DOC
`F:Process.cpp:85`).
*SHASR model.* Eight stages, Schmitt per row with thresholds 0.1/1 V (DOC
`F:SHASR.cpp:67`); an unpatched trigger reuses the event of the row above
(one clock shifts the whole register), a patched trigger starts a new
section; on an event, row i takes its input if patched, else the value row
i−1 held *before* this sample (row 0: 0 V, or a uniform random 0…10 V when
"Randomize" is on — not deterministic, not modelled); Clear zeroes all;
Push = trigger row 0 (DOC `F:SHASR.cpp:57-97`). Values persist in the patch
(DOC `F:SHASR.cpp:104-110`).
*State.* Process: 2 samples, hold, gate state, on-time, 4 slew states.
SHASR: 8 values + 8 Schmitt states.
*Sample rate.* Event detection per sample; only the slew depends on fs.
*Precision.* Sampled values are copied exactly. Rack samples on the
*same sample* the threshold is crossed (zero latency inside the module, one
cable sample outside).
*Cost.* ~5 C + copies; SHASR ~8 × (2 C + 1 copy).
*SCOPE.* `SAHOLD` (SIn and SaTr sync; async trigger level and edge
selectors, OBS CAT). MAP: SHASR → 8 × SAHOLD with shared edge.
*Risks.* Threshold/hysteresis values (SAHOLD level is an async parameter;
Rack uses 2 V/0.1 V on Process and 1 V/0.1 V on SHASR); edge polarity; the
shift order (old value must move exactly one stage per event — requires
reading all stages before writing, or processing from the last stage up);
S&H outputs slewed in Process; start-up (no event if trigger high at start).
*Native.* compare, select, copy; Schmitt state as a flag per row.
*Model.* `vcvref.sample_hold.ProcessSH`, `SHASR` (TEST `refmodel.sample_hold`).

### 2.9 Slew limiter — `Process` (Slew, Glide); `Rescale` is not a slew

*Model.* Linear (constant-rate) slew, same rate up and down:
y ← y + clamp(x − y, −R/fs, R/fs) (DOC `F:Process.cpp:4-18,104,138`).
Rate R = 2^−(p + c) V/s with knob p = log₂(seconds per volt) ∈
[log₂ 1 ms, log₂ 10 s] and slew CV c in volts (1 V doubles the time); the
hard-left knob position means *no slew* (DOC `F:Process.cpp:71,88-103`).
R is computed with `exp2_taylor5(30 − p − c)/2³⁰`, an offset that keeps the
fast approximation in its exact-integer regime (DOC `F:Process.cpp:102`).
Slew output: while the gate is high it follows x exactly; glide output slews
only when the gate has been high for more than 1 ms (legato), jumping
otherwise (DOC `F:Process.cpp:132-148`). The 1 ms timer accumulates
binary32 sample periods: at 48 kHz the threshold is crossed on the 49th
high sample, not the 48th (TEST `refmodel.binary32`, strict binary32
emulation; Rack-side confirmation needs a capture, HYP).
*State.* y per filter, on-time. *Sample rate.* Step = R/fs.
*Precision.* For long slews (10 s/V at 48 kHz → step 2.08e-6 V) binary32
in [8, 16) V has ulp 9.5e-7, so each step there rounds to 2 ulp (−8.4 %);
a full 0 → 10 V ramp takes 5.2 % longer than nominal (TEST
`refmodel.binary32`; `tools/binary32_effects.py`). A fixed-point or 40-bit
extended accumulator avoids it (DOC TR p. C-4; record the mode assumption).
*Cost.* 2 A + 2 C (+ exp2 when R is modulated).
*SCOPE.* No dedicated slew atom in MAP; candidates `MAXMIN`+feedback or
"glide" parameters of other atoms — **likely a missing primitive** (route 2
in SPEC).
*Risks.* Linear vs exponential (RC) slew — many hardware "slew" modules are
RC-type; Rack's is linear. Rate law and the "no slew" endpoint.
*Native.* sub, min, max (or `CLIP Fx BY Fy`, DOC TR p. B-49), add; exp2 for
CV.
*Model.* `vcvref.slew.SlewLimiter` (TEST `refmodel.slew`).

### 2.10 MIDI-to-CV — Rack Core `MIDI_CV`

*Model.* Pitch = (note − 60 + PB·range)/12 V (C4 = note 60 = 0 V), range
default 2 semitones but **0 when loading a patch without the key** (DOC
`R:include/dsp/midi.hpp:340,708-711`, `R:src/core/MIDI_CV.cpp:107-109`).
PB = clamp(raw/8191, −1, 1) with raw ∈ [−8192, 8191] (asymmetric: −8192
clamps to −1) (DOC `R:include/dsp/midi.hpp:368-369,444-449`). Gate 10 V;
velocity and aftertouch v/127·10 V; mod wheel m/127·10 V; pitch wheel output
PB·5 V (DOC `R:src/core/MIDI_CV.cpp:75-88`). Pitch and mod wheel are smoothed
with an exponential filter λ = 30 s⁻¹ (τ ≈ 33 ms) when "smooth" is on
(default), Euler-updated per sample with snap-to-target at float granularity
(DOC `R:include/dsp/midi.hpp:341,343,366-383`, `R:include/dsp/filter.hpp:76-80`).
Retrigger, clock, clock/N, start, stop, continue are 1 ms pulses (pulse
generator keeps the longer of overlapping pulses, DOC
`R:include/dsp/midi.hpp:490-507,592`, `R:include/dsp/digital.hpp:167-195`).
Polyphony modes rotate/reuse/reset/MPE; sustain pedal holds gates.
*State.* Per channel note, gate, velocity, aftertouch, filters, pulses;
note stack for mono priority.
*Sample rate.* Filters and pulse lengths are in seconds (rate-independent
behaviour, per-sample Euler). MIDI messages are applied at block/sample
granularity of the host driver (timestamps; jitter outside this analysis).
*Precision.* Trivial; pitch 1/12 V steps are exact only to binary32
(1/12 is not dyadic).
*SCOPE.* No direct atom in MAP (MIDI handled by SCOPE's own MIDI system or
host); likely host-side or a SCOPE MIDI module — out of scope for DSP port.
*Risks.* Pitch-bend range default and the patch-load quirk; smoothing on
pitch bend (adds ~33 ms lag); gate/retrigger pulse widths (1 ms ≈ 48
samples).
*Native.* Mostly control-rate logic; per-sample smoothing = 1 M + 2 A.
*Model.* None (event parsing is host-side; formulas above are sufficient).

## 3. Cross-cutting requirements for a native SHARC implementation

| Need | Modules | SHARC support (DOC TR) | Notes |
|---|---|---|---|
| float multiply/add | all | `Fn = Fx * Fy` p. B-62; extended format p. C-4 | binary32 or 40-bit extended; record RND32 mode |
| min/max/clip | VCA, slew, LFO, Rescale | `MIN`/`MAX` p. B-47/48, `CLIP` p. B-49 | 1 cycle each |
| exp2 | VCO, VCF, LFO, ADSR, slew CV, VCA-2 | `FIX`/`FLOAT` p. B-39/41, `SCALB` p. B-36 + polynomial | write own polynomial, state error bound |
| reciprocal / divide | mixer average, VCF, VCO crossings | `RECIPS` 8-bit seed p. B-42 (+ Newton), `RSQRTS` 4-bit seed p. B-44 | no hardware divide |
| tanh / soft clip | VCF | rational approximation via RECIPS | clamp input range first |
| sine | LFO, VCO | polynomial or table | phase-to-amplitude |
| phase accumulator | LFO, VCO | 32-bit integer ALU wrap | better than float phase |
| Schmitt / compare | S&H, LFO reset, ADSR retrig | compare + conditional | 1 flag word per detector |
| state memory | ADSR 5, S&H 8–16, VCF ~26, VCO ~140 words/voice | DM | |
| control-rate scheduling | ADSR (÷16), MIDI | counter | SCOPE async params arrive at an unknown rate |

The simple modules (attenuverter, VCA, mixer, S&H, slew, LFO, ADSR) need
fewer than ~30 ops per voice-sample; even at 48 kHz × 16 voices they are
small relative to a 60 MIPS ADSP-21065L (HYP until the clock rate is
confirmed per board).

## 4. First mismatch record (draft) — LINVOL vs Rack VCA / attenuator gain

Draft for the coordinator (SPEC "Behavioral track"). Fields marked TODO need
an authorised measurement (G5) or the actual implementation issue.

| Field | Value |
|---|---|
| Record id | MM-001 (draft) |
| Rack revision | Rack `v2.6.6` `061ccf6`; Fundamental `e0ade9a` (v2.6.4) and `ce33264` (master) — identical for VCA-1, VCA, 8vert (§0) |
| Rack module / params | `VCA-1`: LEVEL ∈ [0, 1] (default 1), response Linear (default) / Exponential (u⁴); CV IN; `8vert` row gain ∈ [−1, 1] |
| Intended behaviour | y = L·clamp(cv/10 V, 0, 1)·x (linear), y = L·x with CV unpatched; 8vert y = g·x (signed) |
| SCOPE atom | `LINVOL` ("Linear Volume Attenuator", inputs `In` sync, `Vol` sync with range 0..2³¹−1, output `Out` sync; OBS CAT). Pad indices: TODO (from the actual graph export) |
| Gain hypothesis | HYP-L1: Out = In·Vol/2³¹ in 1.31 fractional arithmetic, i.e. gain ∈ [0, 1 − 2⁻³¹], linear in Vol. Falsify: Vol sweep below |
| Alternative hypotheses | HYP-L2: Vol is squared/tapered (dB law) in the atom; HYP-L3: the control path (VCV-on-SCOPE bridge) maps the Rack knob or CV non-linearly before Vol; HYP-L4: Vol is block-rate despite the `sync` flag |
| Wiring | Rack: DC/test source → VCA-1 IN, CV source → CV, OUT → capture. SCOPE: test source → LINVOL In, calibrated constant/ramp → Vol, Out → muted capture path. TODO exact pads |
| Raw control values | Vol codes {0, 2²⁹, 2³⁰, 3·2²⁹, 2³¹−1} (0, ¼, ½, ¾, ≈1 FS); Rack CV {0, 2.5, 5, 7.5, 10} V. Map: TODO, requires the bridge's volt↔code scaling |
| Smallest discriminating stimulus | DC input x = +½ FS (and −½ FS for sign) held 4,800 samples, Vol stepped through the five codes at known sample indices (events.json). Linear law predicts y/x = {0, ¼, ½, ¾, 1}. The u⁴ law predicts {0, 0.0039, 0.0625, 0.316, 1}; a square law {0, 0.0625, 0.25, 0.5625, 1}. At Vol = ½ the laws differ by ≥ 0.25 relative (≥ 12 dB vs quartic) — one sample at one code discriminates. The −½ FS run tests sign preservation. A Vol step tests update rate: sync ⇒ new gain on the same (or fixed-latency) sample; async ⇒ delayed/jittered |
| Sample rate | 48 kHz (OBS STUDIOPC runtime) |
| Event schedule | Vol changes at sample 0, 960, 1920, 2880, 3840 (20 ms segments), input constant; repeat ≥ 3 trials with offsets shifted by 1..7 samples |
| Expected | Rack VCA-1 linear, from `vcvref.vca.vca1` golden: CV 5 V ⇒ y = 0.5 x (−6.02 dB); CV 10 V ⇒ y = x; CV ≥ 10 V ⇒ clamp at x; CV ≤ 0 ⇒ 0 |
| Observed | TODO (no measurement in this lane; G5 needs a studio operator) |
| Tolerance proposal | Digital loopback (no converters): |y − G·x| ≤ 2⁻²⁰ FS (≈ −120 dBFS), which covers 1.31 product rounding (2⁻³¹), binary32 rounding of Rack (2⁻²⁴ relative) and a 24-bit capture path (2⁻²³). Analog path: ±0.05 dB gain error and ≤ −80 dBFS offset, decided before collection. Latency is measured independently and removed before comparison |
| Discrepant sources | MAP says "Normalize unpatched CV and calibrate linear and exponential laws" — consistent with this record; no SCOPE-side transfer-function documentation available (metadata cannot establish it, SPEC) |
| Next action | Coordinator: obtain the actual implementation issue (if any) and the graph/pad indices; operator: run the stimulus above under G5 rules |

Related checks to schedule after MM-001: EXPVOL `Slope` family vs u⁴ and
(50^u−1)/49 (VCA-2); ADSR-EG5 output index/type before any timing comparison;
MMF12S cutoff (sync) vs resonance (async) update rates.

## 5. Summary of behavioural risks for SCOPE mapping (ranked)

1. **Volt ↔ SCOPE full-scale scaling** is undocumented; every gain, DC normal
   (10 V) and threshold (0.1/1/2 V) depends on it. Catalog pins show both
   int32 full-scale ranges and binary32 ±1.0 bit patterns (OBS CAT: e.g.
   min −1082130432 = 0xBF800000, max 1065353216 = 0x3F800000 on some
   type-2 pins), so atoms may mix fixed and float conventions (HYP).
2. **Sync vs async controls**: Rack applies every control per sample; many
   SCOPE controls (ADDnL Gain, MLFO3 Gate, ADSR-EG5 Gate and times, SAHOLD
   thresholds, MMF12S Res) are async (OBS CAT) → latency and jitter.
3. **Headroom/saturation**: Rack never clips (only NaN/Inf → 0); fixed-point
   sums and gains will saturate or wrap.
4. **Gain laws**: VCA-1 linear default, "exponential" = u⁴, VCA-2 =
   (50^u−1)/49, VCA Mix faders square law up to +6 dB with unclamped CV,
   8vert signed. Each needs explicit calibration; LINVOL is unsigned.
5. **Version ambiguity** for VCF/VCO (release ≠ master), and VCF noise
   injection (non-deterministic).
6. **Event semantics**: thresholds and hysteresis differ by module (ADSR gate
   1 V no hysteresis; Process 2/0.1 V; SHASR 1/0.1 V; LFO 2/0.1 V); no event
   when high at start; ADSR control rate ÷16 and 15-sample start-up freeze.
7. **Latency**: Rack has one sample per cable; compare with measured SCOPE
   graph latency.
8. **Missing primitives**: linear slew limiter, 24 dB ladder, minBLEP VCO
   behaviour likely have no exact SCOPE equivalent (route 2 candidates).

## 6. Open uncertainties

* Installed Rack/Fundamental versions on the VCV-on-SCOPE host (VCF/VCO).
* SCOPE numeric format per pin type (fixed 1.31 vs float), volt scaling,
  async control update rate.
* Whether the VCV-on-SCOPE bridge applies its own tapers to knob values.
* Binary32 effects in §2.4, §2.5, §2.9 are established for strict IEEE
  binary32 arithmetic only (`vcvref.binary32`); Rack's own builds use
  unsafe-math and may round differently — confirm with Rack captures if a
  mismatch depends on them.
