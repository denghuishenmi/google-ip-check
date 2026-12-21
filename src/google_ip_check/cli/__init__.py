"""Rich 增强型命令行入口（无桌面 Linux / 脚本管道兜底，不做重型 TUI）。"""

from .main import main, render_batch_rich, render_single_rich

__all__ = ["main", "render_batch_rich", "render_single_rich"]
