"""兼容入口：转发至 google_ip_check.cli.main（支持旧命令 python run_all.py / --clash-all / --json）。"""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from google_ip_check.cli.main import main as _gip_main  # noqa: E402


def main() -> int:
    argv = sys.argv[1:]
    if "--clash-all" in argv:
        rest = [a for a in argv if a != "--clash-all"]
        return _gip_main(["batch", *rest])
    if "--web" in argv:
        rest = [a for a in argv if a != "--web"]
        return _gip_main(["web", *rest])
    return _gip_main(["probe", *argv])


if __name__ == "__main__":
    sys.exit(main())
