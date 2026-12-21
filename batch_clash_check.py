"""兼容入口：转发至 google_ip_check.cli.main batch（保持旧命令行习惯可用）。"""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from google_ip_check.cli.main import main as _gip_main  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    raw = sys.argv[1:] if argv is None else argv
    return _gip_main(["batch", *raw])


if __name__ == "__main__":
    sys.exit(main())
