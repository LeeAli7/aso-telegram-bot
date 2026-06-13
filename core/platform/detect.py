from core.platform.base import BasePlatform


def detect_platform() -> str:
    return BasePlatform.detect()
