# Verified results (bench unit, 2026-12-29/30)

No VIN, passwords, keys or firmware bytes are reproduced here.

## Hashes

| Artifact | Size | SHA-256 |
|---|---:|---|
| stock `swfl_00002465.bin.130_026_001` | 30,223,722 | `6ed24c4891b730de4e983c248d303c4372e6995e2afb43524f2f000cae233eb7` |
| patched EVFS SWFL (builder output) | 30,223,722 | `a44b39fb064cad42d995dd956989d62603fbc15b07bd5fc7f0c1e8aa0d82e7d5` |
| original `debug_mode_manager-3.9.0` | 29,052 | `85d94a165fa624a454a3de3e322c904ba3724e4cfba3a977825c4035ba609fc4` |
| temporary patched debug manager | 29,052 | `0ed3d47b0b122ec6f271d3d07132130d5f6bb914bc630bcd943b6fc14b33a8c0` |
| original debug manager MD5 | — | `4bf630dede9ac52c48c01191f41ec398` |
| temporary patched debug manager MD5 | — | `0c2a961fd1a9165b6e412770daf05a4c` |

The builder was tested: it regenerated the patched SWFL byte-for-byte and produced the
`a44b39…` hash above from the stock `6ed24c…` file.

## Observed final state after the switch method

After restoring the original debug manager bytes and rebooting from the temporary root
window:

- SSH root login: `uid=0(root) gid=0(root) ...`
- `/bin/debug_mode_manager-3.9.0`: mode `-rwsr-x--- root udsdiag`, 29,052 bytes; original
  SHA-256 and `cmp -s` with the uploaded original matched.
- `/var/opt/firewall/switch`: `04 86`, two bytes, 0644 root:root.
- Uptime on one boot advanced from **64.59 s to 110.85 s** without a reset loop.
- Later, after user E-Sys coding, SSH reopened at a new HU IP (`169.254.63.78`) and root login
  worked again: `/proc/uptime` read **69.90 s**, then **657.91 s** later on the same boot and
  **1559.66 s** in a later check.
- SVK after coding: **24 entries**, including `CAFD_00000DED_003_015_041`.
- `debug_mode_manager-3.9.0 status` printed `debug`.
- `fis_client get_scan_status` returned `FisState: 3` and the FIS daemon responded.
- `/proc/mounts` for `/var`:
  `/dev/mmcblk0p1 /var ext4 rw,nosuid,nodev,noexec,noatime,nodiratime,user_xattr,commit=21600,barrier=1,data=ordered 0 0`
- SSH was `SSH-2.0-OpenSSH_5.2` on TCP 22.

## CheckMemory

- Patched EVFS flash: `71 01 02 02 01` (expected mismatch because the SWE descriptor was
  left stock).
- Stock EVFS restore: `71 01 02 02 00`.
- After the final in-place debug-manager restore (the working method), CheckMemory was not
  re-run. The EVFS container remains the patched flash; only the file content is restored.
  The relevant live checks after the final method were the FIS response, original file MD5,
  switch content and stable SSH after reboot.

## What has not been tested

The new `entrynav1_ssh_unlock.py` wrapper was tested for syntax, CLI help and the offline
builder (exact hash match). Its complete flash → root-window → restore → reboot path has
**not** been run end-to-end as a single command; the unit was not reachable when this package
was prepared. The steps it automates were each executed manually on the bench and produced
the results above.

Before relying on it, test on a bench unit with a known-good stock SWFL/E-Sys recovery path
and confirm the 8-byte reverse equals the original manager hash.

## 2026-12-30 multi-version update

All three stock `swfl_00002465` versions were patched and SHA-256 verified offline through
`entrynav1_evfs_patch.py`:

- `010_006_019` -> `f18c8bb9d6cc610edd8392f7543e9b37d4eccb9f1d6abbaf5a4e7ce782de18b6`
- `130_016_001` -> `bcdc06fba654505c7d6a5b5555b456de5a94a47a88123b26463d41c00f6dd870`
- `130_026_001` -> `a44b39fb064cad42d995dd956989d62603fbc15b07bd5fc7f0c1e8aa0d82e7d5`
  (the only one that has also been booted on the bench)

`tests/test_evfs_builder.py` rebuilt all three from the local PSdZData stock files and
matched these hashes. The 130_016_001 build uses LZMA preset 7 (16 MiB dictionary) to fit
its fixed stream slot; the 3.5.0 build uses the equivalent `mov r0,#0; mov pc,lr` stub to fit
its 2,040-byte UBIFS slot. Neither of these two new versions has been flashed on hardware.

The predecessor Tk GUI (removed from the repository in the v1.2.0 consolidation) was
smoke-tested with the local INI and a synthetic supported inventory: it loaded config/key status, populated the SVK tree,
highlighted BTLD/EVFS rows, showed the patchable banner and enabled the unlock button.
The local `entrynav1.ini` contains real values and remains untracked (`.gitignore`); only
the placeholder `entrynav1.example.ini` is committed. A real HU connection for the GUI
could not be tested because the unit was offline.

## SSH Exploiter validation (2026-12-30)

`ssh_exploiter.py` was added as a separate PSdZData-driven GUI. Against the local
PSdZData it found the three `swfl_00002465` versions and derived both L3 and L4 RSA
private keys for BTLD 00001ABA in memory (1024-bit each); the derived values exactly matched
the separately extracted local key files. It scanned the selected stock EVFS UBIFS and
found the root crypt hash in all three builds: `des-crypt` for 130_016_001 and 130_026_001
and `md5-crypt` for 010_006_019. The known root password verified against both DES hashes;
a wrong password was rejected. No password or key value is logged.

