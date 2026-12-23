"""CubeScope desktop viewer for the 10 Hz CubeIMU stream."""
from collections import deque
from datetime import datetime
from math import atan2, cos, degrees, hypot, radians, sin
from time import monotonic
import sys

from PySide6.QtCore import Qt, QPointF, QRectF, QSettings, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QInputDialog, QLabel, QProgressBar, QPushButton,
    QMessageBox, QVBoxLayout, QWidget,
)

from attitude import EDGE_TWIST, Tracker, angles, corner_mount
from cube_view import AXIS, CubeView, dot, matrix
from sensor_session import Profile, Stream, load_profile, profile_path


MINT = "#65e3c1"
TEXT = "#e9f1fb"
MUTED = "#9cabbc"
AMBER = "#ffbc76"
CAL_COUNT = 80
BALANCE_KEY = "balance/up_imu"

STYLE = """
QWidget { background:#111a25; color:#e9f1fb; font-family:'Segoe UI'; font-size:14px; }
QLabel { background:transparent; }
QFrame#header { background:#111a25; border-bottom:1px solid #2b3949; }
QFrame#rail { background:#141f2c; border-left:1px solid #2b3949; }
QFrame#balance { background:rgba(14,24,35,225); border:1px solid #304458; border-radius:11px; }
QFrame#balance QPushButton { padding:5px 10px; font-size:13px; }
QPushButton#zeroBalance:enabled { color:#65e3c1; border-color:#397263; }
QPushButton { font-weight:600; color:#e2edf7; padding:7px 15px; border-radius:7px;
  border:1px solid #405064; background:#1d2b3a; }
QPushButton:hover { background:#2a3c50; border-color:#6b8298; }
QPushButton:pressed { background:#354c62; }
QPushButton#primary { background:#65e3c1; color:#09231e; border:none; padding:11px; }
QPushButton#primary:hover { background:#90efd2; }
QPushButton:disabled, QPushButton#primary:disabled { color:#778698; background:#202e3e; }
QProgressBar { background:#293849; border:0; border-radius:3px; }
QProgressBar::chunk { background:#65e3c1; border-radius:3px; }
"""


def icon():
    pix = QPixmap(72,72)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(MINT), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.drawPolygon(QPolygonF([QPointF(x,y) for x,y in [(36,5),(63,20),(63,52),(36,67),(9,52),(9,20)]]))
    for x,y in ((9,20),(63,20),(36,67)):
        p.drawLine(36,35,x,y)
    p.end()
    return pix


def label(text, size=14, color=TEXT, weight=400, mono=False):
    l = QLabel(text)
    family = "Consolas" if mono else "Segoe UI"
    l.setStyleSheet(f"color:{color};font:{weight} {size}px '{family}';")
    return l


def row(parent, *widgets, gap=10):
    layout = QHBoxLayout()
    layout.setSpacing(gap)
    for widget in widgets:
        if widget is None:
            layout.addStretch()
        else:
            layout.addWidget(widget)
    parent.addLayout(layout)
    return layout


def line(parent):
    bar = QFrame()
    bar.setStyleSheet("background:#304052;")
    bar.setFixedHeight(1)
    parent.addWidget(bar)


class TiltTarget(QWidget):
    """Top-down view of the reference axis, aligned with the camera azimuth."""
    def __init__(self, cube):
        super().__init__()
        self.setFixedSize(78, 78)
        self.cube = cube
        self.direction = None

    def set_pose(self, sensor_pose, reference):
        # Sensor +Z is the geometric corner. A saved zero replaces that axis.
        x, y, z = (dot(row, reference) for row in zip(*matrix(sensor_pose)))
        distance = hypot(x, y)
        angle = degrees(atan2(distance, z))
        self.direction = (x, y, distance, angle)
        self.update()
        return angle

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.translate(39, 39)
        center = QPointF()
        p.setPen(QPen(QColor("#34495e"), 1))
        p.drawLine(-34, 0, 34, 0)
        p.drawLine(0, -34, 0, 34)
        p.drawEllipse(center, 17, 17)
        p.setPen(QPen(QColor("#698399"), 1.3))
        p.drawEllipse(center, 34, 34)
        if self.direction is not None:
            x, y, distance, angle = self.direction
            az = radians(self.cube.az)
            color = QColor(MINT if angle <= 10 else AMBER)
            if distance < 1e-10 and angle > 90:
                # Exactly inverted has no unique horizontal direction.
                p.setPen(QPen(color, 3))
                p.drawEllipse(center, 34, 34)
            else:
                scale = 3.4 * min(angle, 10) / max(distance, 1e-10)
                point = scale * QPointF(x*cos(az) + y*sin(az), x*sin(az) - y*cos(az))
                p.setPen(QPen(color, 1.5))
                p.drawLine(center, point)
                p.setBrush(color)
                p.drawEllipse(point, 3.6, 3.6)
        p.end()


