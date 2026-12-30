#!/usr/bin/env python3
"""PSdZData scanning and key material for EntryNav1 BTLD 00001ABA.

- scans a PSdZData folder (security files, SWFL/BTLD versions)
- derives L3/L4 RSA private keys for a BTLD from sec_auth_l3/l4.xml +
  sec_security.lic + sec_keyreference.xml + the E-Sys resource.jar logos
- finds the root password hash in the stock EVFS UBIFS
- verifies a password against DES crypt (and MD5-crypt for the 010 build)
"""
from __future__ import annotations

import base64
import hashlib
import io
import lzma
import os
import pathlib
import re
import struct
import xml.etree.ElementTree as ET
import zipfile

from entrynav1_evfs_patch import EVFS_VERSIONS, profile_for_stock


class PszDataError(RuntimeError):
    pass


# --------------------------------------------------------------------------
# PSdZData scan
# --------------------------------------------------------------------------
def _index_swfl_2465(directory):
    out = {}
    for f in directory.glob("swfl_00002465.bin.*"):
        m = re.fullmatch(r"swfl_00002465\.bin\.(\d{3}_\d{3}_\d{3})", f.name)
        if m and f.is_file():
            out[m.group(1)] = f
    return out


def scan_psdzdata(path):
    """Scan a PSdZData root (the folder containing security/, swe/, ...)."""
    p = pathlib.Path(path).expanduser().resolve()
    if (p / "psdzdata" / "security" / "sec_auth_l3.xml").is_file():
        p = p / "psdzdata"
    elif p.name.lower() == "security" and (p / "sec_auth_l3.xml").is_file():
        p = p.parent
    sec = p / "security"
    required = ["sec_auth_l3.xml", "sec_auth_l4.xml", "sec_security.lic", "sec_keyreference.xml"]
    if not sec.is_dir() or any(not (sec / f).is_file() for f in required):
        raise PszDataError("select the PSdZData folder (it must contain security/sec_auth_l3.xml, "
                           "sec_auth_l4.xml, sec_security.lic, sec_keyreference.xml)")
    swe = p / "swe"
    swfl_dir = swe / "swfl"
    btld_dir = swe / "btld"
    if not swfl_dir.is_dir() or not btld_dir.is_dir():
        raise PszDataError("PSdZData swe/swfl or swe/btld folder is missing")

    swfl_2465 = _index_swfl_2465(swfl_dir)
    btld_1aba = {}
    for f in btld_dir.glob("btld_00001aba.bin.*"):
        m = re.fullmatch(r"btld_00001aba\.bin\.(\d{3}_\d{3}_\d{3})", f.name, re.IGNORECASE)
        if m and f.is_file():
            btld_1aba[m.group(1)] = f
    return {
        "root": p, "security": sec,
        "swfl_dir": swfl_dir, "btld_dir": btld_dir,
        "swfl_2465": swfl_2465, "btld_1aba": btld_1aba,
        "security_files": {f: (sec / f) for f in required},
        "patchable_versions": sorted(set(swfl_2465) & set(EVFS_VERSIONS)),
        "mode": "psdzdata",
    }


def scan_swfl_folder(path):
    """Scan a folder that directly contains swfl_00002465.bin.<version> files.

    This is the lightweight alternative to a full PSdZData tree: it has no
    security/ files or BTLD files, so the INI must provide the L3+L4 keys.
    """
    p = pathlib.Path(path).expanduser().resolve()
    if not p.is_dir():
        raise PszDataError("not a folder: %s" % p)
    swfl_2465 = _index_swfl_2465(p)
    if not swfl_2465:
        raise PszDataError("folder contains no swfl_00002465.bin.<version> files")
    return {
        "root": p, "security": None,
        "swfl_dir": p, "btld_dir": None,
        "swfl_2465": swfl_2465, "btld_1aba": {},
        "security_files": {},
        "patchable_versions": sorted(set(swfl_2465) & set(EVFS_VERSIONS)),
        "mode": "swfl-only",
    }


def scan_source(path):
    """Auto-detect a full PSdZData root or an SWFL_00002465-only folder."""
    p = pathlib.Path(path).expanduser().resolve()
    if (p / "security").is_dir() or (p / "swe").is_dir() or (p / "psdzdata").is_dir():
        return scan_psdzdata(path)
    return scan_swfl_folder(path)


