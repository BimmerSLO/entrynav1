# EntryNav1 SSH unlock

Automated SSH-enable procedure for the first-generation BMW/MINI **EntryNav1**
(`HU_ENTRYNAV`, ARMv7 Linux). It was developed and verified on a bench unit with
software 130.026.001.

> **Status:** the underlying full procedure was executed successfully on our bench unit on
> 2026-12-29. This repository packages that procedure into one CLI. The CLI's EVFS **builder**
> has been tested on the stock image; the complete new CLI has not yet been re-run on a unit
> from start to finish, because the unit was offline when the package was prepared.
>
> **This is not a supported BMW procedure.** It erases and rewrites the EVFS. Use it only on
> your own bench hardware, with a known-good recovery path. No warranty.

## What it does

There are two parts:

1. **Temporary root window.** Flash an EVFS image in which
   `/bin/debug_mode_manager-3.9.0` forces `check_debug_mode()` to return debug (0). The unit
   then starts `sshd` after a reset. This modified file violates the FIS integrity record.
2. **Persistent, FIS-clean state.** In that temporary root shell, write the two-byte debug
   switch `/var/opt/firewall/switch = 04 86`, restore the **original**
   `/bin/debug_mode_manager-3.9.0` bytes, and reboot. The unmodified binary reads the switch
   at boot, selects debug mode, and starts `sshd`. No FIS record is changed.

The long-lived state is therefore:

| Item | Value |
|---|---|
| EVFS binary | original, 29,052 bytes, SHA-256 `85d94a165fa624a454a3de3e322c904ba3724e4cfba3a977825c4035ba609fc4` |
| `/var/opt/firewall/switch` | two raw bytes `04 86` (big-endian 0x0486), mode 0644 |
| `/var` | separate ext4 partition (`/dev/mmcblk0p1`), survives reboot and coding |
| SSH | root on TCP 22 (OpenSSH 5.2 on the tested unit) |

The original `debug_manager` checks a 16-bit big-endian switch value and accepts debug when
`value % 0x269 == 0x21D`. `0x0486 = 0x21D + 0x269` is a valid debug value.

## Tested unit

Only this exact EVFS/BTLD generation is supported by this builder:

- BTLD **00001ABA 130.026.001**
- EVFS **SWFL_00002465_130_026_001**
- `/bin/debug_mode_manager-3.9.0`
- HWEL 00001703 004.002.001; platform TEGRA_R19064A, kernel 3.1.10-WR3.0.2ax_standard, ARMv7
  hard-float glibc 2.15
- Other 130.026.001 SWFLs untouched.

Do not use the patched SWFL on another EVFS version/build. The switch approach may work on
other builds only if their `debug_mode_manager` uses the same path and formula; that was not
tested here.

## Requirements

- Python 3.10 or newer (tested with CPython 3.12 on Windows).
- `python-lzo` for the EVFS builder: `pip install -r requirements.txt`.
- Windows with **PuTTY** `plink.exe` and `pscp.exe` in `PATH` or in
  `C:\Program Files\PuTTY\`.
- OpenSSH client commands `ssh-keyscan` and `ssh-keygen` (used to pin the HU host key), or
  pass `--hostkey SHA256:...`.
- An ENET connection to the vehicle gateway (the script auto-discovers UDP 6811, or use
  `--gateway <ip>`), or a known HU HSFZ endpoint.
- Your own **L3 key file** for BTLD 00001ABA. It contains four Python assignments:
  `L3_N`, `L3_D`, `L3_E`, `L3_MODLEN`. The key is read from disk, never logged or copied.
- The **stock SWFL** `swfl_00002465.bin.130_026_001` from your own PSdZData. Its SHA-256 must
  equal `6ed24c4891b730de4e983c248d303c4372e6995e2afb43524f2f000cae233eb7`.
- The HU root SSH password. The script prompts for it with hidden input. It may instead be
  supplied by `ENTRYNAV1_SSH_PASSWORD` or a local `--password-file`, neither of which is
  stored in the repository.

No BMW firmware, L3 key, password, private key or VIN is included in this repository.

## Quick start (read-only first)

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt

# 1. Build the patch offline from your own stock SWFL (optional; unlock does this too).
.venv\Scripts\python entrynav1_ssh_unlock.py build `
    C:\Data\psdzdata\swe\swfl\swfl_00002465.bin.130_026_001 `
    .\swfl_00002465_patched.bin

# 2. Read-only check through the ENET gateway (no password needed).
.venv\Scripts\python entrynav1_ssh_unlock.py preflight --gateway 169.254.96.86

# 3. Full unlock. It asks for the SSH password first, then for UNLOCK.
.venv\Scripts\python entrynav1_ssh_unlock.py unlock `
    --gateway 169.254.96.86 `
    --stock-swfl C:\Data\psdzdata\swe\swfl\swfl_00002465.bin.130_026_001 `
    --l3-key .\private\l3_00001ABA.py
