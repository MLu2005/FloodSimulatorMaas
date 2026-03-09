import sys
import json
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QTextEdit
)

from simulation.engine.engine import SimulationEngine, EngineConfig
from simulation.scenarios.load import load_scenario


def project_src_dir() -> Path:
    """
    Zwraca katalog 'src' niezależnie od katalogu uruchomienia.
    Zakładamy, że ten plik jest w: src/ui/<ten_plik>.py
    """
    return Path(__file__).resolve().parents[1]  # .../src


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Maastricht Sim – Desktop")
        self.resize(1200, 800)

        self.state_view = QTextEdit()
        self.state_view.setReadOnly(True)
        self.state_view.setMinimumHeight(250)

        src_dir = project_src_dir()

        # ✅ poprawna ścieżka do scenariusza
        scenario_path = src_dir / "simulation" / "scenarios" / "dev.yaml"
        if not scenario_path.exists():
            raise FileNotFoundError(f"Nie znaleziono pliku scenariusza: {scenario_path}")

        scenario = load_scenario(str(scenario_path))

        self.engine = SimulationEngine(
            EngineConfig(tick_dt_s=scenario.tick_dt_s, out_dir=scenario.out_dir)
        )

        self.status = QLabel("Status: ready")
        self.status.setTextInteractionFlags(Qt.TextSelectableByMouse)

        btn_start = QPushButton("Start")
        btn_stop = QPushButton("Stop")

        btn_start.clicked.connect(self.start_engine)
        btn_stop.clicked.connect(self.stop_engine)

        top = QHBoxLayout()
        top.addWidget(btn_start)
        top.addWidget(btn_stop)
        top.addStretch(1)
        top.addWidget(self.status)

        root = QVBoxLayout()
        root.addLayout(top)
        root.addWidget(self.state_view)

        container = QWidget()
        container.setLayout(root)
        self.setCentralWidget(container)

        # refresh UI periodically
        self.timer = QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.refresh_status)
        self.timer.start()

        # ✅ jeśli chcesz "na sztywno" jak wcześniej:
        # self.state_path = src_dir.parent / "data" / "runs" / "dev" / "sim_state.json"

        # ✅ lepsze: czytaj state z out_dir scenariusza (jeśli engine zapisuje tam sim_state.json)
        self.state_path = Path(scenario.out_dir) / "sim_state.json"

    def start_engine(self):
        self.engine.start()
        self.status.setText("Status: engine running")

    def stop_engine(self):
        self.engine.stop()
        self.status.setText("Status: engine stopped")

    def refresh_status(self):
        # label
        self.status.setText(
            f"Status: {self.engine.state.status} | tick={self.engine.state.tick}"
        )

        # JSON view
        if self.state_path.exists():
            try:
                text = self.state_path.read_text(encoding="utf-8")
                obj = json.loads(text)
                pretty = json.dumps(obj, ensure_ascii=False, indent=2)
                self.state_view.setPlainText(pretty)
            except Exception as e:
                self.state_view.setPlainText(f"Cannot read state: {e}")
        else:
            self.state_view.setPlainText(f"No state file yet: {self.state_path}")

    def closeEvent(self, event):
        try:
            self.engine.stop()
        except Exception:
            pass
        event.accept()


def main():
    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()