The full 10-test suite passed (including the earlier builder/config/inventory tests) once
`ENTRYNAV1_TEST_PASSWORD` was supplied through the local private reference. The new
`--self-test` mode also passed inside the frozen `SSH_Exploiter.exe` (PyInstaller one-file
windowed), proving the bundled Crypto/cryptography/Pillow/passlib/lzo stack works. The
frozen GUI was smoke-tested with real PSdZData plus a synthetic HU inventory; the live
vehicle connect path could not be re-tested because the bench HU was offline.

## PR #1 — per-car F15A and v1.0.1 refresh (2026-12-30)

PR #1 (merged as `2ba6277`) replaces the static reference-car F15A default with the 13-byte
long fingerprint read from the connected HU's F101 header (`parse_svk_fingerprint`). Unlock
and restore refuse to flash if neither the F101 value nor an explicit `--f15a` / INI override
is available. The full suite passed after the merge (17 tests OK) with the local PSdZData and
test password environment.

The v1.0.0 Windows EXE assets were built before that change and still contained the static
F15A default. Both EXEs and the Windows ZIP packages were rebuilt from the merged code and
published as the v1.0.1 release (SHA-256 checksums are attached there). The documentation and
README download link now point at v1.0.1. No live vehicle flash was performed with either PR
or the rebuilt binaries.

## Compatibility reporting infrastructure (2026-12-30)

Added `entrynav1_compat.py` and a **Save compatibility report…** button in SSH Exploiter.
The read-only JSON report includes the complete SVK/HWEL/BTLD/SWFL inventory, the F101 F15A
fingerprint, available PSdZData version lists and the support decision/errors. It works even
when the unit is unsupported, which is the point: it lets owners of other EntryNav1
hardware/software revisions contribute the evidence needed to add profiles. The report
omits VIN, L3/L4 key values, root crypt hash, password and IP addresses.

`docs/COMPATIBILITY.md` now records the real support boundary: BTLD 00001ABA + EVFS
SWFL_00002465 only, with three versions (one bench-verified; two offline-only) and explicitly
not all EntryNav1 variants. The test suite passed with 19 tests (2 new report-sanitization
tests). The v1.1.0 release adds this report export to the public Windows build.

## EVFS generalization investigation (round 2)

The debug-manager original 8-byte stub occurs five times in each known EVFS UBI, so the stub
alone is not unique. A 24-byte signature (16-byte context prefix + original stub) is unique in
all three images and always points at decompressed-block offset 3104. Added
`entrynav1_evfs_discover.py` and a test to report the candidate node offset/length and the
debug-manager name seen in UBIFS metadata for a future stock image. It is a maintainer aid,
not an automatic support bypass; `docs/COMPATIBILITY.md` documents the remaining review work.

No additional SWFL_00002465 stock versions were found locally: `C:\Data\psdzdataold` has the
same three, and the MEGA-linked full PSdZData 4.46.11 at `E:\Data\psdzdata` points to an
unavailable `M:` target. The test suite is now 20 tests.

## Headless compatibility report (round 3)

Refactored the version/PSdZData evaluation into the testable `evaluate_unit()` function and
added `--compat-report OUT.json` (optional `--gateway`) to `ssh_exploiter.py`. This mode
connects read-only, evaluates support, writes the sanitized JSON report, and exits without a
GUI, password prompt, or flash. Added tests for evaluation, the missing-F15A refusal, and
the sanitized headless report using mocked HSFZ transport; the suite is now 23 tests.

## Single-app consolidation (v1.2.0 work)

Removed the old Tk GUI source and its screenshot from the repository. SSH Exploiter is now the
only GUI and the default `build_exe.py` target.

Added two source modes to SSH Exploiter:

- full PSdZData (existing flow; can derive L3/L4 from security files + E-Sys);
- an SWFL_00002465-only folder (no BTLD/security files; requires INI L3/L4 keys).

Added optional **Choose INI…** (and `--ini` for GUI/headless modes). If the INI contains both
L3 and L4 keys for the HU's BTLD, they are loaded as numeric mappings and derivation from
PSdZData/E-Sys is bypassed. A non-empty `[ssh] password` is verified against the EVFS crypt
hash during evaluation and then used for the unlock without prompting. Other optional INI
fields (`gateway`, tester, timeouts, f15a, hostkey/tool paths) are honored. Inline key
sections now correctly take precedence over paths as documented.

Added tests for INI-key bypass, wrong-INI-password rejection, SWFL-only source, source
autodetection, inline-key precedence, and the eval helper; the full suite passes (28 tests).

## Experimental coding backup/restore (v1.3.0 work)

Added `entrynav1_coding.py` and the **Restore coding afterwards (experimental)** checkbox
(unchecked by default) to SSH Exploiter. When checked, the unlock flow reads coding blocks
0x3000–0x3007 and the pre-commit 0x37FE timestamp in the Coding session after L3 auth,
then stores a private JSON backup under `<work_dir>/coding_backups/`. After a successful
unlock reboot and SSH verification, it writes the original blocks and original NCD signature
back, commits with 31 01 0F 01, restores the timestamp, reads the blocks back, resets, and
checks whether a CAFD SVK entry is present.

The basic UDS coding sequence was verified earlier on this unit (TRACE write/revert), and its
data format matches the CAFD coding content in the executed E-Sys coding TAL. Restoring the
CAFD SVK entry after an EVFS flash remains **bench-unverified**; the GUI reports OK,
unverified/no CAFD, or failed and E-Sys coding is still the fallback. Added six coding module
tests plus two unlock-flow integration tests (capture-before-flash and restore-after-verify);
the full suite is now 36 tests.

## E-Sys installation folder (v1.4.0 work)