class RateChart(QWidget):
    def __init__(self):
        super().__init__()
        self.history = deque(maxlen=101)
        self.setMinimumHeight(84)
        self.setMaximumHeight(190)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#0e1823"))
        p.drawRoundedRect(QRectF(0, 0, w, h), 7, 7)
        area = QRectF(39, 12, w-52, h-35)
        peak = max((abs(v) for values in self.history for v in values), default=0)
        limit = next(n for n in (1,2,5,10,20,50,100,150,250,500) if n >= peak)
        p.setFont(QFont("Consolas", 9))
        for i, tag in enumerate((f"+{limit}", "0", f"-{limit}")):
            y = area.top() + i*area.height()/2
            p.setPen(QColor("#91a1b4"))
            p.drawText(QRectF(0,y-9,33,18), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, tag)
            p.setPen(QColor("#374b60" if i==1 else "#233243"))
            p.drawLine(QPointF(area.left(),y),QPointF(area.right(),y))
        for i in range(6):
            x = area.left() + i*area.width()/5
            p.setPen(QColor("#223142"))
            p.drawLine(QPointF(x,area.top()),QPointF(x,area.bottom()))
        p.setPen(QColor("#91a1b4"))
        p.drawText(36,h-6,"−10 s")
        p.drawText(w-35,h-6,"now")
        for j, color in enumerate(AXIS):
            pts = QPolygonF([QPointF(area.right()-i*area.width()/100,
                                     area.center().y()-v[j]*area.height()/(2*limit))
                             for i,v in enumerate(reversed(self.history))])
            if pts.size():
                p.setPen(QPen(QColor(color),1.6))
                p.drawPolyline(pts)
                p.setBrush(QColor(color))
                p.drawEllipse(pts.at(0),2.3,2.3)
        p.end()


