import sqlite3
import sys
from datetime import datetime, date, timedelta
from enum import Enum
from pathlib import Path

from PyQt6.QtCore import (
    Qt, QTimer, QObject, pyqtSignal, QPropertyAnimation,
    QEasingCurve, QPoint,
)
from PyQt6.QtGui import QFont, QIcon, QPixmap, QPainter, QColor
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QProgressBar, QDialog, QSpinBox, QFormLayout,
    QDialogButtonBox, QSystemTrayIcon, QMenu, QComboBox, QLineEdit,
    QFrame, QGraphicsOpacityEffect, QGridLayout,
)


# ═══════════════════ 常量 ═══════════════════
DB_PATH = Path(__file__).parent / "pomodoro.db"

QSS = """
/* === 全局 === */
QMainWindow {
    background-color: #1e1e2e;
}

/* === 标题 === */
#title_label {
    color: #cdd6f4;
    font-size: 22px;
    font-weight: bold;
}

/* === 模式标签 === */
#mode_label {
    color: #a6adc8;
    font-size: 14px;
}

/* === 倒计时 === */
#timer_label {
    color: #cdd6f4;
}

/* === 进度条 === */
QProgressBar {
    border: 1px solid #45475a;
    border-radius: 8px;
    background-color: #313244;
    text-align: center;
    font-size: 11px;
    color: #cdd6f4;
    height: 22px;
}
QProgressBar::chunk {
    border-radius: 7px;
}
QProgressBar[phase="work"]::chunk       { background-color: #f38ba8; }
QProgressBar[phase="short_break"]::chunk { background-color: #a6e3a1; }
QProgressBar[phase="long_break"]::chunk  { background-color: #89b4fa; }

/* === 计数标签 === */
#count_label {
    color: #6c7086;
    font-size: 13px;
}

/* === 按钮 === */
QPushButton {
    color: #cdd6f4;
    background-color: #45475a;
    border: none;
    border-radius: 8px;
}
QPushButton:hover    { background-color: #585b70; }
QPushButton:pressed  { background-color: #313244; }
QPushButton:disabled { color: #6c7086; background-color: #313244; }

#start_btn {
    background-color: #a6e3a1;
    color: #1e1e2e;
}
#start_btn:hover   { background-color: #94e2d5; }
#start_btn:pressed { background-color: #a6e3a1; }

#reset_btn {
    background-color: #f38ba8;
    color: #1e1e2e;
}
#reset_btn:hover   { background-color: #fab387; }
#reset_btn:pressed { background-color: #f38ba8; }

/* === 任务下拉框 === */
#task_combo {
    color: #cdd6f4;
    background-color: #313244;
    border: 1px solid #45475a;
    border-radius: 6px;
    padding: 2px 8px;
    font-size: 13px;
}
#task_combo:disabled { color: #6c7086; background-color: #252536; }
#task_combo::drop-down {
    border: none;
    width: 20px;
}
#task_combo QAbstractItemView {
    background-color: #313244;
    color: #cdd6f4;
    selection-background-color: #45475a;
    border: 1px solid #45475a;
    border-radius: 4px;
}

/* === 新建任务按钮 === */
#new_task_btn {
    background-color: #45475a;
    color: #cdd6f4;
    font-size: 16px;
    font-weight: bold;
    border-radius: 6px;
}
#new_task_btn:hover { background-color: #585b70; }

/* === 统计 / 设置 按钮 === */
#stats_btn {
    background-color: #89b4fa;
    color: #1e1e2e;
}

/* === 统计对话框 === */
#stats_today_label {
    color: #cdd6f4;
    font-size: 14px;
}
#stats_weekly_label {
    color: #a6adc8;
    font-size: 12px;
}

/* === Toast 弹窗 === */
#toast {
    background-color: #313244;
    border: 1px solid #45475a;
    border-radius: 10px;
}
#toast_phase {
    font-size: 14px;
    font-weight: bold;
}
#toast_task {
    font-size: 12px;
    color: #a6adc8;
}
"""

PHASE_COLORS = {
    "work":        "#f38ba8",
    "short_break": "#a6e3a1",
    "long_break":  "#89b4fa",
}