def find_swe_file(scan, kind, number, version):
    """kind: 'swfl' or 'btld'; number e.g. 0x2465; version tuple (130,26,1)."""
    ver = "%03d_%03d_%03d" % version
    d = scan["swfl_dir"] if kind.lower() == "swfl" else scan["btld_dir"]
    if d is None:
        return None
    f = d / ("%s_%08x.bin.%s" % (kind.lower(), number, ver))
    return f if f.is_file() else None


# --------------------------------------------------------------------------
# Logo -> passphrase -> PKCS12 -> session AES key
# --------------------------------------------------------------------------
def _logo_pixels_to_hex(png_bytes):
    import warnings

    from PIL import Image

    img = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    w, h = img.size
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # Pillow deprecation of getdata()
        px = list(img.getdata())
    by_array = []
    for y in range(h):
        for x in range(w):
            if y * x <= 0:
                continue
            r, g, b, a = px[y * w + x]
            by_array.append(r & 3)
            by_array.append(g & 3)
            by_array.append(b & 3)
    out = []
    n5 = 0
    while n5 + 2 < len(by_array):
        n3 = by_array[n5] | (by_array[n5 + 1] << 2) | (by_array[n5 + 2] << 4)
        n5 += 3
        cc = (n3 & 0xFF) + 32
        if cc == 95:
            break
        out.append(chr(cc))
    hex_str = "".join(c for c in out if c in "0123456789abcdefABCDEF")
    if len(hex_str) % 2:
        hex_str = hex_str[:-1]
    return hex_str


def _passphrases_from_logo_bytes(logo_bytes, mini_bytes):
    from Crypto.Cipher import AES

    logo_hex = _logo_pixels_to_hex(logo_bytes)
    mini_hex = _logo_pixels_to_hex(mini_bytes)
    data_bytes = bytes.fromhex(logo_hex)
    key_bytes = bytes.fromhex(mini_hex)
    if len(key_bytes) < 16:
        raise PszDataError("mini-logo did not yield a 16-byte AES key")
    cipher = AES.new(key_bytes[:16], AES.MODE_CBC, iv=b"\x00" * 16)
    plain = cipher.decrypt(data_bytes[: len(data_bytes) - (len(data_bytes) % 16)])
    pad = plain[-1]
    if 0 < pad < 16:
        plain = plain[:-pad]
    root = ET.fromstring(plain)
    return {n.get("id"): (n.text or "").strip() for n in root.findall(".//passphrase")}


def _logos_from_resource_jar(path):
    try:
        with zipfile.ZipFile(path) as z:
            names = z.namelist()
            logo = next((n for n in names if n.lower() == "bmw_logo.png"), None)
            mini = next((n for n in names if n.lower() == "bmw_mini_logo.png"), None)
            if logo and mini:
                return z.read(logo), z.read(mini)
    except (OSError, zipfile.BadZipFile, KeyError):
        pass
    return None


def _candidate_logo_sources(psdz_root, resource_jar=None):
    seen = []
    def add(label, logo, mini):
        if (label, logo, mini) not in seen:
            seen.append((label, logo, mini))

    explicit = resource_jar or os.environ.get("SSH_EXPLOITER_RESOURCE_JAR")
    jars = []
    if explicit:
        p = pathlib.Path(explicit).expanduser()
        if p.is_file():
            jars.append(p)
        elif p.is_dir():
            for rel in ("lib/PsdZ/resource.jar", "resource.jar"):
                q = p / rel
                if q.is_file():
                    jars.append(q)
            try:
                jars += list(p.glob("E-Sys*/lib/PsdZ/resource.jar"))
                jars += list(p.glob("*/lib/PsdZ/resource.jar"))
            except OSError:
                pass
        jars = list(dict.fromkeys(jars))
    else:
        roots = []
        for candidate in (pathlib.Path("C:/EC-APPS"), pathlib.Path(os.environ.get("ProgramFiles", "C:/Program Files")),
                          pathlib.Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")),
                          pathlib.Path(psdz_root).parent, pathlib.Path(psdz_root).parent.parent):
            if candidate.is_dir() and candidate not in roots:
                roots.append(candidate)
        for root in roots:
            try:
                jars += list(root.glob("E-Sys*/lib/PsdZ/resource.jar"))
                if root.name not in ("EC-APPS",):
                    jars += list(root.glob("*/lib/PsdZ/resource.jar"))
                    jars += list(root.glob("resource.jar"))
            except OSError:
                pass
    for jar in dict.fromkeys(jars):
        if jar.is_file():
            x = _logos_from_resource_jar(jar)
            if x:
                add("resource.jar: %s" % jar, x[0], x[1])
    if not explicit:
        # also allow two loose files next to PSdZData or the app
        for d in (pathlib.Path(psdz_root).parent, pathlib.Path(psdz_root), pathlib.Path(__file__).resolve().parent):
            a = d / "bmw_logo.png"; b = d / "bmw_mini_logo.png"
            if a.is_file() and b.is_file():
                add("logos: %s" % d, a.read_bytes(), b.read_bytes())
    return seen


