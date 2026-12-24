"""CubeScope USB pulse dashboard for a disconnected motor harness."""
import sys

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QPen, QPolygonF, QShortcut
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFrame, QHBoxLayout,
                               QLabel, QPushButton, QSlider, QSpinBox, QVBoxLayout, QWidget)

from pulse_session import Burst, PulseSession, State

STYLE = """
QWidget {color:#e7edf4; background:#101722; font:14px 'Segoe UI';}
QFrame#panel {background:#182434; border:1px solid #2b3a4e; border-radius:14px;}
QLabel,QCheckBox,QSlider {background:transparent;}
QLabel#title {font: bold 25px 'Segoe UI';}
QLabel#small {color:#9eb1c8; font:bold 12px 'Segoe UI';}
QLabel#mint {color:#64e3c4; font:bold 14px 'Segoe UI';}
QLabel#number {font:bold 34px 'Consolas'; color:#64e3c4;}
QLabel#note {color:#f6ce81;}
QComboBox,QSpinBox,QPushButton {background:#26374c; border:1px solid #405672;
    border-radius:7px; padding:7px; min-height:21px;}
QPushButton {font-weight:bold; padding:8px 16px;}
QPushButton:hover {border-color:#64e3c4;}
QPushButton#go {background:#64e3c4; color:#102f2a;}
QPushButton#stop {background:#ff847f; color:#331519;}
QPushButton:disabled,QPushButton#go:disabled,QPushButton#stop:disabled {background:#202d3e; color:#8294a9; border-color:#334357;}
QComboBox:disabled,QSpinBox:disabled {color:#abbdd1;}
QSlider::groove:horizontal {height:5px; background:#36485e; border-radius:2px;}
QSlider::sub-page:horizontal {background:#64e3c4;}
QSlider::handle:horizontal {width:16px; background:#64e3c4; margin:-6px 0; border-radius:8px;}
"""


def label(text, style=""):
    item = QLabel(text)
    item.setObjectName(style)
    item.setTextFormat(Qt.PlainText)
    return item


def panel(row, weight):
    frame = QFrame()
    frame.setObjectName("panel")
    row.addWidget(frame, weight)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(20, 18, 20, 18)
    layout.setSpacing(10)
    return layout


class Profile(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(395, 176)
        self.burst = Burst(100, 0, 6)
        self.trace = []

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(QFont("Consolas", 9))
        area = QRectF(40, 13, self.width() - 58, self.height() - 40)
        b = self.burst
        ceiling = max(40, b.hz)

        def point(ms, hz):
            return QPointF(area.left() + area.width() * ms / (1000 * b.seconds),
                           area.bottom() - area.height() * hz / ceiling)

        for i in range(5):
            hz = ceiling * i / 4
            y = point(0, hz).y()
            p.setPen(QColor("#314158"))
            p.drawLine(QPointF(area.left(), y), QPointF(area.right(), y))
            p.setPen(QColor("#aac0d5"))
            p.drawText(QRectF(0, y - 10, 33, 20), Qt.AlignRight | Qt.AlignVCenter, f"{hz:g}")
        for i in range(b.seconds + 1):
            x = point(i * 1000, 0).x()
            p.setPen(QColor("#314158"))
            p.drawLine(QPointF(x, area.top()), QPointF(x, area.bottom()))
            p.setPen(QColor("#aac0d5"))
            p.drawText(QRectF(x - 16, area.bottom() + 4, 32, 20), Qt.AlignCenter, f"{i}s")
        p.setPen(QPen(QColor("#9eb1dc"), 2, Qt.DashLine))
        end = b.seconds * 1000
        p.drawPolyline(QPolygonF([point(t, b.profile(t)) for t in (0, 1000, end - 1000, end)]))
        if self.trace:
            curve = [point(t, hz) for t, hz in self.trace]
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(100, 227, 196, 30))
            p.drawPolygon(QPolygonF([point(0, 0), *curve, point(self.trace[-1][0], 0)]))
            p.setPen(QPen(QColor("#64e3c4"), 3))
            p.drawPolyline(QPolygonF(curve))
            p.setBrush(QColor("#64e3c4"))
            p.drawEllipse(curve[-1], 4, 4)
        p.end()


