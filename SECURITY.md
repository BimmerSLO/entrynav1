# Security / secrets

This repository intentionally contains no:

- L3 private key material or key files,
- vehicle root SSH password,
- VIN, chassis or other vehicle identifiers,
- BMW firmware / SWFL / UBI / UBIFS images,
- private SSH host keys.

The CLI reads the L3 key from a path you supply (keep it outside the repository) and asks for
the SSH password with `getpass` (not stored). Optional `ENTRYNAV1_SSH_PASSWORD` or
`--password-file` are local conveniences; do not commit them. SSH Exploiter can optionally
load a local `entrynav1.ini`, which may contain L3/L4 numeric key values (or paths) and the
SSH password. That INI is in `.gitignore`; only the placeholder `entrynav1.example.ini` is
committed. `.gitignore` also excludes the common key/password/firmware names.

By default SSH Exploiter derives the L3/L4 RSA keys in memory for the HU's BTLD from the
user-selected PSdZData security files and the E-Sys `resource.jar` logo passphrase. If it
is given an INI with both keys, it uses those values instead and does not need the PSdZData
security files or E-Sys; a SWFL-only folder plus such an INI is a supported read-only source
combination. It reads the root crypt hash from the stock EVFS and checks the password with
`passlib` before enabling any patch/flash. It does not write key values or the password to
logs or into the repository.

If **Restore coding afterwards (experimental)** is selected, the coding blocks read from the
HU are saved locally under `<work_dir>/coding_backups/`. Coding data is vehicle-specific and
may contain configuration details; keep those JSON backups private and never commit or post
them. They contain no password, but they are not redacted.

For automation, the password is passed to the local PuTTY `plink.exe`/`pscp.exe` process via
its `-pw` option, so it is visible to a local process-list viewer while a command runs. It is
not written to a file by this tool. If that is a concern, run the tool on a single-user bench
PC. On a hardened system, use a local PuTTY session with Pageant/auth instead of the password
options after modifying the wrapper.

Do not post your `l3_*.py`, passwords, full SVK dumps, VIN-coded diagnostic logs or BMW
firmware in issues. SVK inventories and error messages are usually enough for support.