Added an optional **E-Sys installation folder** text field with a folder picker to SSH
Exploiter. It is used only for automatic L3/L4 key derivation from full PSdZData; blank means
auto-search under C:\EC-APPS\E-Sys* etc., and the CLI equivalent is `--esys`. An explicit
selection is exclusive (no silent fallback): it accepts an E-Sys install dir containing
lib/PsdZ/resource.jar, a direct resource.jar path, or an EC-APPS-style folder containing
E-Sys* installs. When an INI supplies both L3/L4, the field is ignored and no resource.jar
is needed. Added two tests (valid explicit dir and direct jar; invalid explicit path fails
without fallback); the full suite is now 38 tests. Frozen GUI will be rechecked after the
v1.4.0 build.

## Additional PSdZData 4.02.13 EVFS builds (2026-12-30)

A user-supplied collection contained two previously unseen SWFL_00002465 images:
`130_008_003` and `130_009_004` (PSdZData 4.02.13). Both have exactly one debug-manager
signature candidate at node offset `0x1C69E8`, the expected block offset 3104, and
`debug_mode_manager-3.9.0` (29,052 bytes). The original stub at file offset 0x2C20 matches;
the canonical `mov r0,#0; bx lr` patch fits. Both need LZMA preset 7 to fit their fixed stream
slots. Their stock debug-manager binaries differ from the prior three builds and from each
other, so each has its own hashes.

Added both SHA-256 stock profiles (with original/patched manager hashes and patched SWFL
hashes) to `entrynav1_evfs_patch.py`; both build and round-trip exactly. Discovery now
reports `known_profile_version` for each. They remain **offline-built/hash-verified only**;
neither has been flashed. Supported EVFS versions are now five (still only 130_026_001
bench-verified). The standard 38-test suite passes; the builder check covers all five when
pointed at an aggregated stock directory.

## Transport / flash energy mode guard

Checked the live HU's DID 100A: it returned 03 (flash mode) after a programming-session
diagnostic attempt; the existing `restore_flash_mode()` helper set `31 01 0F 0C 00` and
verified DID 100A = 00.

Added `read_energy_mode` / `ensure_normal_energy_mode` in `entrynav1_uds.py`. The inventory
now records `energy_mode`; GUI connect, CLI preflight and headless compatibility preflight
clear any non-normal mode with readback and return to the default session. The flash flow now
calls `restore_flash_mode()` before reset and on failure. The compatibility report includes
the mode. Added five energy-mode/preflight tests (43 tests at that point; see the final
count below).

## Faster direct-HU transfer

Measured the gateway flash path: RequestDownload gave a 4,085-byte maximum block, so
30.2 MB required 7,403 TransferData frames and took 1,244.7 s (~20.7 min). E-Sys's capture
showed it switched to the HU's own port 6801, negotiated a 65,525-byte maximum block
(65,523-byte chunk), and transferred the same 30.2 MB in ~27.9 s.

Bench-tested the enabling sequence: sending `10 03` then `31 01 10 0E` (RC_APM) via the
gateway made port 6801 open (observed after ~19 s), and the normal
`enter_and_authenticate()` procedure succeeded over that direct connection. After a reset
in this mode the unit stays at F186=0 until E-Sys's `31 01 10 10 01` (RC_SDB), 30 s wait,
and `31 01 10 0F` (RC_AAM) are sent; both steps were exercised on the bench and the unit
returned to normal SSH boot with energy mode 00.

Added gateway→RC_APM→direct path and post-reset RC_SDB/RC_AAM handling around the existing
flash flow. A gateway fallback remains for systems where direct activation is unavailable.
The failed CheckProgrammingDependencies/SVK restoration attempt was removed.

First live fast attempt negotiated 65,525-byte blocks but the HU closed the direct connection
after block 256 (16,773,888 bytes, 11.4 s). E-Sys's capture showed 52 `3E 80` TesterPresent
requests to target 0xDF at ~2 s cadence during its direct connections. Added that keepalive
to `flash_segment` for the direct path only. The reflash then completed 462 blocks / 30.2 MB
in **28.5 s**, passed CheckMemory as expected (01), and the new RC_SDB -> 30 s -> RC_AAM
finalization completed. The temporary SSH window appeared after 66.5 s.
As before, the patched debug_manager cannot be downloaded (UBIFS node-length mismatch); the
stock original was uploaded, switch 04 86 verified, the unit rebooted to normal SSH
and energy mode is 00. SVK still lacks SWFL_00002465/CAFD (expected; no
SVK fix kept). Added eight direct-transfer tests; full suite now 52 tests.

## Safe original-page root-window restore

Confirmed the causes of the root-window download failure: the patched debug-manager
UBIFS data node is 2046 bytes while the UBIFS index expects the original 2043; the
earlier successful manual root-window script uploaded a local original rather than
reading the patched file back. No change was made to the patch builder's image bytes
(patched SWFL SHA-256 remained a44b39fb...d82e7d5).

Implemented the safe fallback: `build_patched_swfl(stock, return_original_page=True)`
returns the original 4 KiB page, `build_or_load_patched` saves it per profile (verified
page-2 bytes against the known extracted original), and `root_window_actions` uploads it
with pscp and writes it at page 2 with `dd bs=4096 seek=2 count=1 conv=notrunc`. It
verifies the full file MD5 equals the profile's original MD5 (4bf630de...ec398), writes
switch 04 86, syncs, reboots, and the existing normal-boot verify runs.

Live test via the test-only SVK-gate bypass: direct transfer 462 blocks in 28.7 s,
post-reset RC_SDB/RC_AAM succeeded, temporary SSH window after 69.2 s, automatic
root-window upload passed (ENTRYNAV1_ROOT_WINDOW_OK / DM_AFTER original MD5), final
normal boot, FIS state 3 and UNLOCK_EXIT 0. No manual recovery was
needed. Added builder-page and root-window restore tests; full suite now 53 tests.

## E-Sys CAFD coding trace