class Dashboard(QWidget):
    def __init__(self):
        super().__init__()
        self.session = PulseSession()
        self.setWindowTitle("CubeScope  |  Motor 2 pulse bench")
        self.setStyleSheet(STYLE)
        self.resize(920, 580)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 18)
        outer.setSpacing(14)
        heading = QHBoxLayout()
        heading.addWidget(label("Motor 2   /   Pulse bench", "title"))
        heading.addStretch()
        heading.addWidget(label("CUBESCOPE     •     STM32F411     /     USB ONLY", "mint"))
        outer.addLayout(heading)

        link = QHBoxLayout()
        self.confirm = QCheckBox("LiPo and all motors unplugged, PA8 free")
        self.setup = QComboBox()
        self.setup.addItems(["Bare STM32 pins", "J2 jumpers fitted"])
        self.connect_button = QPushButton("Connect + check")
        self.connect_button.clicked.connect(self.toggle)
        self.confirm.toggled.connect(self.sync)
        link.addWidget(self.confirm)
        link.addStretch()
        link.addWidget(self.setup)
        link.addWidget(self.connect_button)
        outer.addLayout(link)

        body = QHBoxLayout()
        body.setSpacing(14)
        outer.addLayout(body, 1)
        settings = panel(body, 4)
        settings.addWidget(label("BURST SETTINGS", "small"))
        row = QHBoxLayout()
        row.addWidget(label("Peak frequency"))
        self.hz = QSpinBox()
        self.hz.setRange(20, 500)
        self.hz.setValue(100)
        self.hz.setSuffix(" Hz")
        row.addWidget(self.hz)
        settings.addLayout(row)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(20, 500)
        self.slider.setValue(self.hz.value())
        self.hz.valueChanged.connect(self.slider.setValue)
        self.slider.valueChanged.connect(self.hz.setValue)
        settings.addWidget(self.slider)
        row = QHBoxLayout()
        row.addWidget(label("Duration"))
        self.seconds = QSpinBox()
        self.seconds.setRange(3, 10)
        self.seconds.setValue(6)
        self.seconds.setSuffix(" s")
        row.addWidget(self.seconds)
        settings.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(label("Direction • PB13"))
        self.direction = QComboBox()
        self.direction.addItems(["LOW", "HIGH"])
        row.addWidget(self.direction)
        settings.addLayout(row)
        settings.addWidget(label("PA9   50% duty     /     PB15   input", "small"))
        settings.addStretch()
        self.go = QPushButton("Run pulse test")
        self.go.setObjectName("go")
        self.go.clicked.connect(self.start)
        self.stop_button = QPushButton("STOP    /    Esc")
        self.stop_button.setObjectName("stop")
        self.stop_button.clicked.connect(self.stop)
        QShortcut(QKeySequence("Escape"), self, activated=self.stop)
        settings.addWidget(self.go)
        settings.addWidget(self.stop_button)

        live = panel(body, 7)
        live.addWidget(label("PA9    /    TIMER SETPOINT", "small"))
        row = QHBoxLayout()
        self.number = label("0 Hz", "number")
        row.addWidget(self.number)
        row.addStretch()
        self.elapsed = label("", "small")
        row.addWidget(self.elapsed)
        live.addLayout(row)
        self.plot = Profile()
        live.addWidget(self.plot, 1)
        live.addWidget(label("Dashed   planned ramp      •      Solid   firmware reports", "small"))
        self.readback = label("Pin readback pending", "mint")
        live.addWidget(self.readback)
        self.status = label("", "note")
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(34)
        outer.addWidget(self.status)
        self.hz.valueChanged.connect(self.preview)
        self.seconds.valueChanged.connect(self.preview)
        self.direction.currentIndexChanged.connect(self.preview)
        self.error = ""
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(25)
        self.sync()

    def preview(self):
        self.plot.burst = Burst(self.hz.value(), self.direction.currentIndex(), self.seconds.value())
        self.session.trace.clear()
        self.session.levels = 0
        self.plot.trace = self.session.trace
        self.plot.update()
        self.elapsed.setText(f"0.0 / {self.seconds.value()} s")
        self.readback.setText("PA9   •   Waiting for a pulse test")

    def sync(self):
        s = self.session
        closed, ready = s.state == State.CLOSED, s.state == State.READY
        self.confirm.setEnabled(closed)
        self.setup.setEnabled(closed)
        self.connect_button.setEnabled((closed and self.confirm.isChecked()) or ready)
        self.connect_button.setText("Connect + check" if closed else "Disconnect")
        for control in (self.hz, self.slider, self.seconds, self.direction):
            control.setEnabled(closed or ready)
        self.go.setEnabled(ready)
        self.stop_button.setEnabled(s.state in (State.STARTING, State.RUNNING))
        if closed:
            self.status.setText(self.error or "Disconnected. Confirm USB-only wiring to check the pins.")
        else:
            detail = {State.READY: f"{s.result}   •   Pins released", State.STARTING: "Waiting for STM32",
                      State.RUNNING: "Burst active   •   USB watchdog 500 ms", State.STOPPING: "Waiting for stop confirmation"}
            self.status.setText(f"{s.stream.port.port}    /    {detail[s.state]}")
        self.update_plot()

    def update_plot(self):
        s = self.session
        ms, hz = s.trace[-1] if s.trace else (0, 0)
        if s.trace and s.state == State.READY and s.result == "Completed":
            ms = self.seconds.value() * 1000
        self.number.setText({State.RUNNING: f"{hz} Hz", State.READY: "0 Hz"}.get(s.state, "— Hz"))
        self.elapsed.setText(f"{ms / 1000:.1f} / {self.seconds.value()} s")
        observed = ["Waiting for a pulse test", "LOW seen", "HIGH seen", "LOW and HIGH observed"][s.levels]
        if s.trace and s.state == State.READY and s.levels != 3:
            observed = "Incomplete readback. Check PA9."
        self.readback.setText(f"PA9   •   {observed}")
        self.plot.trace = s.trace
        self.plot.update()

    def disconnect(self, message=""):
        try:
            self.session.close()
        except OSError:
            message = "Stop unconfirmed. Unplug USB."
        self.error = message
        self.confirm.setChecked(False)
        self.sync()

    def toggle(self):
        if self.session.state != State.CLOSED:
            self.disconnect()
        elif self.confirm.isChecked():
            try:
                self.session.connect(self.setup.currentIndex() == 1)
                self.error = ""
                self.sync()
            except OSError as exc:
                self.disconnect(str(exc))

    def start(self):
        try:
            self.session.start(self.plot.burst)
            self.sync()
        except (OSError, ValueError) as exc:
            self.disconnect(str(exc))

    def stop(self):
        try:
            self.session.stop()
            self.sync()
        except OSError as exc:
            self.disconnect(str(exc))

    def poll(self):
        before = self.session.state
        count = len(self.session.trace)
        try:
            self.session.poll()
        except (OSError, ValueError) as exc:
            self.disconnect(f"USB test interrupted. Unplug USB.   {exc}")
            return
        if before != self.session.state:
            self.sync()
        elif count != len(self.session.trace):
            self.update_plot()

    def closeEvent(self, event):
        self.timer.stop()
        self.disconnect()
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = Dashboard()
    window.show()
    sys.exit(app.exec())
