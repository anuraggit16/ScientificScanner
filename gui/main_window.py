import numpy as np
import os
import time
from datetime import datetime

from PyQt6.QtWidgets import (
    QMainWindow, QWidget,
    QHBoxLayout, QVBoxLayout,
    QLabel, QPushButton,
    QDoubleSpinBox, QTextEdit, QComboBox
)
from PyQt6.QtCore import Qt, QTimer, QThread, pyqtSignal
from PyQt6.QtGui import QImage, QPixmap


# ================= SCAN WORKER =================
class ScanWorker(QThread):
    update_status = pyqtSignal(float, float, str)

    def __init__(self, x_steps, y_steps, step_size, folder, exposure, speed):
        super().__init__()
        self.x_steps = x_steps
        self.y_steps = y_steps
        self.step_size = step_size
        self.folder = folder
        self.exposure = exposure
        self.speed = speed
        self.running = True

    def run(self):
        for i in range(self.x_steps):
            for j in range(self.y_steps):

                if not self.running:
                    return

                x = i * self.step_size
                y = j * self.step_size

                # motion speed delay
                time.sleep(1.0 / max(self.speed, 0.1))

                # exposure delay
                time.sleep(self.exposure)

                # timestamp
                timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S.%f")[:-3]

                # fake image (future real camera here)
                img = np.random.randint(0, 255, (300, 400), dtype=np.uint8)

                filename = f"{self.folder}/img_x{i}_y{j}_{timestamp}.png"

                self.update_status.emit(
                    x, y,
                    f"Captured X={x:.3f}, Y={y:.3f}, T={timestamp}"
                )

    def stop(self):
        self.running = False


