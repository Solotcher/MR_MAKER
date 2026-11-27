"""애플리케이션 진입점: python -m studiostem.app"""
from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from studiostem.ui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    win = MainWindow()
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