def _p12_bytes_from_lic(path):
    root = ET.parse(path).getroot()
    b64 = "".join((root.text or "").split())
    return base64.b64decode(b64)


def _tld_private_key(p12, password):
    import warnings

    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.serialization import pkcs12
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # old BER-encoded PKCS12 in sec_security.lic
        key, _cert, _extra = pkcs12.load_key_and_certificates(p12, password.encode())
    if key is None:
        raise PszDataError("no private key in sec_security.lic with this password")
    return key.private_bytes(serialization.Encoding.PEM,
                            serialization.PrivateFormat.TraditionalOpenSSL,
                            serialization.NoEncryption())


def _session_aes_key(sec, tld_key_pem, level):
    from Crypto.Cipher import PKCS1_v1_5
    from Crypto.PublicKey import RSA

    root = ET.parse(sec / "sec_keyreference.xml").getroot()
    token = "refKey_AS_L%d" % level
    target = None
    for sk in root.findall(".//SessionKey"):
        if token in (sk.findtext("Reference") or ""):
            target = sk.findtext("keyData")
            break
    if not target:
        raise PszDataError("%s not found in sec_keyreference.xml" % token)
    rsakey = RSA.import_key(tld_key_pem)
    aes = PKCS1_v1_5.new(rsakey).decrypt(bytes.fromhex(target.strip()), None)
    if aes is None:
        raise PszDataError("RSA decryption of %s session key failed" % token)
    return aes


def _auth_keydata(sec, level, btld):
    xml = sec / ("sec_auth_l%d.xml" % level)
    root = ET.parse(xml).getroot()
    want = str(btld).upper().zfill(8)
    for ak in root.iter("AuthenticationKey"):
        bl = (ak.findtext("BL_ID") or "")
        m = re.search(r"btld-([0-9A-Fa-f]{8})", bl)
        if m and m.group(1).upper() == want:
            kd = ak.findtext("keyData")
            if kd:
                elem = ak.find("keyData")
                return bl, elem.get("signatureScheme"), elem.get("digestAlg"), kd.strip()
    raise PszDataError("no AuthenticationKey for BTLD %s in %s" % (want, xml.name))


