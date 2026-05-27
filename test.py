import sys
import winsound
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QProgressBar, QDialog,
    QSpinBox, QFormLayout, QDialogButtonBox, QSystemTrayIcon
)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QFont, QIcon, QAction
from enum import Enum


class Phase(Enum):
    WORK = "工作中"
    SHORT_BREAK = "短休息"
    LONG_BREAK = "长休息"


class PomodoroTimer(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("番茄钟")
        self.setFixedSize(380, 420)

        # 默认设置 (秒)
        self.work_sec = 40 * 60
        self.short_break_sec = 8 * 60
        self.long_break_sec = 15 * 60
        self.cycles_before_long = 4

        # 运行时状态
        self.phase = Phase.WORK
        self.remaining = self.work_sec
        self.total = self.work_sec
        self.completed_work = 0
        self.running = False

        self._init_ui()
        self._init_tray()
        self._update_display()

    # ---------- UI ----------
    def _init_ui(self):
        layout = QVBoxLayout()
        layout.setSpacing(14)
        layout.setContentsMargins(30, 24, 30, 24)

        # 标题
        title = QLabel("番茄钟")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 22px; font-weight: bold;")
        layout.addWidget(title)

        # 当前模式
        self.mode_label = QLabel()
        self.mode_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.mode_label.setStyleSheet("font-size: 14px; color: #666;")
        layout.addWidget(self.mode_label)

        # 倒计时
        self.timer_label = QLabel()
        self.timer_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.timer_label.setFont(QFont("Consolas", 52, QFont.Weight.Bold))
        layout.addWidget(self.timer_label)

        # 进度条
        self.progress = QProgressBar()
        self.progress.setTextVisible(True)
        self.progress.setFixedHeight(22)
        self.progress.setStyleSheet("""
            QProgressBar {
                border: 1px solid #ccc; border-radius: 8px;
                text-align: center; font-size: 11px;
            }
            QProgressBar::chunk { border-radius: 7px; }
        """)
        layout.addWidget(self.progress)

        # 番茄计数
        self.count_label = QLabel()
        self.count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.count_label.setStyleSheet("font-size: 13px; color: #888;")
        layout.addWidget(self.count_label)

        layout.addStretch()

        # 控制按钮行
        btn_layout = QHBoxLayout()
        self.start_btn = QPushButton("▶ 开始")
        self.pause_btn = QPushButton("⏸ 暂停")
        self.pause_btn.setEnabled(False)
        self.reset_btn = QPushButton("↺ 重置")

        for b in (self.start_btn, self.pause_btn, self.reset_btn):
            b.setFixedHeight(36)
            b.setStyleSheet("font-size: 13px;")
            btn_layout.addWidget(b)

        layout.addLayout(btn_layout)

        # 设置按钮
        self.settings_btn = QPushButton("⚙ 设置")
        self.settings_btn.setFixedHeight(34)
        self.settings_btn.setStyleSheet("font-size: 13px;")
        layout.addWidget(self.settings_btn)

        self.setLayout(layout)

        # 信号连接
        self.start_btn.clicked.connect(self._start)
        self.pause_btn.clicked.connect(self._pause)
        self.reset_btn.clicked.connect(self._reset)
        self.settings_btn.clicked.connect(self._open_settings)

        # 定时器
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)

        self._set_mode_style()

    # ---------- 系统托盘 ----------
    def _init_tray(self):
        self.tray = QSystemTrayIcon(self)
        self.tray.setToolTip("番茄钟")
        # 用纯色圆形做托盘图标
        from PyQt6.QtGui import QPixmap, QPainter, QColor
        icon = QPixmap(32, 32)
        icon.fill(Qt.GlobalColor.transparent)
        p = QPainter(icon)
        p.setBrush(QColor("#e74c3c"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(2, 2, 28, 28)
        p.end()
        self.tray.setIcon(QIcon(icon))

        show_action = QAction("显示窗口", self)
        show_action.triggered.connect(self.show)
        quit_action = QAction("退出", self)
        quit_action.triggered.connect(QApplication.quit)

        from PyQt6.QtWidgets import QMenu
        menu = QMenu()
        menu.addAction(show_action)
        menu.addAction(quit_action)
        self.tray.setContextMenu(menu)
        self.tray.show()

    def closeEvent(self, event):
        event.ignore()
        self.hide()
        self.tray.showMessage("番茄钟", "已最小化到系统托盘", QSystemTrayIcon.MessageIcon.Information, 2000)

    # ---------- 核心逻辑 ----------
    def _start(self):
        self.running = True
        self.timer.start(1000)
        self.start_btn.setEnabled(False)
        self.pause_btn.setEnabled(True)

    def _pause(self):
        self.running = False
        self.timer.stop()
        self.start_btn.setEnabled(True)
        self.pause_btn.setEnabled(False)

    def _reset(self):
        self.running = False
        self.timer.stop()
        self.phase = Phase.WORK
        self.remaining = self.work_sec
        self.total = self.work_sec
        self.completed_work = 0
        self.start_btn.setEnabled(True)
        self.pause_btn.setEnabled(False)
        self._update_display()

    def _tick(self):
        self.remaining -= 1
        if self.remaining <= 0:
            self._switch_phase()
        self._update_display()

    def _switch_phase(self):
        if self.phase == Phase.WORK:
            self.completed_work += 1
            if self.completed_work % self.cycles_before_long == 0:
                self.phase = Phase.LONG_BREAK
                self.remaining = self.long_break_sec
                self.total = self.long_break_sec
            else:
                self.phase = Phase.SHORT_BREAK
                self.remaining = self.short_break_sec
                self.total = self.short_break_sec
            msg = "休息一下吧！"
        elif self.phase in (Phase.SHORT_BREAK, Phase.LONG_BREAK):
            self.phase = Phase.WORK
            self.remaining = self.work_sec
            self.total = self.work_sec
            msg = "开始工作！"

        self._notify(msg)
        self._update_display()

    def _notify(self, msg):
        self.tray.showMessage("番茄钟", msg, QSystemTrayIcon.MessageIcon.Information, 4000)
        # 播放提示音
        winsound.MessageBeep(winsound.MB_ICONINFORMATION)

    def _update_display(self):
        mins, secs = divmod(self.remaining, 60)
        self.timer_label.setText(f"{mins:02d}:{secs:02d}")

        self.mode_label.setText(f"当前模式: {self.phase.value}")
        self._set_mode_style()

        self.progress.setMaximum(self.total)
        self.progress.setValue(self.total - self.remaining)
        pct = int((self.total - self.remaining) / self.total * 100) if self.total > 0 else 0
        self.progress.setFormat(f"{pct}%")

        self.count_label.setText(f"已完成: {self.completed_work} 个番茄")

    def _set_mode_style(self):
        colors = {
            Phase.WORK: "#e74c3c",
            Phase.SHORT_BREAK: "#2ecc71",
            Phase.LONG_BREAK: "#3498db",
        }
        c = colors.get(self.phase, "#e74c3c")
        self.setStyleSheet(f"background-color: {c}; border-radius: 12px;")

        self.progress.setStyleSheet(f"""
            QProgressBar {{
                border: 1px solid #ccc; border-radius: 8px;
                text-align: center; font-size: 11px;
                background-color: rgba(255,255,255,180);
            }}
            QProgressBar::chunk {{
                background-color: {c};
                border-radius: 7px;
            }}
        """)

    # ---------- 设置对话框 ----------
    def _open_settings(self):
        dlg = SettingsDialog(
            work_min=self.work_sec // 60,
            short_min=self.short_break_sec // 60,
            long_min=self.long_break_sec // 60,
            cycles=self.cycles_before_long,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.work_sec = dlg.work_spin.value() * 60
            self.short_break_sec = dlg.short_spin.value() * 60
            self.long_break_sec = dlg.long_spin.value() * 60
            self.cycles_before_long = dlg.cycle_spin.value()
            self._reset()


class SettingsDialog(QDialog):
    def __init__(self, work_min, short_min, long_min, cycles, parent=None):
        super().__init__(parent)
        self.setWindowTitle("设置")
        self.setFixedSize(280, 240)

        form = QFormLayout(self)
        form.setSpacing(12)
        form.setContentsMargins(20, 16, 20, 16)

        self.work_spin = QSpinBox()
        self.work_spin.setRange(1, 120)
        self.work_spin.setValue(work_min)
        self.work_spin.setSuffix(" 分钟")
        form.addRow("工作时长:", self.work_spin)

        self.short_spin = QSpinBox()
        self.short_spin.setRange(1, 30)
        self.short_spin.setValue(short_min)
        self.short_spin.setSuffix(" 分钟")
        form.addRow("短休息时长:", self.short_spin)

        self.long_spin = QSpinBox()
        self.long_spin.setRange(1, 60)
        self.long_spin.setValue(long_min)
        self.long_spin.setSuffix(" 分钟")
        form.addRow("长休息时长:", self.long_spin)

        self.cycle_spin = QSpinBox()
        self.cycle_spin.setRange(1, 10)
        self.cycle_spin.setValue(cycles)
        self.cycle_spin.setSuffix(" 个番茄")
        form.addRow("长休息前周期数:", self.cycle_spin)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok |
            QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    w = PomodoroTimer()
    w.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
