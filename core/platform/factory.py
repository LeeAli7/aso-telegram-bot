from core.platform.base import BasePlatform
from core.platform.detect import detect_platform


def get_platform() -> BasePlatform:
    name = detect_platform()
    if name == "windows":
        from core.platform.windows import WindowsPlatform
        return WindowsPlatform()
    elif name == "termux":
        from core.platform.termux import TermuxPlatform
        return TermuxPlatform()
    else:
        from core.platform.linux import LinuxPlatform
        return LinuxPlatform()