class Viewer(QWidget):
    def __init__(self):
        super().__init__()
        self.setStyleSheet(STYLE)
        self.setWindowIcon(QIcon(icon()))
        screen = QApplication.primaryScreen().availableGeometry()
        self.resize(min(1220,screen.width()-48), min(815,screen.height()-60))
        self.stream = Stream()
        self.auto_connect = True
        self.retry_at = self.last_frame = 0.
        self.samples = self.tracker = self.profile = self.last = None
        self.balance_reference = None
        self.live = False
        self.build_ui()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(16)
        self.idle("Looking for the STM32…")

    def build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
        header = QFrame()
        header.setObjectName("header")
        bar = QHBoxLayout(header)
        bar.setContentsMargins(23,14,23,14)
        bar.setSpacing(13)
        logo = QLabel()
        logo.setPixmap(icon().scaledToWidth(33, Qt.TransformationMode.SmoothTransformation))
        bar.addWidget(logo)
        bar.addWidget(label("CubeScope",21,TEXT,700))
        bar.addSpacing(12)
        bar.addWidget(label("STM32F411   /   ICM-20948",14,MUTED,500))
        bar.addStretch()
        self.status = label("Waiting",14,MINT,600)
        bar.addWidget(self.status)
        self.port_button = QPushButton("Disconnect")
        self.port_button.clicked.connect(self.toggle)
        self.port_button.setToolTip("Release the USB port before running pytest")
        bar.addWidget(self.port_button)
        layout.addWidget(header)
        body = QHBoxLayout()
        body.setSpacing(0)
        layout.addLayout(body,1)
        self.cube = CubeView()
        body.addWidget(self.cube,1)
        overlay = QVBoxLayout(self.cube)
        overlay.setContentsMargins(26,22,26,22)
        reset = QPushButton("Reset view")
        reset.setToolTip("Restore the camera without changing the cube angles")
        reset.clicked.connect(self.cube.reset_camera)
        self.mount_button = QPushButton("Mount")
        self.mount_button.setToolTip("Set the rotation around the PCB normal")
        self.mount_button.clicked.connect(self.edit_mount)
        row(overlay,label("3D orientation",19,TEXT,600),None,self.mount_button,reset)
        self.info = label("",14,MUTED)
        self.info.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        overlay.addWidget(self.info)
        overlay.addSpacing(8)
        balance = QFrame()
        balance.setObjectName("balance")
        balance.setToolTip("Tilt from the selected balance point.\n"
                           "Top view. Rings mark 5° and 10°. Beyond 10° the dot stays at the rim.")
        panel = QVBoxLayout(balance)
        panel.setContentsMargins(11, 8, 11, 11)
        panel.setSpacing(8)
        gauge = QHBoxLayout()
        panel.addLayout(gauge)
        gauge.setSpacing(10)
        self.tilt_target = TiltTarget(self.cube)
        gauge.addWidget(self.tilt_target)
        values = QVBoxLayout()
        values.setSpacing(0)
        values.addWidget(label("Balance angle", 14, TEXT, 600))
        self.balance_value = label("—", 29, MINT, 600, True)
        self.balance_value.setMinimumWidth(104)
        values.addWidget(self.balance_value)
        self.balance_note = label("Corner zero", 12, MUTED)
        values.addWidget(self.balance_note)
        gauge.addLayout(values)
        self.zero_balance_button = QPushButton("Zero balance")
        self.zero_balance_button.setObjectName("zeroBalance")
        self.zero_balance_button.setToolTip("Hold the cube still at its balance point and click to save this tilt.")
        self.zero_balance_button.clicked.connect(self.zero_balance)
        self.reset_balance_button = QPushButton("Reset")
        self.reset_balance_button.setToolTip("Clear the saved balance point and restore the geometric corner.")
        self.reset_balance_button.clicked.connect(lambda: self.save_balance(None))
        row(panel, self.zero_balance_button, self.reset_balance_button, gap=7)
        overlay.addWidget(balance, 0, Qt.AlignmentFlag.AlignLeft)
        overlay.addStretch()
        self.notice = label("",15,AMBER,600)
        self.notice.setStyleSheet("background:#182635; border:1px solid #3a4a59; border-radius:9px; padding:12px 16px; color:#ffcb8b; font-size:14px;")
        self.notice.setWordWrap(True)
        self.notice.setMaximumWidth(380)
        overlay.addWidget(self.notice,0,Qt.AlignmentFlag.AlignCenter)
        overlay.addSpacing(22)
        row(overlay,None,label("Drag to orbit    ·    Scroll to zoom",13,MUTED))

        rail = QFrame()
        rail.setObjectName("rail")
        rail.setFixedWidth(365)
        side = QVBoxLayout(rail)
        side.setContentsMargins(24,20,24,22)
        side.setSpacing(10)
        body.addWidget(rail)
        self.zero = QPushButton("Zero yaw")
        self.zero.clicked.connect(self.zero_yaw)
        row(side,label("Cube angles",18,TEXT,600),None,self.zero)
        self.angle_labels = []
        for axis, name, color in zip("XYZ",("Roll","Pitch","Yaw"),AXIS):
            value = label("—",26,TEXT,600,True)
            self.angle_labels.append(value)
            badge = label(axis,14,color,700,True)
            badge.setFixedWidth(17)
            row(side,badge,label(name,16),None,value)
        side.addWidget(label("Yaw is relative and may drift over time.",13,MUTED))
        side.addSpacing(2)
        line(side)
        row(side,label("Angular velocity",17,TEXT,600),None,label("°/s",15,MUTED))
        self.chart = RateChart()
        side.addWidget(self.chart,2)
        self.rates = [label("",15,color,600,True) for color in AXIS]
        row(side,self.rates[0],None,self.rates[1],None,self.rates[2],gap=0)
        self.acceleration = label("—",16,TEXT,600,True)
        row(side,label("Acceleration",14,MUTED),None,self.acceleration)
        line(side)
        self.badge = label("Uncalibrated",13,MINT,600)
        row(side,label("Gyroscope",17,TEXT,600),None,self.badge)
        self.bias_note = label("IMU bias offsets  (°/s)",13,MUTED)
        side.addWidget(self.bias_note)
        self.bias_values = [label("",14,c,600,True) for c in AXIS]
        row(side,self.bias_values[0],None,self.bias_values[1],None,self.bias_values[2],gap=0)
        self.progress = QProgressBar()
        self.progress.setRange(0,CAL_COUNT)
        self.progress.setFixedHeight(6)
        self.progress.setTextVisible(False)
        self.progress.hide()
        side.addWidget(self.progress)
        self.cal_button = QPushButton("Calibrate gyro")
        self.cal_button.setObjectName("primary")
        self.cal_button.clicked.connect(self.calibration)
        self.cal_button.setToolTip("Leave the sensor still for eight seconds to measure a new bias")
        side.addWidget(self.cal_button)
        self.feedback = label("",13,MUTED)
        self.feedback.setWordWrap(True)
        self.feedback.setMinimumHeight(36)
        side.addWidget(self.feedback)
        self.profile_ui()

    def profile_ui(self):
        self.badge.setText("Calibrated" if self.profile else "No profile")
        for i, widget in enumerate(self.bias_values):
            offset = f"{self.profile.bias_dps[i]:+.3f}" if self.profile else "—"
            widget.setText(f"{'XYZ'[i]} {offset}")
        if self.profile:
            stamp = datetime.fromisoformat(self.profile.utc).astimezone()
            self.feedback.setText(f"Saved {stamp:%b %d at %H:%M}  ·  {self.profile.count} samples\nRecalibrate on a stationary surface.")
        else:
            self.feedback.setText("Showing raw rates. Set the sensor down and calibrate before use.")

    def toggle(self):
        self.auto_connect = not self.auto_connect
        self.port_button.setText("Disconnect" if self.auto_connect else "Connect")
        self.stream.close()
        self.retry_at = 0
        self.idle("Looking for the STM32…" if self.auto_connect else "Disconnected. USB is available for pytest.")

    def idle(self, reason):
        if self.samples is not None:
            self.stop_calibration("Interrupted. Previous calibration retained.")
        self.live = False
        self.last = self.tracker = None
        self.balance_controls()
        self.status.setText("●  Waiting" if self.auto_connect else "○  Offline")
        self.setWindowTitle("CubeScope  |  Waiting for IMU" if self.auto_connect else "CubeScope  |  Offline")
        self.status.setStyleSheet("color:#ffbc76; font-weight:600")
        self.info.setText("No live pose")
        self.notice.setText(reason)
        self.notice.show()
        self.zero.setEnabled(False)
        self.mount_button.setEnabled(False)
        self.cal_button.setEnabled(False)
        self.chart.history.clear()
        self.chart.update()
        self.tilt_target.direction = None
        self.tilt_target.update()
        for widget in self.angle_labels + self.rates + [self.acceleration, self.balance_value]:
            widget.setText("—")

    def edit_mount(self):
        settings = self.settings
        twist, ok = QInputDialog.getDouble(
            self, "Corner mount",
            "Rotation about IMU +Z (degrees)\n"
            "Your PCB uses −150° for the +X to +Y edge.\n"
            "At 0°, cube +X projects along the IMU +X arrow.\n"
            "Positive turns go from IMU +X toward +Y.",
            self.twist, -180, 180, 1)
        if ok and self.live and self.settings is settings:
            self.settings.setValue("twist_deg", twist)
            self.settings.sync()
            self.set_mount(twist)
            self.tracker.mount = self.mount
            self.chart.history.clear()
            self.chart.update()
            self.show_pose(self.tracker.pose, self.last)

    def set_mount(self, twist):
        self.twist = twist
        self.mount = corner_mount(twist)
        self.mount_button.setText(f"Mount {twist:g}°")

    def zero_yaw(self):
        if self.tracker and self.live:
            self.cube.target = self.tracker.zero_yaw()
            self.update_balance()
            self.cube.current = self.cube.target
            self.cube.update()
            self.angle_labels[2].setText("0.0°")

    def balance_controls(self):
        ready = self.live and self.samples is None
        self.zero_balance_button.setEnabled(ready)
        self.reset_balance_button.setEnabled(ready and self.balance_reference is not None)
        if not self.live:
            self.balance_note.setText("No live pose")
        elif self.balance_reference is None:
            self.balance_note.setText("Corner zero")
        else:
            x, y, z = self.balance_reference
            offset = degrees(atan2(hypot(x, y), z))
            self.balance_note.setText(f"Saved · {offset:.1f}° offset")

    def load_balance(self):
        try:
            values = self.settings.value(BALANCE_KEY, "")
            ref = tuple(float(s) for s in values.split(","))
            if len(ref) == 3 and abs(hypot(*ref) - 1) < 1e-6:
                return ref
        except (AttributeError, ValueError):
            pass
        return None

    def zero_balance(self):
        if self.live and self.samples is None:
            # World vertical expressed in IMU axes is independent of heading.
            self.save_balance(tuple(axis[2] for axis in matrix(self.tracker.q)))

    def save_balance(self, reference):
        if not self.live or self.samples is not None:
            return
        if reference is None:
            self.settings.remove(BALANCE_KEY)
        else:
            self.settings.setValue(BALANCE_KEY, ",".join(map(str, reference)))
        self.settings.sync()
        if self.settings.status() != QSettings.Status.NoError:
            QMessageBox.warning(self, "Balance point", "Could not save the balance point. Check folder access.")
            return
        self.balance_reference = reference
        self.balance_controls()
        self.update_balance()

    def calibration(self):
        if self.samples is not None:
            self.stop_calibration("Calibration canceled. No changes saved.")
        elif self.live:
            self.samples = []
            self.balance_controls()
            self.progress.setValue(0)
            self.progress.show()
            self.zero.setEnabled(False)
            self.cal_button.setText("Cancel calibration")
            self.feedback.setText("Keep the sensor still for eight seconds.")

    def stop_calibration(self, message):
        self.samples = None
        self.balance_controls()
        self.progress.hide()
        self.cal_button.setText("Calibrate gyro")
        self.zero.setEnabled(self.live)
        self.feedback.setText(message)

    def accept(self, sample):
        if self.last and sample.address != self.last.address:
            self.idle("Sensor address changed")
        if not self.tracker:
            path = profile_path(sample.address).with_suffix(".ini")
            self.settings = QSettings(str(path), QSettings.Format.IniFormat)
            self.balance_reference = self.load_balance()
            try:
                twist = float(self.settings.value("twist_deg", EDGE_TWIST))
            except (TypeError, ValueError):
                twist = EDGE_TWIST
            self.set_mount(twist if -180 <= twist <= 180 else EDGE_TWIST)
            self.profile = load_profile(sample.address)
            self.tracker = Tracker(self.profile.bias_dps if self.profile else (0,0,0), self.mount)
            self.profile_ui()
        pose = self.tracker.update(sample)
        self.last_frame = monotonic()
        if self.samples is not None:
            self.samples.append(sample)
            self.progress.setValue(len(self.samples))
            self.feedback.setText(f"Hold still  ·  {(CAL_COUNT-len(self.samples))/10:.1f} seconds left")
            if len(self.samples) == CAL_COUNT:
                try:
                    updated = Profile.measure(self.samples)
                    updated.save()
                except (ValueError,OSError) as exc:
                    self.stop_calibration(str(exc) if isinstance(exc,ValueError) else "Could not save calibration. Check folder access.")
                else:
                    self.stop_calibration("Saved")
                    self.profile = updated
                    self.profile_ui()
                    self.tracker = Tracker(updated.bias_dps, self.mount)
                    pose = self.tracker.update(sample)
                    self.chart.history.clear()
        if not self.live:
            self.status.setStyleSheet("color:#65e3c1; font-weight:600")
            self.status.setText(f"●  Live   ·   {self.stream.port.port}")
            self.setWindowTitle(f"CubeScope  |  Live on {self.stream.port.port}  |  ICM-20948  0x{sample.address:02X}")
            self.info.setText(f"Corner mount    /    0x{sample.address:02X}")
            self.mount_button.setEnabled(True)
            self.notice.hide()
            self.cal_button.setEnabled(True)
            self.zero.setEnabled(True)
            self.cube.current = pose
            self.cube.update()
            self.live = True
            self.balance_controls()
        if self.last:
            hz = 1000/((sample.ms-self.last.ms) & 0xffffffff)
            self.info.setText(f"Corner mount    /    0x{sample.address:02X}    /    {hz:.1f} Hz")
        self.last = sample
        self.show_pose(pose, sample)

    def update_balance(self):
        angle = self.tilt_target.set_pose(self.tracker.q, self.balance_reference or (0, 0, 1))
        self.balance_value.setText(f"{angle:.1f}°")

    def show_pose(self, pose, sample):
        self.cube.target = pose
        self.update_balance()
        sensor_rates = tuple(v-b for v,b in zip(sample.gyro_dps,self.tracker.bias_dps))
        rates = tuple(dot(axis, sensor_rates) for axis in matrix(self.mount))
        self.chart.history.append(rates)
        self.chart.update()
        for i, value in enumerate(angles(pose)):
            self.angle_labels[i].setText(f"{value if abs(value)>=.05 else 0:.1f}°")
            self.rates[i].setText(f"{'XYZ'[i]} {rates[i]:+.2f}")
        self.acceleration.setText(f"{hypot(*sample.accel_g):.3f} g")

    def tick(self):
        self.cube.animate()
        now = monotonic()
        if not self.auto_connect or now < self.retry_at:
            return
        try:
            if not self.stream.port:
                self.stream.open()
                self.last_frame = now
                self.idle("Reading CubeIMU data…")
            for sample in self.stream.read():
                self.accept(sample)
            if now - self.last_frame > 1.5:
                raise OSError("No sensor data. Retrying USB…")
        except ValueError as exc:
            self.last_frame = now
            self.idle(str(exc))
        except OSError as exc:
            self.stream.close()
            self.retry_at = monotonic()+1.5
            self.idle(str(exc)[:120])

    def closeEvent(self,event):
        self.timer.stop()
        self.stream.close()
        super().closeEvent(event)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    view = Viewer()
    view.show()
    sys.exit(app.exec())