PHASE_ICONS = {
    "work":        "\U0001F345",
    "short_break": "☕",
    "long_break":  "\U0001F331",
}


class Phase(Enum):
    WORK = "工作中"
    SHORT_BREAK = "短休息"
    LONG_BREAK = "长休息"

    @property
    def css_key(self) -> str:
        return {
            Phase.WORK: "work",
            Phase.SHORT_BREAK: "short_break",
            Phase.LONG_BREAK: "long_break",
        }[self]


# ═══════════════════ 数据库 ═══════════════════
class Database:
    def __init__(self):
        self._conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                task_name TEXT NOT NULL DEFAULT '',
                started_at TEXT NOT NULL,
                duration_sec INTEGER NOT NULL,
                completed INTEGER NOT NULL DEFAULT 1
            )
        """)
        self._conn.commit()

    def add_session(self, task_name: str, started_at: str, duration_sec: int):
        self._conn.execute(
            "INSERT INTO sessions (task_name, started_at, duration_sec) VALUES (?, ?, ?)",
            (task_name, started_at, duration_sec),
        )
        self._conn.commit()

    def get_task_names(self) -> list[str]:
        rows = self._conn.execute(
            "SELECT task_name FROM sessions WHERE task_name != '' GROUP BY task_name ORDER BY MAX(id) DESC LIMIT 30"
        ).fetchall()
        return [r[0] for r in rows]

    def get_today_stats(self):
        today_str = date.today().isoformat()
        row = self._conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(duration_sec), 0) FROM sessions WHERE date(started_at) = ?",
            (today_str,),
        ).fetchone()
        return row[0], row[1]

    def get_weekly_stats(self):
        today = date.today()
        result = []
        for i in range(6, -1, -1):
            d = today - timedelta(days=i)
            ds = d.isoformat()
            row = self._conn.execute(
                "SELECT COUNT(*), COALESCE(SUM(duration_sec), 0) FROM sessions WHERE date(started_at) = ?",
                (ds,),
            ).fetchone()
            result.append((d.strftime("%m/%d"), row[0], row[1]))
        return result

    def get_task_stats(self):
        rows = self._conn.execute(
            "SELECT task_name, COUNT(*), SUM(duration_sec) FROM sessions WHERE task_name != '' GROUP BY task_name ORDER BY COUNT(*) DESC LIMIT 20"
        ).fetchall()
        return [(r[0], r[1], r[2]) for r in rows]


# ═══════════════════ Model ═══════════════════
class TimerModel(QObject):
    ticked = pyqtSignal(int, int, Phase)          # remaining_sec, total_sec, phase
    phase_switched = pyqtSignal(Phase, str)        # new_phase, notification_msg
    cycle_changed = pyqtSignal(int)                # completed_work_count
    work_completed = pyqtSignal(str, str, int)     # task_name, started_at, duration_sec

    def __init__(self, parent=None):
        super().__init__(parent)
        self.work_sec = 40 * 60
        self.short_break_sec = 8 * 60
        self.long_break_sec = 15 * 60
        self.cycles_before_long = 4

        self.phase = Phase.WORK
        self.remaining = self.work_sec
        self.total = self.work_sec
        self.completed_work = 0
        self._running = False
        self.current_task = ""
        self._work_started_at = ""

    @property
    def running(self) -> bool:
        return self._running

    def progress_pct(self) -> int:
        if self.total <= 0:
            return 0
        return int((self.total - self.remaining) / self.total * 100)

    def start(self):
        self._running = True
        if self.phase == Phase.WORK and not self._work_started_at:
            self._work_started_at = datetime.now().isoformat(timespec="seconds")

    def pause(self):
        self._running = False

    def reset(self):
        self._running = False
        self.phase = Phase.WORK
        self.remaining = self.work_sec
        self.total = self.work_sec
        self.completed_work = 0
        self._work_started_at = ""

    def tick(self):
        if not self._running:
            return False
        self.remaining -= 1
        if self.remaining <= 0:
            self._advance_phase()
            return True
        self.ticked.emit(self.remaining, self.total, self.phase)
        return False

    def _advance_phase(self):
        if self.phase == Phase.WORK:
            self.completed_work += 1
            self.cycle_changed.emit(self.completed_work)
            # 记录完成的工作会话
            if self._work_started_at:
                self.work_completed.emit(
                    self.current_task, self._work_started_at, self.work_sec
                )
            self._work_started_at = ""
            if self.completed_work % self.cycles_before_long == 0:
                self.phase = Phase.LONG_BREAK
                self.remaining = self.long_break_sec
                self.total = self.long_break_sec
            else:
                self.phase = Phase.SHORT_BREAK
                self.remaining = self.short_break_sec
                self.total = self.short_break_sec
            msg = "休息一下吧！"
        else:
            self.phase = Phase.WORK
            self.remaining = self.work_sec
            self.total = self.work_sec
            msg = "开始工作！"

        self.phase_switched.emit(self.phase, msg)

    def apply_settings(self, work_min: int, short_min: int, long_min: int, cycles: int):
        self.work_sec = work_min * 60
        self.short_break_sec = short_min * 60
        self.long_break_sec = long_min * 60
        self.cycles_before_long = cycles
        self.reset()


# ═══════════════════ Task 对话框 ═══════════════════
class TaskDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("新建任务")
        self.setMinimumWidth(260)

        layout = QFormLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(20, 16, 20, 16)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("输入任务名称…")
        layout.addRow("任务名称:", self.name_edit)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

    def task_name(self) -> str:
        return self.name_edit.text().strip()


# ═══════════════════ Toast 弹窗 ═══════════════════
class Toast(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setWindowFlags(
            Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.setFixedSize(260, 70)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.setSpacing(2)

        self.phase_label = QLabel()
        self.phase_label.setObjectName("toast_phase")
        layout.addWidget(self.phase_label)

        self.task_label = QLabel()
        self.task_label.setObjectName("toast_task")
        layout.addWidget(self.task_label)

        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._fade_out)

        self._opacity_effect = QGraphicsOpacityEffect(self)
        self._opacity_effect.setOpacity(0.0)
        self.setGraphicsEffect(self._opacity_effect)

        self._fade_anim = QPropertyAnimation(self._opacity_effect, b"opacity", self)
        self._fade_anim.setDuration(300)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def show_message(self, phase: Phase, task_name: str):
        icon = PHASE_ICONS.get(phase.css_key, "")
        self.phase_label.setText(f"{icon}  切换到: {phase.value}")
        if task_name:
            self.task_label.setText(f"任务: {task_name}")
            self.task_label.setVisible(True)
        else:
            self.task_label.setVisible(False)

        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            x = geo.right() - self.width() - 20
            y = geo.bottom() - self.height() - 20
            self.move(QPoint(x, y))

        self.show()
        self._fade_anim.stop()
        self._fade_anim.setStartValue(0.0)
        self._fade_anim.setEndValue(1.0)
        self._fade_anim.start()
        self._hide_timer.start(2500)

    def _fade_out(self):
        self._fade_anim.stop()
        self._fade_anim.setStartValue(1.0)
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.finished.connect(self.hide)
        self._fade_anim.start()


# ═══════════════════ 统计对话框 ═══════════════════
class StatsDialog(QDialog):
    def __init__(self, db: Database, parent=None):
        super().__init__(parent)
        self._db = db
        self.setWindowTitle("统计")
        self.setMinimumSize(420, 380)

        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        layout.setContentsMargins(24, 20, 24, 20)

        # 今日概览
        today_title = QLabel("今日概览")
        today_title.setObjectName("title_label")
        today_title.setAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(today_title)

        self.today_label = QLabel()
        self.today_label.setObjectName("stats_today_label")
        self.today_label.setWordWrap(True)
        layout.addWidget(self.today_label)

        # 近 7 天
        weekly_title = QLabel("近 7 天")
        weekly_title.setObjectName("title_label")
        weekly_title.setAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(weekly_title)

        self.weekly_frame = QFrame()
        self.weekly_frame.setObjectName("stats_weekly_label")
        weekly_layout = QGridLayout(self.weekly_frame)
        weekly_layout.setSpacing(6)
        self.weekly_frame.setLayout(weekly_layout)
        layout.addWidget(self.weekly_frame)

        # 按任务统计
        task_title = QLabel("按任务统计")
        task_title.setObjectName("title_label")
        task_title.setAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(task_title)

        self.task_label = QLabel()
        self.task_label.setObjectName("stats_today_label")
        self.task_label.setWordWrap(True)
        layout.addWidget(self.task_label)

        layout.addStretch()

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.setCenterButtons(True)
        layout.addWidget(buttons)

        self._refresh()

    def _refresh(self):
        # 今日
        count, total_sec = self._db.get_today_stats()
        h, m = divmod(total_sec // 60, 60) if total_sec else (0, 0)
        self.today_label.setText(
            f"完成 {count} 个番茄  |  总专注 {h} 小时 {m} 分钟"
        )

        # 近 7 天柱状（纯文本显示）
        weekly = self._db.get_weekly_stats()
        # 清除旧的
        while self.weekly_frame.layout().count():
            child = self.weekly_frame.layout().takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        for i, (day_label, cnt, sec) in enumerate(weekly):
            date_lbl = QLabel(day_label)
            date_lbl.setStyleSheet("color: #a6adc8; font-size: 11px;")
            self.weekly_frame.layout().addWidget(date_lbl, 0, i, alignment=Qt.AlignmentFlag.AlignCenter)

            bar_text = "█" * cnt if cnt > 0 else "·"
            bar_lbl = QLabel(bar_text)
            bar_lbl.setStyleSheet("color: #89b4fa; font-size: 12px;")
            self.weekly_frame.layout().addWidget(bar_lbl, 1, i, alignment=Qt.AlignmentFlag.AlignCenter)

            cnt_lbl = QLabel(str(cnt))
            cnt_lbl.setStyleSheet("color: #cdd6f4; font-size: 11px;")
            self.weekly_frame.layout().addWidget(cnt_lbl, 2, i, alignment=Qt.AlignmentFlag.AlignCenter)

        # 按任务
        tasks = self._db.get_task_stats()
        if tasks:
            lines = []
            for name, cnt, sec in tasks:
                h, m = divmod(sec // 60, 60) if sec else (0, 0)
                lines.append(f"  {name}:  {cnt} 个番茄,  {h}h{m}m")
            self.task_label.setText("\n".join(lines))
        else:
            self.task_label.setText("  暂无数据")

    def showEvent(self, event):
        super().showEvent(event)
        self._refresh()


# ═══════════════════ View (主窗口) ═══════════════════
class PomodoroTimer(QMainWindow):
    def __init__(self, model: TimerModel, db: Database):
        super().__init__()
        self._model = model
        self._db = db
        self.setWindowTitle("番茄钟")
        self.setMinimumSize(380, 440)

        self._init_ui()
        self._init_tray()
        self._init_toast()
        self._connect_signals()
        self._full_update()

    # ---------- UI 构建 ----------
    def _init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        layout = QVBoxLayout(central)
        layout.setSpacing(12)
        layout.setContentsMargins(30, 24, 30, 24)

        # 标题
        title = QLabel("\U0001F345 番茄钟")
        title.setObjectName("title_label")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        # 任务行
        task_layout = QHBoxLayout()
        task_layout.setSpacing(6)
        self.task_combo = QComboBox()
        self.task_combo.setObjectName("task_combo")
        self.task_combo.setEditable(True)
        self.task_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.task_combo.lineEdit().setPlaceholderText("（可选）选择或输入任务…")
        self.task_combo.setFixedHeight(30)
        self._refresh_task_list()
        task_layout.addWidget(self.task_combo, stretch=1)

        self.new_task_btn = QPushButton("+")
        self.new_task_btn.setObjectName("new_task_btn")
        self.new_task_btn.setFixedSize(30, 30)
        self.new_task_btn.setToolTip("新建任务")
        task_layout.addWidget(self.new_task_btn)
        layout.addLayout(task_layout)

        # 当前模式
        self.mode_label = QLabel()
        self.mode_label.setObjectName("mode_label")
        self.mode_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.mode_label)

        # 倒计时
        self.timer_label = QLabel()
        self.timer_label.setObjectName("timer_label")
        self.timer_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.timer_label.setFont(QFont("Consolas", 52, QFont.Weight.Bold))
        layout.addWidget(self.timer_label)

        # 进度条
        self.progress = QProgressBar()
        self.progress.setTextVisible(True)
        layout.addWidget(self.progress)

        # 番茄计数
        self.count_label = QLabel()
        self.count_label.setObjectName("count_label")
        self.count_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.count_label)

        layout.addStretch()

        # 控制按钮行
        btn_layout = QHBoxLayout()
        self.start_btn = QPushButton("▶ 开始")
        self.start_btn.setObjectName("start_btn")
        self.start_btn.setFixedHeight(36)
        self.pause_btn = QPushButton("⏸ 暂停")
        self.pause_btn.setFixedHeight(36)
        self.pause_btn.setEnabled(False)
        self.reset_btn = QPushButton("↺ 重置")
        self.reset_btn.setObjectName("reset_btn")
        self.reset_btn.setFixedHeight(36)

        btn_layout.addWidget(self.start_btn)
        btn_layout.addWidget(self.pause_btn)
        btn_layout.addWidget(self.reset_btn)
        layout.addLayout(btn_layout)

        # 设置 + 统计按钮行
        bottom_layout = QHBoxLayout()
        self.settings_btn = QPushButton("⚙ 设置")
        self.settings_btn.setFixedHeight(34)
        self.stats_btn = QPushButton("\U0001F4CA 统计")
        self.stats_btn.setObjectName("stats_btn")
        self.stats_btn.setFixedHeight(34)
        bottom_layout.addWidget(self.settings_btn)
        bottom_layout.addWidget(self.stats_btn)
        layout.addLayout(bottom_layout)

    # ---------- Toast ----------
    def _init_toast(self):
        self._toast = Toast()

    # ---------- 信号连接 ----------
    def _connect_signals(self):
        self.start_btn.clicked.connect(self._on_start)
        self.pause_btn.clicked.connect(self._on_pause)
        self.reset_btn.clicked.connect(self._on_reset)
        self.settings_btn.clicked.connect(self._on_settings)
        self.stats_btn.clicked.connect(self._on_stats)
        self.new_task_btn.clicked.connect(self._on_new_task)

        self._model.ticked.connect(self._on_tick)
        self._model.phase_switched.connect(self._on_phase_switched)
        self._model.cycle_changed.connect(self._on_cycle_changed)
        self._model.work_completed.connect(self._on_work_completed)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._on_timer_fire)

    def _on_start(self):
        self._model.current_task = self.task_combo.currentText().strip()
        self._model.start()
        self._timer.start(1000)
        self.start_btn.setEnabled(False)
        self.pause_btn.setEnabled(True)
        self.task_combo.setEnabled(False)
        self.new_task_btn.setEnabled(False)

    def _on_pause(self):
        self._model.pause()
        self._timer.stop()
        self.start_btn.setEnabled(True)
        self.pause_btn.setEnabled(False)
        self.task_combo.setEnabled(True)
        self.new_task_btn.setEnabled(True)

    def _on_reset(self):
        self._model.reset()
        self._timer.stop()
        self.start_btn.setEnabled(True)
        self.pause_btn.setEnabled(False)
        self.task_combo.setEnabled(True)
        self.new_task_btn.setEnabled(True)
        self._full_update()

    def _on_timer_fire(self):
        self._model.tick()

    def _on_settings(self):
        m = self._model
        dlg = SettingsDialog(
            work_min=m.work_sec // 60,
            short_min=m.short_break_sec // 60,
            long_min=m.long_break_sec // 60,
            cycles=m.cycles_before_long,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            m.apply_settings(
                dlg.work_spin.value(),
                dlg.short_spin.value(),
                dlg.long_spin.value(),
                dlg.cycle_spin.value(),
            )
            self._timer.stop()
            self.start_btn.setEnabled(True)
            self.pause_btn.setEnabled(False)
            self.task_combo.setEnabled(True)
            self.new_task_btn.setEnabled(True)
            self._full_update()

    def _on_stats(self):
        dlg = StatsDialog(self._db, parent=self)
        dlg.exec()

    def _on_new_task(self):
        dlg = TaskDialog(parent=self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            name = dlg.task_name()
            if name:
                idx = self.task_combo.findText(name)
                if idx >= 0:
                    self.task_combo.removeItem(idx)
                self.task_combo.insertItem(0, name)
                self.task_combo.setCurrentIndex(0)
                self._model.current_task = name

    def _refresh_task_list(self):
        self.task_combo.clear()
        self.task_combo.addItem("")
        for name in self._db.get_task_names():
            self.task_combo.addItem(name)

    # --- Model → UI 更新 ---
    def _on_tick(self, remaining: int, total: int, phase: Phase):
        mins, secs = divmod(remaining, 60)
        self.timer_label.setText(f"{mins:02d}:{secs:02d}")
        pct = int((total - remaining) / total * 100) if total > 0 else 0
        self.progress.setMaximum(total)
        self.progress.setValue(total - remaining)
        self.progress.setFormat(f"{pct}%")

    def _on_phase_switched(self, phase: Phase, msg: str):
        self._full_update()
        if phase == Phase.WORK:
            self.task_combo.setEnabled(True)
            self.new_task_btn.setEnabled(True)
        self._show_notification(phase, msg)

    def _on_cycle_changed(self, count: int):
        self.count_label.setText(f"已完成: {count} 个番茄")

    def _on_work_completed(self, task_name: str, started_at: str, duration_sec: int):
        self._db.add_session(task_name, started_at, duration_sec)
        self._refresh_task_list()
        cur_text = self.task_combo.currentText().strip()
        if cur_text:
            idx = self.task_combo.findText(cur_text)
            if idx >= 0:
                self.task_combo.setCurrentIndex(idx)

    def _full_update(self):
        m = self._model
        mins, secs = divmod(m.remaining, 60)
        self.timer_label.setText(f"{mins:02d}:{secs:02d}")
        self.mode_label.setText(f"当前模式: {m.phase.value}")
        self.progress.setMaximum(m.total)
        self.progress.setValue(m.total - m.remaining)
        self.progress.setFormat(f"{m.progress_pct()}%")
        self.progress.setProperty("phase", m.phase.css_key)
        self._restyle_progress()
        self.count_label.setText(f"已完成: {m.completed_work} 个番茄")

    def _restyle_progress(self):
        from PyQt6.QtWidgets import QStyle
        self.progress.style().unpolish(self.progress)
        self.progress.style().polish(self.progress)

    # ---------- 通知 ----------
    def _show_notification(self, phase: Phase, msg: str):
        task_name = self._model.current_task
        self.tray.showMessage("番茄钟", msg, QSystemTrayIcon.MessageIcon.Information, 4000)
        QApplication.beep()
        self._toast.show_message(phase, task_name)

    # ---------- 系统托盘 ----------
    def _init_tray(self):
        self.tray = QSystemTrayIcon(self)
        self.tray.setToolTip("番茄钟")
        self.tray.setIcon(self._build_tray_icon())

        menu = QMenu()
        menu.addAction("显示窗口", self.show)
        menu.addAction("退出", QApplication.quit)
        self.tray.setContextMenu(menu)
        self.tray.show()

    def _build_tray_icon(self) -> QIcon:
        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.GlobalColor.transparent)
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor("#f38ba8"))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(2, 2, 28, 28)
        p.end()
        return QIcon(pixmap)

    def closeEvent(self, event):
        event.ignore()
        self.hide()
        self.tray.showMessage("番茄钟", "已最小化到系统托盘",
                              QSystemTrayIcon.MessageIcon.Information, 2000)


# ═══════════════════ 设置对话框 ═══════════════════
class SettingsDialog(QDialog):
    def __init__(self, work_min, short_min, long_min, cycles, parent=None):
        super().__init__(parent)
        self.setWindowTitle("设置")
        self.setMinimumWidth(280)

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


# ═══════════════════ 入口 ═══════════════════
def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(QSS)

    db = Database()
    model = TimerModel()
    window = PomodoroTimer(model, db)
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
