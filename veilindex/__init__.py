"""VeilIndex: a local privacy gateway for document retrieval."""
import os

# Privacy boundary: nothing in this package may phone home. Set before any library import.
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("DO_NOT_TRACK", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
if os.environ.get("VEILINDEX_ONLINE") != "1":  # only scripts/setup downloads models
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"

__version__ = "1.0.0"


def _full_speed() -> None:
    """Windows 11 parks windowless processes on slow cores at low clock. Measured here: 5x slower inference."""
    if os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32")
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    # PROCESS_POWER_THROTTLING_STATE: version 1, control execution speed, state off.
    state = (wintypes.ULONG * 3)(1, 1, 0)
    kernel.SetProcessInformation(kernel.GetCurrentProcess(), 4, ctypes.byref(state), ctypes.sizeof(state))


_full_speed()
