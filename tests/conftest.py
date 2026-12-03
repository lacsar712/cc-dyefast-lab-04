# -*- coding: utf-8 -*-
"""pytest 公共夹具：把染厂库固定在测试临时目录（db 懒读 DYEFAST_DATA）。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

# 兜底：未显式设置时也不要落到不可写的 /data。
os.environ.setdefault("DYEFAST_DATA", "/tmp/dyefast-test-default")
