import sys
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from ui.splash_screen import SplashScreen


def main():
    app = QApplication(sys.argv)

    # 1. Display splash screen immediately before heavy ML imports
    splash = SplashScreen()
    splash.set_status("Loading AI engine...")
    splash.show()
    app.processEvents()

    # 2. Load QSS stylesheet
    qss_path = Path(__file__).resolve().parent / "ui" / "styles" / "theme.qss"
    if qss_path.exists():
        app.setStyleSheet(qss_path.read_text(encoding="utf-8"))

    # 3. Import and initialize MainWindow + PyTorch + MediaPipe
    from ui.main_window import MainWindow

    splash.set_status("Initializing camera...")
    app.processEvents()

    window = MainWindow()

    def _reveal():
        if not window.isVisible():
            splash.close()
            window.show()

    # Close splash as soon as the first webcam frame arrives (8s fallback)
    window.ready.connect(_reveal)
    QTimer.singleShot(8000, _reveal)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
