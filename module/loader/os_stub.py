"""Synthetic stand-in for a DSP OS image, for offline link checks only.

The real OS images (puls2os<n>.21k) are proprietary and are never embedded or
required (runtime REPORT D3). Link-time symbol values below are the puls2os0
values documented by upstream (DOC-3P, snd-pulsar docs/module_loading.md
@ ff06f21: `_null` 0xC514, `ret_sync` 0x8192, `_firstsync` 0xC406,
`_firstasync` 0xC405, `_firstmod` 0xC404, `wclk` 0xC400; reuse of these
constants approved by D-010). The reserved ranges are SYNTHETIC: they only
need to cover those symbols. Real images reserve more (heap free counts in
module_loading.md §1.4), so real placement addresses differ.
"""
OS_PM_RESERVED = (0x8000, 0x0200)     # (base, words): covers ret_sync
OS_DM_RESERVED = (0xC400, 0x0120)     # covers wclk, list heads and _null
OS_SYMBOLS = {                        # name -> (space, absolute address)
    "wclk": ("DM", 0xC400),
    "_firstmod": ("DM", 0xC404),
    "_firstasync": ("DM", 0xC405),
    "_firstsync": ("DM", 0xC406),
    "_null": ("DM", 0xC514),
    "ret_sync": ("PM", 0x8192),
}
DSP_INDEX = 1                         # DSP1 of the Pulsar II (A-5); only affects the sync-block base
COMM_BASE, TCB_SPAN = 0xC080, 0x20    # DOC-3P pulsar_modules.py:45-46 (ff06f21); per driver: reimpl_check.SYNC_SPAN