# ================= MAIN WINDOW =================
class MainWindow(QMainWindow):

    def __init__(self):
        super().__init__()

        self.worker = None

        self.setWindowTitle("Scientific Scanner PRO")
        self.setFixedSize(1300, 750)

        # position
        self.x_pos = 0.0
        self.y_pos = 0.0

        # safety limits
        self.x_min = -100
        self.x_max = 100
        self.y_min = -100
        self.y_max = 100

        # central
        central = QWidget()
        self.setCentralWidget(central)

        main_layout = QVBoxLayout()

        # STATUS
        self.status = QLabel()
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status.setStyleSheet("background:black;color:cyan;padding:6px;")
        main_layout.addWidget(self.status)

        # CENTER
        center = QHBoxLayout()

        # LEFT PANEL
        left = QVBoxLayout()

        self.step_value = QDoubleSpinBox()
        self.step_value.setRange(0.0000001, 100000)
        self.step_value.setDecimals(8)
        
        self.step_unit = QComboBox()
        self.step_unit.addItems(["nm", "µm", "mm", "cm"])

        left.addWidget(QLabel("Step Size"))
        left.addWidget(self.step_value)
        left.addWidget(self.step_unit)

        btn_up = QPushButton("Y +")
        btn_down = QPushButton("Y -")
        btn_left = QPushButton("X -")
        btn_right = QPushButton("X +")

        btn_up.clicked.connect(lambda: self.move(0, 1))
        btn_down.clicked.connect(lambda: self.move(0, -1))
        btn_left.clicked.connect(lambda: self.move(-1, 0))
        btn_right.clicked.connect(lambda: self.move(1, 0))

        left.addWidget(btn_up)
        left.addWidget(btn_down)
        left.addWidget(btn_left)
        left.addWidget(btn_right)

        # CAMERA
        center_box = QVBoxLayout()

        self.camera_label = QLabel()
        self.camera_label.setFixedSize(600, 400)
        self.camera_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.camera_label.setStyleSheet("background:#111;")

        center_box.addWidget(self.camera_label)

        # RIGHT PANEL
        right = QVBoxLayout()

        self.move_speed = QDoubleSpinBox()
        self.move_speed.setRange(0.1, 1000)
        self.move_speed.setValue(10)

        right.addWidget(QLabel("Move Speed"))
        right.addWidget(self.move_speed)

        self.exposure_value = QDoubleSpinBox()
        self.exposure_value.setRange(0.000001, 10)
        self.exposure_value.setValue(0.05)

        self.exposure_unit = QComboBox()
        self.exposure_unit.addItems(["µs", "ms", "s"])

        right.addWidget(QLabel("Exposure"))
        right.addWidget(self.exposure_value)
        right.addWidget(self.exposure_unit)

        self.start_btn = QPushButton("START SCAN")
        self.stop_btn = QPushButton("STOP")

        self.start_btn.clicked.connect(self.start_scan)
        self.stop_btn.clicked.connect(self.stop_scan)

        right.addWidget(self.start_btn)
        right.addWidget(self.stop_btn)

        # layout add
        center.addLayout(left, 1)
        center.addLayout(center_box, 3)
        center.addLayout(right, 1)

        main_layout.addLayout(center)

        # LOG
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        main_layout.addWidget(self.log)

        central.setLayout(main_layout)

        # timers
        self.timer = QTimer()
        self.timer.timeout.connect(self.update_status)
        self.timer.start(100)

        self.cam_timer = QTimer()
        self.cam_timer.timeout.connect(self.update_camera)
        self.cam_timer.start(200)

        self.create_scan_folder()

    # ================= UTIL =================
    def create_scan_folder(self):
        base = "data/scans"
        os.makedirs(base, exist_ok=True)

        self.current_scan_folder = os.path.join(
            base,
            f"scan_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        )

        os.makedirs(self.current_scan_folder, exist_ok=True)

    def get_step_mm(self):
        v = self.step_value.value()
        u = self.step_unit.currentText()

        if u == "nm":
            return v * 1e-6
        if u == "µm":
            return v * 1e-3
        if u == "mm":
            return v
        if u == "cm":
            return v * 10

    def get_exposure_s(self):
        v = self.exposure_value.value()
        u = self.exposure_unit.currentText()

        if u == "µs":
            return v * 1e-6
        if u == "ms":
            return v * 1e-3
        if u == "s":
            return v

    # ================= MOTION =================
    def move(self, dx, dy):

        step = self.get_step_mm()
        speed = self.move_speed.value()

        nx = self.x_pos + dx * step
        ny = self.y_pos + dy * step

        # safety limits
        if nx < self.x_min or nx > self.x_max:
            self.log.append("X limit reached")
            return

        if ny < self.y_min or ny > self.y_max:
            self.log.append("Y limit reached")
            return

        time.sleep(1.0 / max(speed, 0.1))

        self.x_pos = nx
        self.y_pos = ny

        self.log.append(f"Moved → X:{nx:.3f}, Y:{ny:.3f}")

    # ================= STATUS =================
    def update_status(self):
        self.status.setText(f"X: {self.x_pos:.3f} | Y: {self.y_pos:.3f}")

    # ================= CAMERA =================
    def update_camera(self):
        img = np.random.randint(0, 255, (400, 600), dtype=np.uint8)

        qimg = QImage(img.data, 600, 400, 600, QImage.Format.Format_Grayscale8)
        pixmap = QPixmap.fromImage(qimg)

        self.camera_label.setPixmap(
            pixmap.scaled(self.camera_label.size(), Qt.AspectRatioMode.KeepAspectRatio)
        )

    # ================= SCAN =================
    def start_scan(self):

        self.log.append("Scan Started")

        step = self.get_step_mm()
        exposure = self.get_exposure_s()
        speed = self.move_speed.value()

        x_steps = 5
        y_steps = 5

        self.create_scan_folder()

        self.worker = ScanWorker(
            x_steps,
            y_steps,
            step,
            self.current_scan_folder,
            exposure,
            speed
        )

        self.worker.update_status.connect(self.on_scan_update)
        self.worker.start()

    def stop_scan(self):
        if self.worker:
            self.worker.stop()
            self.log.append("Scan Stopped")

    def on_scan_update(self, x, y, msg):
        self.x_pos = x
        self.y_pos = y
        self.update_status()
        self.log.append(msg)