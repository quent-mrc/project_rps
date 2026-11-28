import sys
from PySide6.QtWidgets import QApplication

import config
from ui.main_window import MainWindow


def main():
    app = QApplication(sys.argv)

    if config.STYLE_PATH.exists():
        app.setStyleSheet(config.STYLE_PATH.read_text(encoding="utf-8"))

    window = MainWindow()
    window.showMaximized()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()