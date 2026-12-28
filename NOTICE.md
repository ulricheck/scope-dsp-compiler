# SHARC Lab — licence and notices

Copyright (C) 2026 Ulrich Eck and the SHARC Lab contributors.

This program is free software; you can redistribute it and/or modify it under the terms of the GNU
General Public License as published by the Free Software Foundation; either version 2 of the License,
or (at your option) any later version (SPDX: `GPL-2.0-or-later`, D-035). The full text is in `COPYING`.

This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY; without even the
implied warranty of MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU General Public License
for more details.

## Not affiliated

- SHARC is a trademark of Analog Devices, Inc.
- Pulsar, Scope and the related product names belong to their owners (Creamware, Sonic Core).
- SHARC Lab is not affiliated with or endorsed by any of them. The names are used only to say which
  hardware and software this project works with.

## What this repository does not contain

- **Vendor material:**
  - no Analog Devices manual, VisualDSP++ file or licence;
  - no Creamware or Sonic Core DSP module (`.dsp`), DSP OS image, project file or SDK material.
  - The manuals are cited by title and page and pinned by hash in `manuals.sha256`; they are not
    bundled.
- **No protection or licence-unlock code.** The module descrambler of the snd-pulsar driver is
  deliberately left out (AGENTS.md).
- **No GPL code from other projects:** no snd-pulsar code, and no g21k (Analog Devices' GPL SHARC
  toolchain) sources or patches.
  - Both are used only as separate, unmodified external programs, run as test oracles from checkouts
    outside this repository.
  - Fixtures produced by running them are program output for this project's own inputs.

## Third-party facts

Instruction encodings, register and MODE1 bit numbers, and the module container and loader behaviour are
technical facts. They were taken from the public ADI documentation (cited by page), from the GPL
snd-pulsar driver (DOC-3P, pinned commits), and from this project's own measurements on the owner's
hardware (HARDWARE-VALIDATION.md). Each source is named where the fact is used.
