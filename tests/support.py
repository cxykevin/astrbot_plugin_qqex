"""测试引导：把插件包与 astrbot 替身放到导入路径上。"""

from __future__ import annotations

import sys
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
FAKE_PKGS = Path(__file__).resolve().parent / "fake_pkgs"


def bootstrap() -> None:
    """优先使用 astrbot 替身，避免依赖真实运行环境。"""
    for path in (str(PLUGIN_ROOT.parent), str(FAKE_PKGS)):
        if path not in sys.path:
            sys.path.insert(0, path)


bootstrap()