Read capture: E-Sys read F101, 37FE and DIDs 3000..3007 after the patch. The 1043 bytes
returned by those DIDs match the supplied `CAFD_00000DED_003_015_041.ncd` S2 records
byte-for-byte; its S-record checksums are valid.

Write capture: E-Sys used 10 03 -> 10 41 -> 27 01 -> 22 2504 -> 27 02, wrote the same
1043 bytes with 2E3000..2E3007, committed with 31010F01 (response 71010F0100), wrote
37FE with the pre-read value, read 37FE back, read 2504, reset, and re-read F101.
The written payload SHA-256 equals the earlier NCD payload
6f41d989bfa4059b307e2a4a26ac305138b568ad872c134fdff1af3f9ba36eb6. F101 before and after
coding both had 24 entries with CAFD present and SWFL_00002465 absent/placeholder, so
CAFD was already present; NCD coding did not add the SVK CAFD record.

Hardened restore_coding to require the commit's 00 status byte and to read 37FE back and
compare it with the saved timestamp. Added a regression test; full suite now 54 tests.

## v1.7.2 — fail-closed direct-IP guard after issue #4 (2027-01-01)

Issue #4 reported a 130_026_001 HU with a different HWEL (`00002748`) and **`HU IP: 0.0.0.0`**.
Because no IP was present, v1.7.1 skipped direct HU activation and used the 4 KiB gateway
path: 7,403 blocks / 1,240.9 s. CheckMemory returned the expected patched status `01`, but
the unit showed `debug_mode_manager-3.9.0` crashing with Signal 7 and a 90-second reset loop;
the temporary SSH window never opened (exit code 3). E-Sys SVT showed the temporary
`UNKN_46464646_070_070_070` placeholder and no CAFD, consistent with the patched image.

The app now requires a nonzero HU IPv4 address from DID `172A` before unlock or restore.
If it is `0.0.0.0`, the GUI shows NOT READY and the core refuses before any EVFS erase/write.
The same fail-closed rule applies when direct activation/listener opening fails with a valid
IP. The legacy gateway path is available only with explicit `--allow-gateway-fallback` and is
not the validated path.

Validation after the guard: all unit/flow/GUI tests pass. A complete live run on the bench
from the 24-entry CAFD-complete state with coding restore enabled still used the direct path,
completed both 462-block transfers, restored stock SWFL, recreated CAFD, returned both modes
to 0, and finished with 24 entries identical to the initial SVK (rc=0).

## Flash-safety rebase onto v1.7.2 (fork branch, 2027-01-01)

The safety branch was rebuilt from upstream `0493ef1` (v1.7.2) rather than merged from
the older F15A-only base. The upstream integrated pipeline remains authoritative:

- automatic stock `SWFL_00002465` restore after the debug stage;
- default CAFD coding restore with the no-CAFD guard;
- required direct-HU fast transfer with a nonzero HU IPv4 address;
- fail-closed refusal before any EVFS erase/write when the HU reports `0.0.0.0` or direct
  activation fails; the old gateway path is only an explicit `--allow-gateway-fallback`
  opt-in;
- safe 4 KiB original-page root-window restore;
- pre-reset flash-mode restoration and post-coding `100A`/`100E` mode audit;
- final full SVK comparison against the initial snapshot (exit code 8 on mismatch).

The offline tests were adapted to the new pipeline while keeping all of those behaviours.
This fork adds only the guards around it:

- for `130.026.001`, a verified complete NCD/CPS + `/coding` backup for the connected VIN is
  required before erase (GUI unlock button disabled otherwise; CLI `--coding-backup`);
- L3 key self-test and two DME-voltage readings (`13.0 V` default) before flash;
- private capture of the original `/var/opt/firewall/switch` in the new page-based root
  window, before `04 86` is written; VIN-matched snapshot reuse for an SSH-open rerun and
  explicit `restore-switch` for the final unwind;
- a recovery-only `cleanup` command. The old automatic post-reset cleanup is intentionally
  not called because upstream now clears flash preconditions before every reset and audits
  both mode fields at the end.

The upstream raw coding backup/restore remains unchanged and is made automatically. It writes
the UDS coding blocks and verifies SVK, not the six reconstructed files under `/coding`. The
complete helper under `entrynav1_ncd_coding.py` / `entrynav1_coding_backup_restore.py` remains
available for that filesystem layer and for private-key NCD signature validation. It is
currently limited to the `130.026.001` baseline. Its restore wrapper has since been run
end-to-end on a vehicle; see the live-validation section at the end of this file.

Offline verification on this branch: **138 tests passed, 1 optional password-crypt test
skipped**, using the full PSdZData, all five stock SWFLs and the private E-Sys
`resource.jar`. The Tk app was smoke-tested for the new unlock gate: unlock was disabled with
no complete backup, then a synthetic complete backup for the matching VIN was created,
selected and verified, enabling unlock; the upstream coding-restore checkbox remained
checked by default. No live vehicle test was performed.

## Final-step reminders (fork branch, 2027-01-01)

The unlock-success popup in SSH Exploiter and the complete coding helper's `RESTORE OK`
output now remind the operator to restore the original `/var/opt/firewall/switch` after the
HMI check and any fallback E-Sys work. They explain that an E-Sys or full flash does not undo
the debug switch or restore the original SSH/firewall state. The reminder covers every EVFS
profile; the helper reminder follows its existing final-step path. This is notice-only:
`restore-switch` remains a separate explicit command, and the helper does not modify the
switch.

The firewall rule is generated at boot by `debug_mode_manager` from the persistent switch;
it is not a separate persistent ruleset to copy back. `/var` is outside EVFS and persists
across EVFS flashes and E-Sys coding, so flashing factory firmware alone can leave debug SSH
enabled.