def derive_keys(psdz, btld, resource_jar=None, log=None):
    """Derive both L3 and L4 RSA keys for btld from a scan_psdzdata() result.

    Returns {'L3': mapping, 'L4': mapping, 'resource_jar': label, 'L3_bl_id':..., ...}
    The returned mappings use the same L3_N/L3_D/L3_E/L3_MODLEN keys as
    entrynav1_uds.load_l3_key().  Nothing is written to disk.
    """
    from Crypto.Cipher import AES
    from Crypto.PublicKey import RSA

    sec = psdz["security"]
    sources = _candidate_logo_sources(psdz["root"], resource_jar)
    if not sources:
        explicit = resource_jar or os.environ.get("SSH_EXPLOITER_RESOURCE_JAR")
        if explicit:
            raise PszDataError("no resource.jar with bmw_logo.png/bmw_mini_logo.png found in "
                               "the selected E-Sys location: %s" % explicit)
        raise PszDataError("no E-Sys resource.jar with bmw_logo.png/bmw_mini_logo.png found; "
                           "select the E-Sys installation folder or set SSH_EXPLOITER_RESOURCE_JAR")
    last = None
    for label, logo_b, mini_b in sources:
        try:
            pws = _passphrases_from_logo_bytes(logo_b, mini_b)
            passphrase = pws.get("0")
            if not passphrase:
                raise PszDataError("logo passphrases have no id 0")
            sha1_hex = hashlib.sha1(passphrase.encode()).hexdigest().upper()
            tld = _tld_private_key(_p12_bytes_from_lic(sec / "sec_security.lic"), sha1_hex)
            out = {"resource_jar": label}
            for level in (3, 4):
                aes = _session_aes_key(sec, tld, level)
                bl, scheme, digest, kd = _auth_keydata(sec, level, btld)
                dec = AES.new(aes, AES.MODE_CBC, iv=b"\x00" * 16).decrypt(bytes.fromhex(kd))
                pad = dec[-1]
                if 0 < pad < 16:
                    dec = dec[:-pad]
                k = RSA.import_key(dec)
                modlen = (k.n.bit_length() + 7) // 8
                out["L%d" % level] = {
                    "L%d_N" % level: k.n, "L%d_D" % level: k.d,
                    "L%d_E" % level: k.e, "L%d_MODLEN" % level: modlen,
                }
                out["L%d_bl_id" % level] = bl
            return out
        except Exception as exc:  # try the next resource.jar / logo source
            last = exc
            if log:
                log("  key source failed: %s (%s)" % (label, exc))
    raise PszDataError("could not derive L3/L4 keys from PSdZData: %s" % (last,)) from last


# --------------------------------------------------------------------------
# Root shadow hash from the stock EVFS UBIFS
# --------------------------------------------------------------------------
UBIFS_MAGIC = bytes.fromhex("31181006")


def find_root_shadow_hash(stock_swfl):
    """Scan all UBIFS data nodes in a stock EVFS SWFL and return root hash text.

    Returns {'hash': '<crypt hash>', 'kind': 'des-crypt'|'md5-crypt', 'offset': int}.
    """
    profile = profile_for_stock(stock_swfl)
    d = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE)
    ubi = d.decompress(stock_swfl[8:8 + profile["stream_len"]])
    if not d.eof or len(ubi) != profile["ubi_len"]:
        raise PszDataError("could not decompress stock EVFS UBI")
    lzo = None
    try:
        import lzo as _lzo
        lzo = _lzo
    except ImportError:
        pass
    pos = 0
    while True:
        off = ubi.find(UBIFS_MAGIC, pos)
        if off < 0:
            break
        pos = off + 1
        if off + 48 > len(ubi):
            continue
        nlen = struct.unpack_from("<I", ubi, off + 16)[0]
        if ubi[off + 20] != 1 or nlen < 48 or off + nlen > len(ubi):
            continue
        ctype = struct.unpack_from("<H", ubi, off + 44)[0]
        usize = struct.unpack_from("<I", ubi, off + 40)[0]
        try:
            if ctype == 1:
                if lzo is None:
                    continue
                block = lzo.decompress(ubi[off + 48:off + nlen], False, usize)
            elif ctype == 0:
                block = ubi[off + 48:off + 48 + usize]
            else:
                continue
        except Exception:
            continue
        for m in re.finditer(rb"root:([^:\r\n]+):(\d+):(\d+):", block):
            h = m.group(1)
            if h == b"x":
                continue
            if len(h) == 13:
                kind = "des-crypt"
            elif h.startswith(b"$1$"):
                kind = "md5-crypt"
            else:
                continue
            return {"hash": h.decode("ascii"), "kind": kind, "offset": off}
    raise PszDataError("root shadow hash not found in stock EVFS")


def verify_password(password, shadow_hash, kind=None):
    """Check a plaintext password against the EVFS root crypt hash."""
    from passlib.hash import des_crypt, md5_crypt

    if kind is None:
        kind = "des-crypt" if len(shadow_hash) == 13 else "md5-crypt" if shadow_hash.startswith("$1$") else "unknown"
    try:
        if kind == "des-crypt":
            return bool(des_crypt.verify(password, shadow_hash))
        if kind == "md5-crypt":
            return bool(md5_crypt.verify(password, shadow_hash))
    except Exception:
        return False
    return False