```

`--yes` skips the interactive UNLOCK confirmation (not the password prompt).

Typical run time is ~21 minutes for the UDS transfer, then about one to two minutes for the
temporary boot/root window, then another reboot. **Keep power, ENET and USB/bench cabling
connected throughout.**

## Subcommands

| Command | Purpose |
|---|---|
| `build STOCK [OUTPUT]` | Offline: rebuild the patched EVFS SWFL from your stock file and verify its hash. |
| `preflight` | Read-only: show SVK inventory, HU IP and TCP 22 state. |
| `unlock` | Full procedure: build → preflight → UDS flash → catch root window → write switch + restore original manager → reboot → verify. |
| `root-window` | Resume at an already-open SSH window after a previous `unlock` was interrupted. Requires `--gateway --ssh-ip ...` and the same `--stock-swfl/--l3-key` argument set (the latter are accepted for CLI compatibility). |
| `restore` | Emergency recovery: erase/reflash the stock EVFS over UDS; no SSH password needed. Confirm with `RESTORE` or pass `--yes`. |

Useful options: `--tester-address F4` (default; use another e.g. `F5` if the gateway says
"incorrect tester address"), `--hostkey SHA256:...` to skip auto key lookup,
`--password-file`, `--window-timeout`, `--reboot-timeout`.

## What the unlock does, stage by stage

1. **Inventory check** (`22 F1 01`): requires BTLD 00001ABA and EVFS
   SWFL_00002465_130_026_001. If TCP 22 is already open at the HU IP, it stops: nothing to do.
2. **Build patched EVFS** from the supplied stock SWFL (no firmware is downloaded).
3. **Flash**: extended session → 10 02 Programming (with E-Sys-style flash-precondition
   fallback if 10 02 is refused with 0x22) → L3 SecurityAccess → F15A fingerprint →
   erase → three UDS downloads → CheckMemory (`71 01 02 02 01` is expected for the patched
   image) → reset 11 01.
4. **Wait for temporary SSH**: poll HU IP via gateway (`22 17 2A`) and TCP 22 for up to
   5 minutes.
5. **Root-window actions over SSH** (immediately, before the FIS timer trips):
   - download the running `/bin/debug_mode_manager-3.9.0`;
   - verify it is the temporary patched build;
   - reverse exactly 8 bytes (`0x2C20`) in the local copy and verify the stock SHA-256;
   - upload `/tmp/dm.orig`;
   - write `/var/opt/firewall/switch` = `04 86`, `chmod 644`;
   - `cat /tmp/dm.orig > /bin/debug_mode_manager-3.9.0`, `sync`;
   - verify the manager's MD5 is the original value and switch hexdump contains `04 86`;
   - reboot.
6. **Verify** after reboot: wait for a new HU IP and open TCP 22, log in, read
   `/proc/uptime`, the manager MD5, switch bytes, `debug_mode_manager status` and FIS state.

## The EVFS patch in one paragraph

`SWFL_00002465_130_026_001` is 30,223,722 bytes: 8 ASCII bytes `48758784`, a 30,223,318-byte
LZMA-alone UBI stream, and a 396-byte SWE descriptor. The builder decompresses the stream,
finds the UBIFS data node for `/bin/debug_mode_manager-3.9.0` at flat-UBI offset 47,591,944,
decompresses its 4,096-byte LZO block, replaces eight bytes at block offset 3,104
(`f04f2de995de4de2` → `0000a0e31eff2fe1`, i.e. ARM `mov r0,#0; bx lr` to force debug), fixes
the data-node length/CRC, recompresses the UBI with LZMA to the same fixed stream slot and
keeps the stock 396-byte descriptor untouched.

The exact stock and patched outputs:

- stock SHA-256: `6ed24c4891b730de4e983c248d303c4372e6995e2afb43524f2f000cae233eb7`
- patched SHA-256: `a44b39fb064cad42d995dd956989d62603fbc15b07bd5fc7f0c1e8aa0d82e7d5`
- original manager SHA-256: `85d94a165fa624a454a3de3e322c904ba3724e4cfba3a977825c4035ba609fc4`
- patched manager SHA-256: `0ed3d47b0b122ec6f271d3d07132130d5f6bb914bc630bcd943b6fc14b33a8c0`

See [docs/TECHNICAL.md](docs/TECHNICAL.md) for the protocol details and
[docs/RESULTS.md](docs/RESULTS.md) for the verified results and hashes.

## Safety and recovery

- This procedure erases and reflashes the EVFS. The patched image intentionally has a
  CheckMemory mismatch (`01`) because its SWE descriptor is left stock. The unit still boots
  it, but it is a temporary state.
- **If anything goes wrong after the flash, do not keep blindly retrying the patch.** Reflash
  the stock SWFL with:
  `entrynav1_ssh_unlock.py restore --stock-swfl ... --l3-key ...` (or use a full E-Sys HU
  update with HTTP transfer disabled). This restores the stock EVFS and removes the
  temporary patch.
- Never leave the modified `debug_mode_manager` in place: FIS watches that file and earlier
  testing produced a reboot loop. The working procedure deliberately restores the original
  binary before rebooting.
- Do not flash while driving. Use a stable bench supply. Back up coding/CAFD if your unit has
  them; a full E-Sys update/coding restored CAFD after our experiments.
- Do not commit your `l3_*.py`, password file, firewall switch reference, stock/patch
  firmware or SSH host keys. The supplied `.gitignore` excludes the common locations.
- E-Sys was **not** needed for version alignment in our case; the unit already had the exact
  130.026.001 inventory. Our research used an E-Sys PDU capture to recover the flash
  sequence, but this tool replays the UDS sequence itself.

## Files

| File | What it is |
|---|---|
| `entrynav1_ssh_unlock.py` | Main CLI and end-to-end procedure. |
| `entrynav1_evfs_patch.py` | Offline EVFS patch builder; no firmware embedded. |
| `entrynav1_uds.py` | HSFZ transport, SVK parser, L3 SecurityAccess, flash-prep helpers. |
| `docs/TECHNICAL.md` | UDS sequence, UBIFS offsets, switch logic, evidence. |
| `docs/RESULTS.md` | Exact hashes and observed final state. |
| `requirements.txt` | Python dependency (`python-lzo`). |

## Licence and disclaimer

MIT. This is an independent research project, not affiliated with BMW, Magneti Marelli or
Apple. It modifies your head unit's software. Use it only on hardware you own or are
authorised to modify.
