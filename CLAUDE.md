# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概述
PyQt6 番茄钟应用，单文件项目。

## 运行环境
- Python: `D:/Anaconda/envs/newest/python.exe`（只读使用，不可修改此环境）

## 运行方式
```bash
D:/Anaconda/envs/newest/python.exe "d:\python code\For Claude code test\test.py"
```

## 代码结构

```
test.py                          # 唯一源文件
├── Phase(Enum)                  # WORK / SHORT_BREAK / LONG_BREAK
├── PomodoroTimer(QWidget)       # 主窗口 + 核心逻辑
│   ├── _init_ui()               # 界面布局
│   ├── _init_tray()             # 系统托盘
│   ├── _start/_pause/_reset     # 控制
│   ├── _tick()                  # 每秒回调
│   └── _switch_phase()          # 阶段切换: WORK→短休→WORK→...→长休→WORK
└── SettingsDialog(QDialog)      # 设置对话框（时长 + 周期数）
```

默认配置: 工作40分钟 / 短休8分钟 / 长休15分钟 / 4轮一长休。

## Git
- 远程仓库: `https://github.com/Desutiny/pomodoro-timer`
- `gh` CLI 路径: `/c/Program Files/GitHub CLI/gh`
