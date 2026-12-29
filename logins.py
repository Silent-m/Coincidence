"""Remembered logins for the download programs, in the Windows Credential Manager.

Windows keeps them encrypted for this Windows user; nothing secret is written into the project
folder. They are used only while the box "Remember keys and passwords on this computer" in
"Advanced settings" of the interface is ticked (data/interface.json). On other systems nothing
is stored. Any program of the same Windows user can read them. Standard library only.
"""
import ctypes
import json
import os

SETTINGS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "interface.json")
SITES = {"eumetsat": "Coincidence: EUMETSAT", "earthdata": "Coincidence: NASA Earthdata"}   # names in Windows
AVAILABLE = os.name == "nt"
NOT_FOUND = 1168                                 # Windows: there is no such entry


class _Credential(ctypes.Structure):             # CREDENTIALW of wincred.h
    _fields_ = [("Flags", ctypes.c_uint32), ("Type", ctypes.c_uint32), ("TargetName", ctypes.c_wchar_p),
                ("Comment", ctypes.c_wchar_p), ("LastWritten", ctypes.c_uint32 * 2),
                ("BlobSize", ctypes.c_uint32), ("Blob", ctypes.c_void_p), ("Persist", ctypes.c_uint32),
                ("AttributeCount", ctypes.c_uint32), ("Attributes", ctypes.c_void_p),
                ("TargetAlias", ctypes.c_wchar_p), ("UserName", ctypes.c_wchar_p)]


def _windows():
    """The Windows functions, with their argument types."""
    api = ctypes.WinDLL("advapi32", use_last_error=True)
    api.CredWriteW.argtypes = [ctypes.POINTER(_Credential), ctypes.c_uint32]
    api.CredReadW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
                              ctypes.POINTER(ctypes.POINTER(_Credential))]
    api.CredDeleteW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32]
    api.CredFree.argtypes, api.CredFree.restype = [ctypes.c_void_p], None
    return api


def settings():
    """The remembered choices of the interface; empty if there are none or the file is damaged."""
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            found = json.load(f)
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def remembered():
    """True if the box is ticked and this computer can keep logins."""
    return AVAILABLE and settings().get("remember_logins") is True


def read(site):
    """(name, secret) kept for this site, or None. The box is not looked at."""
    if not AVAILABLE:
        return None
    api, found = _windows(), ctypes.POINTER(_Credential)()
    if not api.CredReadW(SITES[site], 1, 0, ctypes.byref(found)):
        return None
    try:
        c = found.contents
        secret = ctypes.string_at(c.Blob, c.BlobSize).decode("utf-16-le") if c.BlobSize else ""
        return (c.UserName, secret) if c.UserName and secret else None
    finally:
        api.CredFree(found)


def use(site):
    """(name, secret) if the box is ticked and they are kept, or None."""
    return read(site) if remembered() else None


def save(site, name, secret):
    """Keep a login that worked, if the box is ticked. Returns True if it is kept."""
    if not remembered():
        return False
    blob = secret.encode("utf-16-le")
    buffer = ctypes.create_string_buffer(blob, len(blob))
    c = _Credential(Type=1, TargetName=SITES[site], BlobSize=len(blob),      # Type 1: generic
                    Blob=ctypes.cast(buffer, ctypes.c_void_p), Persist=2, UserName=name)   # 2: this computer
    return bool(_windows().CredWriteW(ctypes.byref(c), 0))


def delete_all():
    """Delete the kept logins of this program. Returns True if none is left."""
    if not AVAILABLE:
        return True
    api, gone = _windows(), True
    for target in SITES.values():
        if not api.CredDeleteW(target, 1, 0) and ctypes.get_last_error() != NOT_FOUND:
            gone = False
    return gone
