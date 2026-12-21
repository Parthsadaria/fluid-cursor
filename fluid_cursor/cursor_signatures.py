import ctypes
from ctypes import wintypes
import hashlib
import struct

user32 = ctypes.WinDLL("user32", use_last_error=True)
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

HICON = wintypes.HANDLE
HBITMAP = wintypes.HANDLE
HDC = wintypes.HANDLE
HGDIOBJ = wintypes.HANDLE

BI_RGB = 0
DIB_RGB_COLORS = 0


class ICONINFO(ctypes.Structure):
    _fields_ = [
        ("fIcon", wintypes.BOOL),
        ("xHotspot", wintypes.DWORD),
        ("yHotspot", wintypes.DWORD),
        ("hbmMask", HBITMAP),
        ("hbmColor", HBITMAP),
    ]


class BITMAP(ctypes.Structure):
    _fields_ = [
        ("bmType", wintypes.LONG),
        ("bmWidth", wintypes.LONG),
        ("bmHeight", wintypes.LONG),
        ("bmWidthBytes", wintypes.LONG),
        ("bmPlanes", wintypes.WORD),
        ("bmBitsPixel", wintypes.WORD),
        ("bmBits", ctypes.c_void_p),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class RGBQUAD(ctypes.Structure):
    _fields_ = [
        ("rgbBlue", ctypes.c_ubyte),
        ("rgbGreen", ctypes.c_ubyte),
        ("rgbRed", ctypes.c_ubyte),
        ("rgbReserved", ctypes.c_ubyte),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [
        ("bmiHeader", BITMAPINFOHEADER),
        ("bmiColors", RGBQUAD * 256),
    ]


user32.GetIconInfo.argtypes = [HICON, ctypes.POINTER(ICONINFO)]
user32.GetIconInfo.restype = wintypes.BOOL

gdi32.GetObjectW.argtypes = [HGDIOBJ, ctypes.c_int, ctypes.c_void_p]
gdi32.GetObjectW.restype = ctypes.c_int

gdi32.CreateCompatibleDC.argtypes = [HDC]
gdi32.CreateCompatibleDC.restype = HDC

gdi32.DeleteDC.argtypes = [HDC]
gdi32.DeleteDC.restype = wintypes.BOOL

gdi32.GetDIBits.argtypes = [
    HDC,
    HBITMAP,
    wintypes.UINT,
    wintypes.UINT,
    ctypes.c_void_p,
    ctypes.POINTER(BITMAPINFO),
    wintypes.UINT,
]
gdi32.GetDIBits.restype = ctypes.c_int

gdi32.DeleteObject.argtypes = [HGDIOBJ]
gdi32.DeleteObject.restype = wintypes.BOOL


def _extract_1bpp_mask(
    hdc: int, hbm_mask: int, width: int, full_height: int
) -> bytes | None:
    """Extracts 1-bpp top-down mask bytes with padding bits zeroed."""
    if not hbm_mask or width <= 0 or full_height <= 0:
        return None
    stride = ((width + 31) // 32) * 4
    buf_size = stride * full_height
    buf = (ctypes.c_ubyte * buf_size)()

    bmi = BITMAPINFO()
    bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    bmi.bmiHeader.biWidth = width
    bmi.bmiHeader.biHeight = -full_height
    bmi.bmiHeader.biPlanes = 1
    bmi.bmiHeader.biBitCount = 1
    bmi.bmiHeader.biCompression = BI_RGB

    lines = gdi32.GetDIBits(
        hdc, hbm_mask, 0, full_height, ctypes.byref(buf), ctypes.byref(bmi), DIB_RGB_COLORS
    )
    if lines == 0:
        return None

    raw = bytearray(buf)
    rem_bits = width & 7
    last_byte_idx = (width - 1) // 8
    tail_mask = (0xFF << (8 - rem_bits)) & 0xFF if rem_bits else 0xFF
    for row in range(full_height):
        row_off = row * stride
        raw[row_off + last_byte_idx] &= tail_mask
        for b in range(last_byte_idx + 1, stride):
            raw[row_off + b] = 0
    return bytes(raw)


def _is_monochrome_blank(mask_bytes: bytes, width: int, half_h: int) -> bool:
    """Returns True if AND mask is all 1s and XOR mask is all 0s (transparent cursor: none)."""
    stride = ((width + 31) // 32) * 4
    full_bytes_per_row = width // 8
    rem_bits = width & 7
    tail_mask = (0xFF << (8 - rem_bits)) & 0xFF if rem_bits else 0xFF

    and_off = 0
    xor_off = half_h * stride
    for row in range(half_h):
        r_and = and_off + row * stride
        r_xor = xor_off + row * stride
        for b in range(full_bytes_per_row):
            if mask_bytes[r_and + b] != 0xFF or mask_bytes[r_xor + b] != 0x00:
                return False
        if rem_bits:
            if (mask_bytes[r_and + full_bytes_per_row] & tail_mask) != tail_mask:
                return False
            if (mask_bytes[r_xor + full_bytes_per_row] & tail_mask) != 0:
                return False
    return True


def hash_cursor_bitmap(h_cursor: int) -> str | None:
    """
    Safely hashes the bitmap of an HCURSOR via GetIconInfo + GetDIBits.
    Always deletes hbmMask and hbmColor in a finally block to prevent GDI leaks.
    Returns a 16-char sha256 hex digest or None if blank (cursor: none) / invalid.
    """
    if not h_cursor:
        return None

    ii = ICONINFO()
    if not user32.GetIconInfo(HICON(h_cursor), ctypes.byref(ii)):
        return None

    hdc = 0
    try:
        hdc = gdi32.CreateCompatibleDC(None)
        if not hdc:
            return None

        bm = BITMAP()
        if ii.hbmColor:
            if not gdi32.GetObjectW(ii.hbmColor, ctypes.sizeof(BITMAP), ctypes.byref(bm)):
                return None
            w = int(bm.bmWidth)
            h = abs(int(bm.bmHeight))
            if w <= 0 or h <= 0 or w > 512 or h > 512:
                return None

            buf_size = w * h * 4
            buf = (ctypes.c_ubyte * buf_size)()
            bmi = BITMAPINFO()
            bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi.bmiHeader.biWidth = w
            bmi.bmiHeader.biHeight = -h  # Top-down 32-bit BGRA
            bmi.bmiHeader.biPlanes = 1
            bmi.bmiHeader.biBitCount = 32
            bmi.bmiHeader.biCompression = BI_RGB

            lines = gdi32.GetDIBits(
                hdc,
                ii.hbmColor,
                0,
                h,
                ctypes.byref(buf),
                ctypes.byref(bmi),
                DIB_RGB_COLORS,
            )
            if lines == 0:
                return None

            color_bytes = bytes(buf)
            has_alpha = any(color_bytes[3::4])
            has_rgb = any(color_bytes)

            if not has_alpha and not has_rgb:
                # All-zero BGRA bitmap: check mask if present; if all transparent, reject
                if ii.hbmMask:
                    bm_m = BITMAP()
                    if gdi32.GetObjectW(ii.hbmMask, ctypes.sizeof(BITMAP), ctypes.byref(bm_m)):
                        mh = abs(int(bm_m.bmHeight))
                        mask_bytes = _extract_1bpp_mask(hdc, ii.hbmMask, w, mh)
                        if mask_bytes is None:
                            return None
                        # If single-plane AND mask has any 0 bit, cursor draws black pixels
                        stride = ((w + 31) // 32) * 4
                        if _is_monochrome_blank(mask_bytes, w, min(h, mh)) if mh >= h else True:
                            # Check if every active bit in AND mask is 1
                            full_b = w // 8
                            rem_b = w & 7
                            tail_m = (0xFF << (8 - rem_b)) & 0xFF if rem_b else 0xFF
                            all_one = True
                            for row in range(min(h, mh)):
                                ro = row * stride
                                if any(mask_bytes[ro + b] != 0xFF for b in range(full_b)):
                                    all_one = False
                                    break
                                if rem_b and (mask_bytes[ro + full_b] & tail_m) != tail_m:
                                    all_one = False
                                    break
                            if all_one:
                                return None
                else:
                    return None

            payload = struct.pack("<III", w, h, 1) + color_bytes
            return hashlib.sha256(payload).hexdigest()[:16]

        if ii.hbmMask:
            if not gdi32.GetObjectW(ii.hbmMask, ctypes.sizeof(BITMAP), ctypes.byref(bm)):
                return None
            w = int(bm.bmWidth)
            full_h = abs(int(bm.bmHeight))
            if w <= 0 or full_h < 2 or full_h % 2 != 0 or w > 512 or full_h > 1024:
                return None
            logical_h = full_h // 2

            mask_bytes = _extract_1bpp_mask(hdc, ii.hbmMask, w, full_h)
            if mask_bytes is None or _is_monochrome_blank(mask_bytes, w, logical_h):
                return None

            payload = struct.pack("<III", w, logical_h, 0) + mask_bytes
            return hashlib.sha256(payload).hexdigest()[:16]

        return None
    finally:
        if hdc:
            gdi32.DeleteDC(hdc)
        if ii.hbmMask:
            gdi32.DeleteObject(ii.hbmMask)
        if ii.hbmColor:
            gdi32.DeleteObject(ii.hbmColor)


class CursorSignatureMatcher:
    """Bounded cache mapping unseen HCURSOR handles to SHA-256 bitmap signatures."""

    MAX_CACHE = 128

    def __init__(self) -> None:
        self._cache: dict[int, tuple[str | None, str | None]] = {}
        self._grab_hashes: set[str] = set()
        self._grabbing_hashes: set[str] = set()

    def refresh_mappings(
        self, grab_hashes: list[str], grabbing_hashes: list[str]
    ) -> None:
        self._grab_hashes = set(grab_hashes)
        self._grabbing_hashes = set(grabbing_hashes)
        for h_cur, (digest, _) in list(self._cache.items()):
            self._cache[h_cur] = (digest, self._map_digest(digest))

    def _map_digest(self, digest: str | None) -> str | None:
        if digest is None:
            return None
        if digest in self._grabbing_hashes:
            return "grabbing"
        if digest in self._grab_hashes:
            return "grab"
        return None

    def clear_cache(self) -> None:
        self._cache.clear()

    def classify(self, h_cursor: int) -> tuple[str | None, str | None]:
        """Returns (digest_or_none, mapped_state_or_none) using a bounded O(1) cache."""
        if not h_cursor:
            return None, None
        entry = self._cache.get(h_cursor)
        if entry is not None:
            return entry

        digest = hash_cursor_bitmap(h_cursor)
        mapped = self._map_digest(digest)
        if len(self._cache) >= self.MAX_CACHE:
            oldest = next(iter(self._cache))
            del self._cache[oldest]
        self._cache[h_cursor] = (digest, mapped)
        return digest, mapped

    def hash_cursor(self, h_cursor: int) -> str | None:
        digest, _ = self.classify(h_cursor)
        return digest
