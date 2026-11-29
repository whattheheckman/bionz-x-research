"""Shared pyusb backend selection for live Sony camera tools on Windows.

PMCA's generic libusb driver calls ``usb.core.find`` with no explicit backend, so pyusb picks the
first backend that loads: ``libusb1``, then ``openusb``, then ``libusb0``. On this project's Windows
host ``ctypes.util.find_library('libusb-1.0')`` returns ``None`` (no ``libusb-1.0.dll`` in the DLL
search path), so pyusb silently falls back to ``libusb0`` -> ``C:\\Windows\\System32\\libusb0.dll``
(libusb-win32). That backend only drives devices bound to the libusb-win32 kernel driver, so a
camera bound to WinUSB enumerates as zero devices and every tool reports "no camera found".

``libusb-package`` ships a ``libusb-1.0.dll`` in the virtualenv, and libusb 1.0's Windows backend
drives WinUSB-bound devices directly. Priming pyusb's ``libusb1`` backend with that DLL therefore
makes WinUSB-bound cameras visible without any driver re-binding (no Zadig step).

``usb.backend.libusb1.get_backend`` caches the loaded backend in a module global, so calling
``register_libusb1_backend()`` once before PMCA enumerates is enough: later bare ``get_backend()``
calls inside pyusb return the same primed object, and ``usb.core.find`` picks ``libusb1`` first.

Verified read-only on 2026-11-29 against a live ILCE-6100 (FW 1.00, serial-bearing WinUSB binding,
``Service=WinUSB`` for both ``054C:0D12`` and the ``054C:0336`` Senser service-mode ID): with this
registration ``054C:0D12`` enumerates as ``Sony ILCE-6100``, interface class ``0x08``, subclass
``0x06``, protocol ``0x50``; without it no ``054C`` device is visible at all.

The libusb-win32 route (re-binding in Zadig) remains valid, and is unaffected by this call: if the
``libusb1`` DLL cannot be loaded the caller may fall back to pyusb's default search order.
"""
from __future__ import annotations

__all__ = ["register_libusb1_backend"]


def register_libusb1_backend(*, required: bool = True) -> str | None:
    """Prime pyusb's ``libusb1`` backend with the bundled ``libusb-1.0`` DLL.

    Call once before PMCA enumerates USB devices. Returns the backend's module name (for receipts),
    or ``None`` when the DLL is unavailable and ``required`` is False.

    Raises:
        RuntimeError: ``required`` is True and ``libusb-package`` could not load its libusb 1.0 DLL.
    """
    try:
        import libusb_package
    except ImportError as exc:  # pragma: no cover - depends on the live-tool virtualenv
        if required:
            raise RuntimeError(
                "libusb-package is not installed; cannot drive WinUSB-bound cameras. "
                "Install it in the live-tool virtualenv or re-bind the camera to "
                "libusb-win32 with Zadig."
            ) from exc
        return None

    backend = libusb_package.get_libusb1_backend()
    if backend is None:
        if required:
            raise RuntimeError(
                "libusb-package could not load its libusb 1.0 DLL; WinUSB-bound cameras stay "
                "invisible to pyusb. Re-bind the camera to libusb-win32 with Zadig, or repair "
                "the libusb-package install."
            )
        return None
    return type(backend).__module__