Offline verification on this branch: **138 tests passed, 1 optional password-crypt test
skipped**, using the full PSdZData, all five stock SWFLs and the private E-Sys
`resource.jar`. The new tests cover the GUI reminder for gated and non-gated EVFS profiles
and the helper's final-step reminder text. No live vehicle test was performed.

## Ignition-on reminder (fork branch, 2027-01-01)

The GUI now labels both the "Connect to vehicle and read HU" and "Patch and unlock"
sections as requiring ignition ON (and the charger connected for patch/unlock). The
pre-flash confirmation repeats that ignition is ON and the charger is connected and states
that the app cannot detect ignition state. Both CLI confirmation paths (`unlock` and
`restore`) print the same reminder before the erase; it is printed even when `--yes`
suppresses the prompt.

This is an operator reminder, not a new electrical check. The two-reading DME voltage gate
still verifies charger voltage before erase, and the existing block on the GUI's additional
backup/coding gates is unchanged. There is no separate ignition-state DID check in this
change.

Offline verification on this branch: **141 tests passed, 1 optional password-crypt test
skipped**, using the full PSdZData, all five stock SWFLs and the private E-Sys
`resource.jar`. The new tests cover the GUI confirmation reminder, the CLI unlock reminder
and the shared reminder text. No live vehicle test was performed.

## Clearer backup note (fork branch, 2027-01-01)

The action section's note previously said the complete backup "is separate from the upstream
pipeline's UDS coding restore", which did not explain what either path actually covers. It
now reads:

> Before unlocking 130.026.001, click the **Back up NCD/CPS + /coding…** button. Keep Restore
> coding afterwards checked: that restores the vehicle coding, but it does not restore the six
> files under `/coding`. Restore this backup afterwards to recover those files.

The similar "integrated pipeline restores the UDS coding blocks and SVK" follow-up and the
non-130.026.001 status text were also simplified so the GUI does not require the user to know
about upstream internals. Developer documentation still describes the protocol details.

Offline suite: **142 tests passed, 1 optional password-crypt test skipped**.

## v1.7.3 — flash-mode selector (2027-01-01)

The GUI now offers two radio buttons: **Slow flash** and **Fast flash**. Upstream defaults the
GUI to Slow; this fork preselects Fast and keeps Slow as an explicit choice. Slow forces the
legacy gateway flash path; Fast uses the direct listener. v1.7.3 incorrectly allowed Slow at
HU IP `0.0.0.0`; v1.7.4 corrected this because the post-flash SSH window needs an IP for
both modes. The CLI exposes `--flash-mode slow|fast` (default fast); the earlier
`--allow-gateway-fallback` is a deprecated alias for slow.

Validation: 75 tests pass (including forced-slow, mode-switch and no-IP UI tests); a
real-Tk smoke confirmed the radio states, and a complete live fast-mode pipeline rerun after
this change returned `0` with the 24-entry SVK identical to the initial snapshot and final
`100A`/`100E` modes both 0. The slow gateway path was exercised only through unit/mocked
state checks in this round, not as a new 21-minute live run. The README preview was
regenerated to show both flash-mode buttons.

## v1.7.4 — issue #4 retry analysis and both-mode IP guard (2027-01-01)

The second issue #4 log (v1.7.3, Slow flash) again showed `HU IP: 0.0.0.0`. The gateway
transfer completed (7,403 blocks / 1,240.8 s, CheckMemory `01`), but the SSH window did not
open and the same `debug_mode_manager` Signal-7 screen returned. v1.7.3 had incorrectly
allowed Slow flash without a HU IP; choosing Slow only changes the transfer path, not the
need for an IP to reach the post-flash SSH window.

v1.7.4 requires a nonzero HU IP for the unlock pipeline in **both** Slow and Fast modes. At
`0.0.0.0` the GUI shows NOT READY and unlock refuses before erase regardless of mode. The
Fast flash label no longer says experimental. A standalone `restore --flash-mode slow`
remains usable for emergency stock-EVFS recovery without an IP.

The repair was validated live on the bench with a valid DHCP-assigned HU IP: the Slow-mode
pipeline completed the patched transfer (7,403 blocks / 1,237.0 s), opened the temporary SSH
window after 64.6 s, passed root-window restore, completed the stock restore transfer
(7,403 blocks / 1,236.8 s), restored coding, returned 100A/100E to 0, and ended with the
24-entry SVK identical to the initial snapshot (rc=0). All 77 tests pass.


## macOS UI fixes (2027-01-01)

- **Dark Mode contrast.** The `clam` ttk theme is light, but classic Tk labels were
  inheriting the macOS Dark Mode system window background while several labels forced dark
  foreground colours. The app now applies an explicit light palette to classic labels,
  text and the window background; the log is white with dark text. Verified resolved colours
  were `#dcdad5` for root/labels and `#ffffff`/`#111111` for the log, with no remaining
  system-named classic colours.
- **Log panel collapse.** A long post-connect status message could grow the patch section
  and squeeze the flexible log row. Real-widget measurements gave a 2 px-high log at
  1200×800 and a 1×1 log at the 1000×740 minimum. Sections 1–3 now scroll in a canvas;
  the patch section, log and status line stay fixed. After the change the log stayed
  96 px high and fully visible at 1200×890, 1200×800 and 1000×740, with mouse-wheel
  scrolling over the upper pane.
- **Primary button sizing.** The Connect and Unlock buttons use a bold platform-default
  font with extra padding. Measured on the Mac theme branch: Connect 271×46 px and Unlock
  241×46 px (previously standard flat `ttk.Button` sizing). Pointer hit-testing still
  returns the buttons at all tested window sizes.
- **Runtime requirement.** Tk 8.6.12 has a macOS Aqua bug where widgets can ignore clicks
  until the window is refocused, especially after a message box or when the pointer is over
  the window at launch. Tk 8.6.13 fixes it. The test runtime was rebuilt to Python 3.11.18
  with Tk 8.6.13; the GUI was rechecked under that runtime.

