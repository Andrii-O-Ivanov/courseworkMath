"""Точка входу: програма розв'язання задачі оптимального завантаження механізмів."""

import ctypes
import sys

from gui import App


def enable_high_dpi():
    """Чіткий інтерфейс на екранах з масштабуванням (лише Windows)."""
    if sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass


if __name__ == "__main__":
    enable_high_dpi()
    App().mainloop()
