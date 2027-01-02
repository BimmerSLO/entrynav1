# EntryNav1 SSH unlock

> ## ⚠ IMPORTANT — update the head unit first
> **The head unit must first be fully updated to the latest I-Step using the latest matching
> PSdZData** (for example with E-Sys/ISTA) **before this tool can be used.** Only after that
> update is complete should you select that same latest PSdZData in SSH Exploiter and use the
> patch/unlock. If the HU's BTLD or SWFL_00002465 versions do not match the selected PSdZData,
> the tool refuses the patch. This tool is not a replacement for the I-Step / PSdZData update.

**Windows downloads:** [GitHub Release v1.7.8](https://github.com/BimmerSLO/entrynav1/releases/tag/v1.7.8)
— SSH Exploiter only (EXE, launcher, ZIP and SHA-256 checksums). v1.7.8 adds per-run
dual logging: when **Patch SWFL and unlock SSH** finishes, the app saves the ordinary text
log and a Wireshark-readable `.pcapng` packet trace under `Documents\SSH Exploiter Logs\`
and shows both paths. Packet capture uses Wireshark's `dumpcap`/Npcap and is optional.
The v1.7.7 SSH-open warning with the explicit **“Do you really want to continue anyway?”**
choice and the v1.7.6 2,043-byte UBIFS node fix remain included.

**Support:** This is a free, independent project. If it helped you and you feel generous,
you can [send a PayPal donation to @BimmerSLO](https://paypal.me/BimmerSLO). Thank you!

SSH-enable tooling for the first-generation BMW/MINI **EntryNav1** (`HU_ENTRYNAV`,
ARMv7 Linux, software 130.026.001). The repository contains:

- **SSH Exploiter** — the single Tkinter desktop application: select full PSdZData or an
  SWFL_00002465-only folder, read the HU, verify the BTLD/SWFL match, derive or load L3/L4
  keys, verify the root password against the EVFS crypt hash, then patch and unlock;
- the shared Python unlock/restore core and offline EVFS builder;
- an offline EVFS **builder for all five supported PSdZData `swfl_00002465` versions**.

No BMW firmware, L3/L4 keys, passwords, VINs or other private data are in this repository.
SSH Exploiter derives L3/L4 from the selected PSdZData at runtime by default. Optionally,
**Choose INI…** loads L3/L4 keys and the SSH password from a local `entrynav1.ini`
(in `.gitignore`, never committed) to bypass the PSdZData/E-Sys derivation and password
prompt. It reads the root password hash from the stock EVFS.

> **Status and risk.** The 130_026_001 profile and the CLI unlock flow were exercised on our
> bench unit on 2026-12-29; the v1.6.0 fast-transfer and original-page root-window restore
> were exercised on it on 2026-12-31 (the final bench validation used a test-only support-gate
> bypass after earlier SVK experiments; the Tk GUI wrapper was not part of the live run).
> The stock-SWFL-only restore was live-verified on 2026-12-31. The integrated pipeline
> (patch/unlock → stock restore → coding restore → final 100A/100E mode audit → exact
> SVK comparison) was then completed live on the same unit: it returned `0`, left both
> modes at `0`, and the final 24-entry SVK was identical to the CAFD-complete starting
> snapshot. The SSH-open confirmation callback was briefly replaced by a hard block in
> v1.7.6 and restored as a yes/no warning in v1.7.7; the Tk dialogs were not part of that
> earlier live run.
> The same full pipeline was rerun successfully after the v1.7.2 fail-closed IP guard and
> after the v1.7.3 flash-mode selector change on 2027-01-01.
> The Slow-flash pipeline was also validated live with a DHCP-assigned HU IP in v1.7.4
> (both 7,403-block transfers, return code 0, 24-entry SVK match).
> The v1.7.6 2,043-byte-node candidate was unlocked from a locked bench unit (SSH closed)
> on 2027-01-01; the patched debug-manager MD5 readback succeeded and the pipeline ended
> with return code 0, modes 0/0 and the same 24-entry SVK.
> v1.7.7's SSH-open confirmation was live-tested on the already-unlocked bench on 2027-01-02:
> declining showed one prompt, made no changes and returned ssh_open_declined; accepting
> showed the same warning, ran the full pipeline to return code 0, left modes 0/0, and the
> final 24-entry SVK matched.
> v1.7.8 dual logging was live-tested on 2027-01-02 through the real GUI worker: it saved
> the regular `.log` and a 63 MB Wireshark `.pcapng` (28,213 frames: HSFZ TCP, SSH, DHCP,
> ARP) for the complete successful pipeline (return code 0, modes 0/0, 24-entry SVK match).
> The 010_006_019, 130_008_003, 130_009_004 and 130_016_001 patches are built offline and
> hash-verified but have **not been flashed on a unit**. This is not a supported BMW
> procedure. Use only on your own bench hardware, with a tested E‑Sys / stock-SWFL recovery
> path and stable power.

## Supported EVFS versions

All five `swfl_00002465` versions from our PSdZData collections are handled. The builder selects
the profile from the SHA-256 of the stock SWFL you supply.

| EVFS version | debug manager | stock SHA-256 | patched SWFL SHA-256 | status |
|---|---|---|---|---|
| `010_006_019` | `debug_mode_manager-3.5.0` | `85163e65…b9722227` | `f18c8bb9…82de18b6` | offline-built, not flashed |
| `130_008_003` | `debug_mode_manager-3.9.0` | `d7e1df20…b325096a` | `05e2e0c0…91eb660e` | offline-built, not flashed |
| `130_009_004` | `debug_mode_manager-3.9.0` | `86e8385c…8c66776e` | `5c378241…bc7fa0c8` | offline-built, not flashed |
| `130_016_001` | `debug_mode_manager-3.9.0` | `7c822251…89f92023` | `bcdc06fb…0f6dd870` | offline-built, not flashed |
| `130_026_001` | `debug_mode_manager-3.9.0` | `6ed24c48…ae233eb7` | `06a1a1de…98d80fb` | bench-verified path |

Full hashes are in [docs/PATCH_REPORT.md](docs/PATCH_REPORT.md).
The EVFS number is `SWFL_00002465`; BTLD must be `00001ABA` (the tested unit is 130.026.001).
This is the full set of EVFS images in our local PSdZData, **not a claim of universal
EntryNav1 support** — see [docs/COMPATIBILITY.md](docs/COMPATIBILITY.md) for known gaps and
how to report another variant.

Two version-specific details:

- **3.5.0** needs the equivalent return stub `mov r0,#0; mov pc,lr` rather than
  `mov r0,#0; bx lr`, because its LZO block + 2040-byte aligned slot has zero spare bytes.
- **130_008_003, 130_009_004 and 130_016_001** need LZMA preset 7 (16 MiB dictionary) to fit
  their fixed stream slots; the default 8 MiB dictionary is slightly too large. They are valid
  standard LZMA streams and round-trip, but these versions have not been booted on hardware yet.

## SSH Exploiter — the desktop app

**`ssh_exploiter.py`** is the only GUI in this repository:

0. **Prerequisite:** update the HU to the **latest I-Step** with the latest matching **PSdZData**
   first. This tool is only used after that update, on a HU whose software is already up to date.
1. **Select a source folder:**
   - **PSdZData folder…** — a full PSdZData root. It scans `security/` and the
     `swe/swfl/swfl_00002465.bin.*` / `swe/btld/btld_00001aba.bin.*` files.
   - **SWFL_00002465 folder…** — a folder that directly contains the collection of
     `swfl_00002465.bin.<version>` files. This mode needs no BTLD/security files, but it
     cannot derive keys, so an INI with L3/L4 keys is required.
2. **Optional: Choose INI…** — load a local INI containing L3/L4 keys and the SSH root
   password. If it contains both L3 and L4 for the HU's BTLD, those keys are used directly
   and **the PSdZData/E-Sys key derivation is bypassed**. A password in the INI is checked
   against the EVFS root hash and no password prompt is needed. Without an INI, keys are
   derived from full PSdZData (using E-Sys `resource.jar`) and the password is prompted.
   The INI can also override `gateway`, `tester_address`, timeouts, `f15a`, SSH hostkey and
   PuTTY tool paths; see [INI configuration](#ini-configuration).
   **Optional: E-Sys installation folder** — if you are using full PSdZData without INI key
   overrides, set this folder (Browse E-Sys…). Blank means auto-search. It is used only for
   automatic L3/L4 key derivation and has no effect when the INI supplies the keys.
3. **Connect & read HU** connects to the gateway (auto-discovered over UDP 6811 unless the
   INI supplies one) and reads VIN, IP,
   SSH state and the complete SVK inventory.
   It also reads **DID 100A — ENERGIESPARMODE** (0 normal, 1 production, 2 transport,
   3 flash). If the result is non-zero, the app sends `31 01 0F 0C 00` to set normal mode,
   reads DID 100A back to verify 00, and returns to the default session. The CLI preflight
   paths do the same. The flash flow also restores flash mode before every reset.
4. It compares the HU's **BTLD 00001ABA** and **SWFL_00002465** versions with the files in the
   selected PSdZData (including the stock SWFL SHA profile check).
5. Without INI key overrides it **automatically derives both the L3 and L4 RSA keys** for the HU's BTLD from
   `security/sec_auth_l3.xml` / `sec_auth_l4.xml` + `sec_security.lic` +
   `sec_keyreference.xml` and the E-Sys logo passphrase. There are no key files to select.
   The E-Sys `resource.jar` containing `bmw_logo.png` / `bmw_mini_logo.png` is read from the
   selected E-Sys install folder, or searched automatically under `C:\EC-APPS\E-Sys*\lib\PsdZ\resource.jar`
   when the field is blank. An explicit selection replaces auto-search and must contain a
   `lib\PsdZ\resource.jar`; a direct resource.jar path also works. `--esys` is the script
   equivalent; `SSH_EXPLOITER_RESOURCE_JAR` can also override auto-search.
6. Without an INI password, **the only text the user enters is the SSH root password.** It is checked against the
   root hash found in the selected stock EVFS: **DES crypt** (13-character hash) on the
   130_x builds; the older 010 build uses MD5-crypt and is handled as well. A wrong password
   aborts before any patch or flash.
7. Only when versions match, L3+L4 keys are available and the password matches does the
   **Patch SWFL and unlock SSH…** button enable the integrated unlock pipeline.

### Integrated unlock pipeline

The main unlock runs this sequence and reports each stage in the log:

1. Save the initial F101/SVK list, VIN, F15A and unit identity. The compatibility gate
   requires one supported `SWFL_00002465` and `BTLD_00001ABA`.
2. Read and save the CAFD coding backup. This happens on every run before any flash.
   **Restore coding afterwards** is checked by default. If the SVK has no CAFD entry,
   the GUI warns the user, unchecks the option, and disables it because coding restore is
   not possible without CAFD. If a later read finds CAFD, the option is enabled and
   checked again.
3. Flash the patched EVFS, create the temporary root window, write the persistent debug
   switch and verify the SSH unlock.
4. Automatically restore the original stock `SWFL_00002465` with the E-Sys-style
   `CheckProgrammingDependencies`/VIN (`F190`) finalization, then reboot and verify.
5. If the checkbox is ticked, restore the saved coding blocks, reset and verify.
6. **After the coding restore**, check the final modes: read and clear `100A`
   ENERGIESPARMODE and `100E` BETRIEBSMODE if non-normal, then read both back. A guard
   clear also happens during preflight before any flash, but the authoritative check is
   after coding so it proves the state left for the user. The final check occurs here,
   not before the coding restore.
7. Read F101 again and compare the complete final SVK multiset with the initial snapshot.
   The log lists every missing or extra record. Exit code `0` means the whole pipeline
   matched; `6` means the stock SWFL restore failed or did not verify; `7` means the final
   mode check failed; `8` means the final SVK differs from the start (for example, CAFD
   is missing when coding restore was not selected).
   For any missing entries, the log and GUI say what to do next: missing SWFL → flash
   the HU (stock SWFL/E-Sys flash); missing CAFD → restore/code CAFD (E-Sys coding);
   both missing → both actions. Other missing entries recommend a full E-Sys flash.

### Faster direct-HU transfer

The gateway connection caps the UDS maximum block length at about 4 KiB. For the flash data
phase, SSH Exploiter now follows E-Sys's route: it enters extended session on the gateway,
sends `31 01 10 0E` (ActivateProgrammingMode), waits for the HU's own port 6801 to open, and
connects there for the actual flash. That listener negotiates 65,525-byte blocks (65,523 data
bytes); the 30.2 MB bench transfer completed in **28.5 s** (462 blocks) instead of ~20 minutes
over the gateway. While transferring, the app also sends `3E 80` TesterPresent to functional
address `0xDF` every two seconds, as E-Sys does; without it the HU dropped the direct
connection after 256 blocks. After the flash reset the app sends `31 01 10 10 01` (RC_SDB), waits 30 s, then
`31 01 10 0F` (RC_AAM), matching E-Sys and allowing the HU to leave the programming-mode
F186 state and boot the app again.

**GUI: Fast flash only (v1.7.5):** the two-option GUI selector has been removed.
**Patch SWFL and unlock SSH** always uses **Fast flash**, the direct-HU listener. **Slow
flash was not removed from the core:** the CLI still supports `--flash-mode slow` (the
legacy 4 KiB gateway path, about 21 minutes per EVFS flash) and the deprecated alias
`--allow-gateway-fallback`. The unlock pipeline needs a nonzero IPv4 address from DID
`172A` in either mode, because the post-flash temporary SSH window is reached over IP. At
`0.0.0.0` the GUI shows “Head unit is not connected to the ethernet. Check connections.
Patch and unlock is not possible.” and keeps the button disabled; `unlock` refuses
**before any EVFS erase or write**, while standalone `restore --flash-mode slow` remains
available as emergency recovery without a HU IP. If direct activation or listener opening
fails with a valid IP, the flash also refuses before erase.

### Coding backup and restore

The backup is always read before the EVFS erase: coding blocks `0x3000–0x3007` and the
pre-commit `0x37FE` timestamp over UDS (Coding session + L3 auth), saved as a private JSON
file under `<work_dir>\coding_backups\`.

The checkbox is **checked by default** and only controls whether that backup is written
back. If the connected SVK has no CAFD record, the app warns, unchecks, and disables it
(and checks it again only after a later read finds CAFD). When ticked, the restore happens
**after** the stock SWFL restore has completed:
write the original blocks and NCD signature, commit (`31 01 0F 01`, requiring the `00`
success byte seen from E-Sys), restore the timestamp, verify `37FE` and block readback,
reset and verify. The final SVK comparison is the authority on whether CAFD came back.

The live run on 2026-12-31 confirmed that this restore path recreates the missing CAFD
entry after the stock SWFL restore: the final F101 was back to the 24-entry CAFD-complete
starting snapshot. If the final check fails, code the HU with E‑Sys; the backup is
retained. Backups contain car-specific coding data — keep them local/private. The CLI
option is `--restore-coding`. With the option off, the pipeline still restores the stock
SWFL, checks modes and compares the SVK; the expected result on our bench is a mismatch
because the stock flash removes CAFD.

The live-verified stock-SWFL-only restore (before this pipeline wrapper) restored
`SWFL_00002465` to F101 (23 entries, CAFD absent) with CheckMemory `00` and CPD status
`01`. The full chained sequence with coding restore enabled was then live-verified on
2026-12-31 with the same successful end state recorded in the status note above.

### Run logs and Wireshark trace

At the end of every **Patch SWFL and unlock SSH** attempt — success, failure, or a declined
SSH-open confirmation — the app writes two timestamped files and shows their paths:

- `Documents\SSH Exploiter Logs\entrynav1-YYYYMMDD-HHMMSS.log` — the ordinary text log,
  the same content shown in the GUI log pane;
- `Documents\SSH Exploiter Logs\entrynav1-YYYYMMDD-HHMMSS.pcapng` — a Wireshark-readable
  packet trace of the attempt.

The trace is captured by Wireshark/Npcap's `dumpcap.exe`. The app auto-detects Wireshark in
its standard install location/PATH; `ENTRYNAV1_DUMPCAP` can point to a specific `dumpcap.exe`.
It captures the ENET adapter selected for the gateway route (falling back to all
non-loopback adapters; `ENTRYNAV1_CAPTURE_INTERFACE` can force an interface). The BPF filter
includes HSFZ TCP 6801, UDP discovery 6811, SSH 22, DHCP 67/68, ARP and ICMP. A trace can be
large because the EVFS payload is included.

If Wireshark/dumpcap is not installed or capture cannot start, the unlock still runs and the
regular `.log` is still saved; the app reports `Wireshark trace: NOT AVAILABLE` with the reason.
The output folder can be changed with `ENTRYNAV1_LOG_DIR`. These logs contain the VIN, LAN
addresses and diagnostic payloads/coding-related metadata — keep them local/private and do
not attach them publicly without reviewing them.

Run from source:

```powershell
python -m pip install -r requirements.txt
python ssh_exploiter.py
# optionally prefill the path:
python ssh_exploiter.py --psdzdata C:\Data\psdzdata
# optionally prefill a local INI:
python ssh_exploiter.py --psdzdata C:\Data\psdzdata --ini entrynav1.ini
```

On macOS, the app applies an explicit light palette to its classic Tk labels/text
and window background, matching the `clam` ttk theme. This keeps the content readable
when macOS is in Dark Mode; the remaining native dialogs follow the system appearance.

The macOS GUI also keeps sections 1–3 in a vertically scrollable pane on shorter
windows, leaving the patch section and log fixed. The primary Connect and Unlock
buttons use a larger bold platform font for easier clicking.

The bottom status line reports the outcome of the last HU read or unlock attempt
(success, warning, failure, cancellation, or no change) instead of leaving the
in-progress message visible. The pre-patch confirmation is a themed modal dialog
with **Patch** and **Cancel** buttons instead of the platform's generic OK button.

**macOS runtime requirement:** use a Python built against **Tcl/Tk 8.6.13 or
newer**. Tk 8.6.12 has an Aqua event-loop bug where buttons and entries can
ignore clicks until the window regains focus, especially after a message box or
when the pointer is over the window as it opens. Tk 8.6.13 and newer contain the
fix. Check the version with:

```sh
python -c 'import tkinter as tk; r = tk.Tk(); print(r.tk.call("info", "patchlevel")); r.destroy()'
```

Use a current Python.org build or a conda-forge environment with `tk>=8.6.13`.

Build its windowed EXE:

```powershell
python build_exe.py
```

This creates `dist\SSH_Exploiter.exe`, `dist\Run_SSH_Exploiter.cmd` and a copy of
`entrynav1.example.ini`. Use the `.cmd` launcher for the same local-TEMP reason as before.
An INI is optional: choose it in the app to use your own L3/L4 keys and SSH password.

![SSH Exploiter preview](docs/images/ssh_exploiter_preview.png)

Offline checks with the real PSdZData confirm the five SWFL versions, exact L3/L4 key
derivation, shadow-hash extraction and DES password verification. The live Connect/Read HU
path could not be re-tested because the bench HU was offline; the HU inventory screen was
smoke-tested with synthetic SVK data.

Offline diagnostic (works without a HU):

```powershell
python ssh_exploiter.py --self-test --psdzdata C:\Data\psdzdata
# optional: set SSH_EXPLOITER_SELF_TEST_PASSWORD to also verify the DES password check
```

### Compatibility reporting for other EntryNav1 variants

The app deliberately refuses unknown BTLD/EVFS versions. After **Connect & read HU** succeeds,
**Save compatibility report…** is enabled even when the unit is unsupported. It writes a
JSON report with the full SVK inventory (including HWEL, BTLD and SWFL versions),
F101 F15A, PSdZData version lists and the support decision/errors. It omits the VIN, L3/L4
key values, root crypt hash, password and IP addresses. The report includes the observed
energy-saving mode after the preflight check/clear.

The same sanitized report can be generated without the GUI, without asking for a password:

```powershell
python ssh_exploiter.py --compat-report .\entrynav1-compat.json --psdzdata C:\Data\psdzdata
# optional if gateway autodiscovery is ambiguous:
#   --gateway 169.254.96.86
```

`--compat-report` checks the HU and exits; it never enters a flash session, after a normal
energy mode has been verified. Like the GUI preflight, if DID `100A` is non-zero it sets
normal mode first (`31 01 0F 0C 00`). It writes no coding data or firmware and asks for no
password. This is useful for collecting evidence from other EntryNav1 units.

Please attach that JSON to a GitHub issue if you have another EntryNav1 hardware/software
revision. The report is the evidence needed to add and test support safely. See
[docs/COMPATIBILITY.md](docs/COMPATIBILITY.md).

## INI configuration (optional)

An INI is optional for full PSdZData mode and **required for SWFL-only mode**. Use
**Choose INI…** in SSH Exploiter (or `--ini entrynav1.ini`) to load L3/L4 keys and the SSH
root password from a local file. If both L3 and L4 are present for the HU's BTLD, they are
used directly and PSdZData/E-Sys key derivation is bypassed. The INI password is verified
against the EVFS root hash before unlocking and is then used without prompting.

Copy [`entrynav1.example.ini`](entrynav1.example.ini) to `entrynav1.ini` (ignored by Git).
The real file may contain secrets; never commit it. If you do not select an INI, full
PSdZData mode derives the keys from security files + E-Sys `resource.jar` and prompts for
the SSH password when you start the unlock.

The INI can hold **key paths**:

```ini
[keys]
l3_00001ABA = keys/l3_00001ABA.py
l4_00001ABA = keys/l4_00001ABA.py
```

or **inline numeric key values** (same names `N`, `D`, `E`, `MODLEN`), which override paths:

```ini
[L3_00001ABA]
N = 0x...
D = 0x...
E = 65537
MODLEN = 256

[L4_00001ABA]
N = 0x...
D = 0x...
E = 65537
MODLEN = 256
```

Optional connection/tool fields honored by SSH Exploiter: `gateway` (blank = auto-discover
over UDP 6811), `tester_address`, `f15a` (blank or `auto` = read from this car's F101;
explicit 13 bytes = override), `work_dir`, the timeout values, and
`[ssh] password`, `hostkey_sha256`, `plink`, `pscp`. Relative paths resolve from the INI
file's folder. The legacy `stock_swfl` field is ignored by SSH Exploiter — the selected
source folder supplies the SWFL files.

## CLI

```powershell
# offline: build the correct patched SWFL for whichever stock version you give it
python entrynav1_ssh_unlock.py build `
    C:\Data\psdzdata\swe\swfl\swfl_00002465.bin.130_026_001 `
    .\swfl_00002465_patched.bin

# preflight (shows VIN, SVK, EVFS version, patchability, SSH state; clears non-normal energy mode)
python entrynav1_ssh_unlock.py preflight --gateway 169.254.96.86

# full unlock; it builds automatically from the supplied stock SWFL
python entrynav1_ssh_unlock.py unlock `
    --gateway 169.254.96.86 `
    --stock-swfl C:\Data\psdzdata\swe\swfl\swfl_00002465.bin.130_026_001 `
    --l3-key .\private\l3_00001ABA.py

# emergency recovery: reflash the stock EVFS over UDS
python entrynav1_ssh_unlock.py restore ... --stock-swfl ... --l3-key ...
```

`unlock` prompts for the SSH password before flashing if it is not in
`ENTRYNAV1_SSH_PASSWORD`/`--password-file`. If TCP 22 is already open, `unlock` warns
**“SSH is already open at <IP>. Do you really want to continue anyway?”** and asks for
consent before any change; declining aborts with no changes. On the CLI,
`--force-reflash` skips the prompt, and non-interactive `--yes` counts as consent. In the
GUI, clicking **Patch SWFL and unlock SSH** displays the yes/no popup; No leaves no changes.
`unlock` requires a nonzero HU IP for either flash mode and stops before the erase at
`0.0.0.0`. `restore` defaults to fast and also requires it; for emergency recovery without a
HU IP use `restore --flash-mode slow`. Use `--flash-mode slow` to force the legacy gateway
path (~21 minutes per EVFS flash; ~42 minutes for the full unlock) for either command. `--allow-gateway-fallback` is a deprecated alias for slow mode.
`unlock` and `restore` read this car's 13-byte F15A fingerprint from the F101 header
automatically. If the car does not return it, pass the value explicitly with
`--f15a`; the tool will not fall back to another car's captured value. Other
subcommands: `root-window` to resume at an existing SSH window.

## Offline tests

```powershell
$env:ENTRYNAV1_STOCK_SWFL_DIR = 'C:\Data\psdzdata\swe\swfl'
python -m unittest discover -s tests -v
```

The builder tests read the stock SWFL files from that directory and verify their expected
patched hashes (point it at a folder holding all five to cover every profile). Without the
environment variable those tests are skipped; INI and inventory parser tests still run.

## How the unlock works

1. Build a patched EVFS from your own stock SWFL: put `mov r0,#0` at the start of
   `DebugModeManager::check_debug_mode()` in the EVFS `/bin/debug_mode_manager-*`, so the
   temporary boot selects the Linux-debug branch and starts `sshd`.
2. Flash the patched EVFS over UDS (session 02 + L3 SecurityAccess + F15A + erase +
   three RequestDownload segments + CheckMemory + reset). CheckMemory returns `01` for the
   patched image by design (stock SWE descriptor).
3. Catch the brief root SSH window. Upload the original 4 KiB debug-manager page saved from
   the stock SWFL during the build, write it at page 2 with
   `dd ... bs=4096 seek=2 conv=notrunc`, then verify the restored file's original MD5.
4. Write `/var/opt/firewall/switch` = two bytes `04 86` (valid debug value; mode 0644) into
   the separate `/var` ext4 partition.
5. Reboot. Stock EVFS + stock debug manager read the switch, choose debug mode, start
   `sshd`, and FIS stays valid. The original file on the tested unit was 29,052 bytes.

The exact stock-switch test: `0x0486 % 0x269 == 0x21D` -> debug branch.

## Files

| File | What it is |
|---|---|
| `ssh_exploiter.py` | SSH Exploiter — the only GUI: PSdZData or SWFL-folder picker, optional INI overrides, HU/SVK read, password-gated patch/unlock. |
| `entrynav1_psdzdata.py` | PSdZData/SWFL-folder scan, logo/session-key derivation of L3+L4, EVFS shadow hash + crypt verify. |
| `entrynav1_coding.py` | UDS coding backup/restore (0x3000–0x3007, 0x37FE timestamp, readback check). |
| `entrynav1_compat.py` | Sanitized JSON compatibility-report builder (SVK/F15A/support decision; no VIN or secrets). |
| `entrynav1_trace.py` | Timestamped `.log`/`.pcapng` pair creation and Wireshark dumpcap/Npcap capture wrapper. |
| `entrynav1_ssh_unlock.py` | CLI + shared unlock/inspect core. |
| `entrynav1_evfs_patch.py` | EVFS profile table and offline patched-SWFL builder (5 versions). |
| `entrynav1_evfs_discover.py` | Maintainer aid: locate/examine the debug-manager candidate in a future stock EVFS. |
| `entrynav1_uds.py` | HSFZ/UDS transport, SVK, VIN (F190), L3 auth, flash-prep. |
| `entrynav1_config.py` | INI reader for connection, SSH and inline/path L3/L4 keys. |
| `entrynav1.example.ini` | Template only; copy to `entrynav1.ini`. |
| `build_exe.py`, `requirements-build.txt` | PyInstaller one-file windowed SSH Exploiter EXE build (`python build_exe.py`). |
| `docs/TECHNICAL.md`, `docs/PATCH_REPORT.md`, `docs/RESULTS.md`, `docs/COMPATIBILITY.md` | Protocol details, verified results and compatibility/contribution status. |

## Safety / secrets

- `.gitignore` excludes `entrynav1.ini`, key/password files, firmware, work output and host keys.
- Never commit `l3_*.py`, `l4_*.py`, `entrynav1.ini`, stock/patch firmware or VIN-bearing logs.
- E-Sys was not needed for version alignment in our case; it was only used earlier to capture
  the UDS flash sequence. The tool replays that sequence itself.
- If anything fails after the flash, do not keep retrying the patch. Reflash the matching stock
  EVFS with `restore` (or a full E-Sys HU update with HTTP transfer disabled).
- Do not flash while driving. Use a bench supply. Do not leave the temporary binary patch in
  place; FIS watches it and earlier testing produced a reboot loop.

## Licence

MIT. Independent research project; not affiliated with BMW, Magneti Marelli or Apple.