Validation after these three fixes: **77 tests passed, 1 optional password-crypt test
skipped**. No vehicle-facing workflow code changed.

## UI completion status and patch confirmation (2027-01-01)

- **Bottom status line.** The line used to keep the in-progress "Unlocking… do not
  disconnect power or ENET." message after the worker finished, and a successful HU read also
  left its "Discovering gateway…" text behind. It now reports the operation outcome:
  success (green), warning (amber), failure (red), cancellation, or no change. The warning
  cases distinguish the final SVK check, final mode check and stock-SWFL restore. A failed
  connection is no longer cleared by the connect worker's idle event.
- **Patch confirmation.** Tk's native message box has platform-fixed button labels, so the
  pre-patch confirmation showed generic OK/Cancel. It now uses a small themed modal dialog
  with **Patch** and **Cancel** buttons. Return confirms, Escape or the window close button
  cancels, and the dialog is centred over the main window.

Validation on this UI-only branch at upstream v1.7.4: **85 tests passed, 1 optional password-crypt test
skipped**, including new checks for the status mapping, event-handler behavior and dialog
labels. A real-Tk smoke test confirmed the Patch/Cancel button labels and outcomes,
Escape/window-close cancellation, and the status colours. No vehicle-facing workflow code
changed.

## v1.7.5 — GUI selector removed, zero-IP popup (2027-01-01)

The GUI flash-speed selector was removed; **Patch SWFL and unlock SSH** always passes
`flash_mode="fast"`. Slow flash remains in the core and CLI (`--flash-mode slow`, with
`--allow-gateway-fallback` as its deprecated alias) and is unchanged.

If Connect & read returns HU IP `0.0.0.0`, the GUI shows the popup “Head unit is not
connected to the ethernet. Check connections. Patch and unlock is not possible.” and
disables Patch SWFL and unlock SSH. The message is also logged and shown in the ready
label; the popup is shown once per Connect & read attempt. `unlock` continues to refuse
before any EVFS erase/write at zero IP for both flash modes; standalone
`restore --flash-mode slow` remains available without an IP.

This release also includes merged PR #6 (gateway discovery/SSH-window robustness) and PR #5
(macOS UI fixes). v1.7.5 validation: **86 tests pass**, Ruff clean, real-Tk smoke confirms
the selector is absent. The merged Fast pipeline was live-validated end to end after those
PRs (return code 0, both 462-block transfers, final modes 0/0, 24-entry SVK match).

## v1.7.6 — 2,043-byte UBIFS node and SSH-already-unlocked block (2027-01-01)

Replaced the 130_026_001 8-byte stub with a 16-byte `mov r0,#0; bx lr; nop; nop` stub.
The recompressed LZO payload is 1,995 bytes, so the UBIFS data-node length is 2,043 bytes,
the same as the original index entry. The patched SWFL SHA-256 is
`06a1a1dee5d6b52b5da3ae3caea3bc09c3eab5fd885f5bbd8962faad998d80fb`; the patched debug-manager
MD5 is `f76e0fe4c12457aa42b4d526782895c8`. The builder now uses the declared stub length
instead of a hard-coded 8-byte slice.

**Locked-unit validation:** starting with SSH port 22 closed at 169.254.254.63, the
candidate was flashed (462 blocks / 27.8 s), the temporary SSH window opened at
169.254.254.65 after 69.5 s, and the patched `/bin/debug_mode_manager-3.9.0` was read back
successfully: MD5 `f76e0fe4c12457aa42b4d526782895c8`, RC 0. The normal original-page
restore, stock SWFL restore (462 blocks / 28.0 s), coding restore and final checks passed:
100A=0, 100E=0, 24-entry SVK identical, return code 0. This was the first full unlock from
closed SSH with the 2,043-byte variant.

`unlock` now refuses when SSH port 22 is already open, before any password/backup/flash
work: return code 2, message “SSH is already unlocked. Patch not possible”. The GUI shows
the same message and keeps Patch SWFL and unlock SSH disabled; `--force-reflash` and its
confirmation path were removed. The `restore` command remains available.

v1.7.6 validation: **84 tests pass**, `ruff check --select F` is clean, the frozen EXE
self-test passes, and the real-Tk smoke reports the exact SSH-open message with the unlock
button disabled.

## v1.7.7 — SSH-open warning with explicit continue-anyway choice (2027-01-02)

v1.7.6's hard block was replaced. When port 22 is already open, the GUI asks:
“SSH is already open at <IP>. Do you really want to continue anyway? Continuing will erase
and reflash the EVFS again and run the full unlock pipeline.” No aborts before any change;
Yes proceeds. Core/CLI ask the same prompt; `--force-reflash` and non-interactive `--yes`
explicitly skip it.

**Live validation on the already-unlocked bench** (169.254.34.93, SSH open): the declined
callback received the warning, returned `ssh_open_declined`, rc 0, and made no changes.
The accepted callback then proceeded: patched EVFS 462 blocks / 27.8 s; SSH window at
169.254.169.250 after 70.5 s; stock restore 462 blocks / 27.3 s; coding restore OK; final
modes 0/0; 24-entry SVK identical; the pipeline returned code 0 with `LIVE_PIPELINE_STATUS ok`.

v1.7.7 validation: **88 tests pass (1 skipped)**, `ruff check --select F` is clean.

## v1.7.8 — Dual run logs: ordinary log and Wireshark pcapng (2027-01-02)

The GUI's unlock worker now starts Wireshark/Npcap `dumpcap.exe` for every
**Patch SWFL and unlock SSH** attempt and always stops it at the end. It writes a timestamped
pair in `Documents\SSH Exploiter Logs\` (override with `ENTRYNAV1_LOG_DIR`):
`entrynav1-YYYYMMDD-HHMMSS.log` (the ordinary GUI text log) and
`entrynav1-YYYYMMDD-HHMMSS.pcapng`. The app announces both paths and shows a `Run logs
saved` message; if dumpcap is unavailable it still saves the `.log`, reports
`Wireshark trace: NOT AVAILABLE`, and does not block the unlock. Interface selection uses
the gateway route (with `ENTRYNAV1_CAPTURE_INTERFACE` override); the BPF filter covers HSFZ
TCP 6801, UDP 6811 discovery, SSH 22, DHCP, ARP and ICMP.

**Live validation:** via the real GUI worker with `ENTRYNAV1_LOG_DIR` pointed at the test
folder, SSH was open at 169.254.205.208 and the confirmation prompt was accepted. The run
finished with **rc 0**, `LIVE_PIPELINE_STATUS ok`, coding restore ok, modes 0/0, 24-entry
SVK identical. It produced:

- regular log: **12,376 bytes**, including the run log paths, capture-start message and
  both transfers/final checks;
- `entrynav1-20270102-131319.pcapng`: **63,121,168 bytes**, **28,213 frames**; tshark
  reports HSFZ TCP data/SSH/DHCP/ARP, selected interface **Ethernet 2 (#5)**.

v1.7.8 validation: **100 tests pass (1 skipped)**, `ruff check --select F` is clean.

## v1.7.3 integration in the safety fork (2027-01-01)

The safety branch originally merged upstream `32c540d` (v1.7.3) on top of its v1.7.2-based
work. This was the state before the v1.7.4 rebase described below. The fork deliberately
preselects **Fast flash** in the GUI; upstream v1.7.3 defaulted the GUI to Slow. At that
stage Fast required a nonzero HU IP while Slow did not; v1.7.4 corrected that because the
post-flash SSH window needs an IP for either mode. The CLI default remains `fast`;
`--allow-gateway-fallback` remains a deprecated alias for slow mode.

The complete-backup gate for `130.026.001`, voltage/L3 gates, switch snapshot/restore and
final-step reminder continue to apply in both modes. The real-Tk smoke test confirmed the
Fast default and the backup gate remaining active; the v1.7.3 Slow-without-IP allowance was
removed by the v1.7.4 rebase.

At that stage, offline verification on this branch: **146 tests passed, 1 optional
password-crypt test skipped**, using the full PSdZData, all five stock SWFLs and the private E-Sys
`resource.jar`. Upstream reports a live fast-mode pipeline rerun after the v1.7.3 selector
change. This fork's combined workflow has since been validated on a vehicle; see below.

## Live validation of the safety fork (2027-01-01)

The fork's vehicle-facing safety workflow was tested live on a unit with BTLD `00001ABA`
and EVFS `SWFL_00002465_130_026_001`.

The observed flow was:

- The app read the HU with all 24 SVK entries and CAFD present, and kept unlock disabled
  until the complete NCD/CPS + `/coding` backup was created and verified. The backup captured
  8 NCD groups, CPS and all six `/coding` files with a valid NCD signature.
- The L3 self-test and both DME voltage readings passed before erase. Fast flash selected by
  default: the direct-HU listener came up, and both patched-EVFS and stock-EVFS transfers
  completed in about 28 seconds each.
- The original `/var` switch snapshot was captured and the original debug-manager page was
  restored before writing the temporary debug switch. The pipeline then restored stock
  `SWFL_00002465`, restored the UDS coding blocks with matching readback, returned `100A` and
  `100E` to normal, and finished with the final SVK identical to the initial snapshot.
- The separate complete helper restore ran after the pipeline while debug SSH was still
  enabled. It wrote NCD/CPS, uploaded all six `/coding` files, and verified CAFD presence,
  the NCD signature, matching NCD groups and CPS, byte-identical `/coding` files and
  `HMI.service` active before printing `RESTORE OK`.

The debug switch remained `04 86` and SSH remained open after the helper, as intended. The
optional step 6 `restore-switch` run to close debug SSH and return to the original
SSH/firewall state was not part of this validation and remains an explicit operator action.

At the time of the live run, offline verification was **146 tests passed, 1 optional
password-crypt test skipped**.

## v1.7.4 integration in the safety fork (2027-01-01)

The safety branch was rebased onto upstream `fc8086c` (v1.7.4). This adopted the corrected
HU-IP rule: the unlock pipeline now requires a nonzero HU IP in both Slow and Fast modes,
because the post-flash SSH window is reached over IP. If the HU reports `0.0.0.0`, the GUI
shows NOT READY and unlock refuses before erase regardless of the selected mode. A
standalone `restore --flash-mode slow` remains available for emergency stock-EVFS recovery
without an IP. At that stage the GUI label was simply **Fast flash**, this fork still
preselected **Fast flash** while upstream defaulted the GUI to Slow, and the version string
was `1.7.4-safety`. Upstream v1.7.5 later removed the GUI selector entirely.

The complete-backup gate for `130.026.001`, L3/voltage gates, switch snapshots and optional
`restore-switch` final step remain in place in both modes. The safety gates run after the
HU-IP check in the unlock pipeline. The previous live validation used the v1.7.3-based
combination with Fast flash and a valid HU IP; the v1.7.4 Slow-mode guard was live-validated
upstream. This fork's rebased commit has not yet been re-run on the vehicle.

Offline verification on this safety branch after the v1.7.4 rebase: **148 tests passed, 1
optional password-crypt test skipped**, using the full PSdZData, all five stock SWFLs and the
private E-Sys `resource.jar`.

## Sync with merged upstream PRs #5 and #6 (2027-01-01)

Upstream subsequently merged PR #5 (the macOS UI fixes, merge `0317afa`) and PR #6 (gateway
discovery and SSH-window detection robustness, merge `0e76076`). The safety branch was
rebased onto that updated `main`, so those two sets of changes now come from upstream rather
than fork feature branches. The safety additions remain the only difference from upstream
`main`.

The complete-backup gate, L3/voltage gates, switch snapshot/restore and optional
`restore-switch` final step still apply. The earlier live validation was on the v1.7.3-based
combination and the optional switch-restore step has still not been run; this rebased
combination has not yet been re-run on the vehicle.

Offline verification after this upstream sync: **156 tests passed, 1 optional password-crypt
test skipped**, using the full PSdZData, all five stock SWFLs and the private E-Sys
`resource.jar`.

## v1.7.5 integration in the safety fork (2027-01-01)

The safety branch was rebased onto upstream `f0c7990` (v1.7.5). Upstream removed the
two-option GUI flash selector: **Patch SWFL and unlock SSH** now always uses **Fast flash**.
Slow flash remains available in the core and CLI. At HU IP `0.0.0.0` the GUI shows the
ethernet-connection popup and disables unlock, and the CLI still refuses before erase.

The complete-backup gate for `130.026.001`, L3/voltage gates, switch snapshot/restore and
optional `restore-switch` final step remain in place. The fork version string is
`1.7.5-safety`. The previous live validation was on the v1.7.3-based combination; this
v1.7.5-based combination has not yet been re-run on the vehicle. The complete helper remains
limited to the `130.026.001` baseline.

Offline verification on this safety branch after the v1.7.5 rebase: **156 tests passed, 1
optional password-crypt test skipped**, using the full PSdZData, all five stock SWFLs and the
private E-Sys `resource.jar`.

## v1.7.6 integration in the safety fork (2027-01-01)

The safety branch was rebased onto upstream `d30e2f9` (v1.7.6). This adopts the fixed
2,043-byte UBIFS data node for the `130.026.001` EVFS patch (the 16-byte stub version) and
the hard SSH-open block: the GUI reports “SSH is already unlocked. Patch not possible” and
disables patching, and `unlock` refuses with code 2 before any changes. The visual order of
the GUI readiness checks puts that hard block ahead of the complete-backup gate.
Upstream v1.7.7 later replaced that hard block with the confirmation described in the
v1.7.8 integration section below.

The complete-backup gate, L3/voltage gates, switch snapshot/restore and optional
`restore-switch` final step remain in place. The fork version string is `1.7.6-safety`.
Upstream reports a successful locked-unit run with the new 2,043-byte node. The earlier live
validation on this fork used the v1.7.3-based combination and the older patch layout, so the
v1.7.6-based safety branch has not yet been re-run on the vehicle. The complete helper
remains limited to the `130.026.001` baseline.

Offline verification on this safety branch after the v1.7.6 rebase: **154 tests passed, 1
optional password-crypt test skipped**, using the full PSdZData, all five stock SWFLs and the
private E-Sys `resource.jar`.

## v1.7.8 integration in the safety fork (2027-01-02)

The safety branch was rebased onto upstream `3cdb04b` (v1.7.8), which includes v1.7.7's
SSH-open warning/confirmation and v1.7.8's per-run logging. This supersedes the v1.7.6 hard
block: an already-open port 22 now produces the explicit “Do you really want to continue
anyway?” choice; No aborts before any change, and Yes runs the pipeline. The CLI uses the
same prompt, with `--force-reflash` or non-interactive `--yes` as explicit consent.

The fork's complete-backup gate still applies before the SSH-open rerun readiness. For
`130.026.001`, the GUI keeps Patch SWFL and unlock disabled until a verified complete
NCD/CPS + `/coding` backup exists; only then does it show the SSH-open message and enable
the confirmation flow. VIN-matched original switch snapshots can again be reused on an
SSH-open rerun, as well as by the `root-window` recovery path. The fork version string is
`1.7.8-safety`.

v1.7.8 adds a timestamped regular log and optional Wireshark/Npcap `.pcapng` capture per GUI
unlock attempt. These files contain the VIN, LAN addresses and diagnostic/flash payloads;
keep them private. A missing dumpcap does not block the unlock and the regular log is still
saved.

Offline verification on this safety branch after the v1.7.8 rebase: **171 tests passed, 1
optional password-crypt test skipped**, using the full PSdZData, all five stock SWFLs and the
private E-Sys `resource.jar`.

## GUI post-pipeline complete coding restore (v1.7.8 integration, 2027-01-02)

For `130.026.001`, SSH Exploiter now chains the complete helper restore after the existing
unlock pipeline returns success with `pipeline_status == "ok"` and a verified complete
backup. The app stays busy and reports the restoring phase; the final success dialog is
shown only after the helper verifies the six `/coding` files, CAFD, NCD/CPS and
`HMI.service` active.

If the helper stage fails, the GUI warns, keeps debug SSH open and the verified backup
intact, and tells the operator to retry the helper rather than flash again. The ready state
also reports the helper failure, points to the manual retry and keeps another flash
disabled. The optional original-switch restore remains separate. The helper accepts the
GUI's already-verified root password in-process and uses a route-derived local IPv4; its
CLI remains unchanged for manual recovery.

Since v1.7.7, an otherwise successful run that leaves debug SSH open shows the
SSH-open readiness message and asks for confirmation before another patch. The
helper-failure guard is separate and keeps another patch disabled while it is active. The
complete helper remains limited to the `130.026.001` baseline.

The v1.7.8 per-run text log and optional Wireshark capture cover both the upstream pipeline
and the automatic helper restore: the capture starts before `cmd_unlock` and stops only
after the complete restore returns. The UI then saves the regular log and announces the
pair after the final result.

Offline verification on this v1.7.8-based follow-up: **190 tests passed, 1 optional
password-crypt test skipped**. The new GUI finalization has not yet been run on a vehicle.
