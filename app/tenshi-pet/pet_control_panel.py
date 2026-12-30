#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""双人桌宠控制面板：依神紫苑 × 比那名居天子。

A small local control panel for the interactive Shion + Tenshi desktop pets.
It talks to the pets through pet_link.py's loopback UDP bus; no external
network connections are made.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

if (
    os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland"
    and "QT_QPA_PLATFORM" not in os.environ
):
    os.environ["QT_QPA_PLATFORM"] = "xcb"

import PyQt5 as _PyQt5

_qt_base = Path(getattr(sys, "_MEIPASS", Path(_PyQt5.__file__).resolve().parent))
for _cand_plugins in (
    Path(_PyQt5.__file__).resolve().parent / "Qt5" / "plugins",
    _qt_base / "PyQt5" / "Qt5" / "plugins",
    _qt_base / "PyQt5" / "Qt" / "plugins",
):
    if _cand_plugins.is_dir():
        os.environ.setdefault("QT_PLUGIN_PATH", str(_cand_plugins))
        os.environ.setdefault("QT_QPA_PLATFORM_PLUGIN_PATH", str(_cand_plugins / "platforms"))
        break

from PyQt5.QtCore import QLockFile, QSize, Qt, QTimer, QUrl
from PyQt5.QtGui import QDesktopServices, QFont, QIcon
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from pet_link import (
    CONFIG_ROOT,
    PEERS_DIR,
    PeerSnapshot,
    PetLink,
    read_legacy_shion_status,
    stop_legacy_shion,
)

APP_DIR = Path(__file__).resolve().parent
SHION_DIR = Path(
    os.environ.get("SHION_PET_DIR", str(APP_DIR.parent / "shion-pet"))
).expanduser().resolve()
TENSHI_SCRIPT = APP_DIR / "tenshi_pet.py"
SHION_BRIDGE_SCRIPT = APP_DIR / "shion_bridge.py"
SHION_STATE_PATH = Path.home() / ".config" / "shion_pet" / "state.json"
TENSHI_STATE_PATH = CONFIG_ROOT / "tenshi_state.json"
PANEL_LOCK_PATH = CONFIG_ROOT / "pet_control_panel.lock"
GUIDE_PATH = APP_DIR.parents[1] / "README.txt"
ICON_PATH = APP_DIR / "assets" / "panel_icon.png"

SHION_OPTIONS: List[Tuple[str, str]] = [
    ("auto_walk", "自动漫步"),
    ("flight_enabled", "允许飞行"),
    ("auto_act", "随机小动作 / 自动打盹"),
    ("show_bubbles", "台词气泡"),
    ("on_top", "窗口置顶"),
    ("watch_mode", "围观工作"),
    ("follow_cursor", "追着鼠标脚边晃"),
    ("work_glasses", "圆框小眼镜"),
    ("wasd_control", "WASD 手动控制（M）"),
]
SHION_DEFAULTS: Dict[str, Any] = {
    "auto_walk": True,
    "flight_enabled": True,
    "auto_act": True,
    "show_bubbles": True,
    "on_top": True,
    "watch_mode": True,
    "follow_cursor": False,
    "work_glasses": False,
    "wasd_control": False,
}

TENSHI_OPTIONS: List[Tuple[str, str]] = [
    ("auto_walk", "自动漫步"),
    ("flight_enabled", "允许飞行"),
    ("auto_act", "随机小动作 / 自动打盹"),
    ("show_bubbles", "台词气泡"),
    ("on_top", "窗口置顶"),
    ("watch_mode", "围观工作"),
    ("follow_cursor", "追着鼠标脚边晃"),
    ("work_glasses", "圆框小眼镜"),
    ("celestial_outfit", "新版天子立绘"),
    ("wasd_control", "WASD 手动控制（M）"),
]
TENSHI_DEFAULTS: Dict[str, Any] = {
    "auto_walk": True,
    "flight_enabled": True,
    "wasd_control": False,
    "auto_act": True,
    "auto_interact_shion": True,
    "show_bubbles": True,
    "on_top": True,
    "watch_mode": True,
    "follow_cursor": False,
    "work_glasses": False,
    "celestial_outfit": True,
}

SHION_ACTIONS: List[Tuple[str, str]] = [
    ("fly", "幽灵飞行"),
    ("wave", "挥手"),
    ("headpat", "摸头"),
    ("feed", "饭团"),
    ("tea", "热茶"),
    ("cheer", "加油"),
    ("watch", "围观"),
    ("peek", "探头"),
    ("fortune", "抽签"),
    ("coin", "扔硬币"),
    ("beg", "讨钱"),
    ("walk", "散步"),
    ("sleep", "睡 / 醒"),
    ("dizzy", "转圈（彩蛋）"),
    ("tease_cry", "戳哭（彩蛋）"),
]
TENSHI_ACTIONS: List[Tuple[str, str]] = [
    ("sword", "绯想之剑"),
    ("ride", "乘要石飞行"),
    ("idle", "恢复待机"),
    ("wave", "挥手"),
    ("headpat", "摸头"),
    ("feed", "仙桃"),
    ("tea", "热茶"),
    ("cheer", "加油"),
    ("watch", "围观"),
    ("peek", "探头"),
    ("fortune", "运势签"),
    ("coin", "抛硬币"),
    ("sit_smug", "坐姿赏桃"),
    ("walk", "散步"),
    ("sleep", "睡 / 醒"),
    ("dizzy", "转圈（彩蛋）"),
    ("tease_cry", "戳哭（彩蛋）"),
]

TENSHI_ART = [
    ("idle_1", "抱桃"), ("idle_2", "眨眼"), ("walk_1", "迈步一"), ("walk_2", "迈步二"),
    ("drag_1", "拎起·惊讶"), ("drag_2", "拎起·眨眼"), ("happy_1", "开心"), ("happy_2", "雀跃"),
    ("cry_1", "委屈"), ("cry_2", "大哭"), ("wave", "挥手"), ("cheer", "加油"),
    ("eat", "吃桃"), ("tea", "喝茶"), ("give_coin", "递硬币"), ("sit_smug", "坐姿赏桃"),
    ("watch_1", "托腮"), ("watch_2", "托腮眨眼"), ("sleep_1", "小憩"), ("sleep_2", "熟睡"),
    ("dizzy", "晕乎乎"), ("peek_edge", "探头"), ("sword_pose", "绯想之剑"), ("ride", "乘坐要石"),
    ("walk_pass", "换步"), ("peek_blink", "探头眨眼"), ("ride_blink", "侧坐眨眼"),
    ("duo_flight", "双人同乘"),
]

DUO_ACTIONS: List[Tuple[str, str, str]] = [
    ("greet_pair", "走过去打招呼", "紫苑走到天子身旁挥手问好"),
    ("share_peach", "投喂大仙桃", "紫苑饱食 +30、心情 +12"),
    ("give_coin", "塞硬币（85%）", "天子塞硬币，紫苑有 85% 概率接住"),
    ("luck_test", "强运与不幸", "试试天人的强运，偶尔紫苑还会追着硬币跑"),
    ("sit_close", "悄悄靠近", "紫苑带着小乌云走到天子身旁，一起打盹"),
    ("tea_party", "双人热茶茶会", "两只一起喝茶歇一会儿"),
    ("headpat_peer", "摸摸紫苑的头", "天子给紫苑摸摸头"),
    ("cheer_together", "联合欢呼", "凭依华最强搭档一起加油"),
    ("comfort_cry", "护短安慰", "紫苑委屈时天子拔剑护短"),
    ("keystone_tease", "同乘要石飞一圈", "两人都开启「允许飞行」后，天子带紫苑绕屏幕飞一圈"),
    ("walk_together", "一起散步", "两只一起巡视桌面"),
    ("sleep_together", "并肩打盹", "两只一起靠在一起睡觉"),
]
DUO_RANDOM = ("random", "随机双人互动", "根据紫苑状态随机挑选一个双人互动")

STATE_NAMES: Dict[str, str] = {
    "flight": "空中漫步", "duo_flight": "带紫苑兜风", "passenger": "同乘要石", "landing": "降落中",
    "idle": "待机",
    "walk": "散步",
    "watch": "陪护",
    "wave": "挥手",
    "eat": "吃点心",
    "tea": "喝茶",
    "happy": "开心",
    "sit_beg": "讨钱",
    "sleep": "睡觉",
    "cry": "委屈",
    "dizzy": "晕乎乎",
    "peek_edge": "探头",
    "fall": "落下",
    "drag": "拖拽中",
    "sit_smug": "坐姿赏桃",
    "give_coin": "抛硬币",
    "manual": "WASD 手动",
    "cheer": "欢呼",
    "sword": "绯想之剑",
    "sword_pose": "绯想之剑",
    "ride": "乘坐要石",
    "art_preview": "预览立绘",
    "working": "专注陪护",
}

OPTION_TIPS: Dict[str, str] = {
    "auto_walk": "空闲时偶尔自己在桌面上散步",
    "flight_enabled": "允许自动漫步时起飞、点播飞行和手动升降。关闭时会落地，仍能走路和探头。",
    "auto_act": "空闲时随机做些小动作或打盹",
    "show_bubbles": "在桌宠头顶显示台词气泡",
    "on_top": "让桌宠窗口保持在其他窗口上方",
    "watch_mode": "工作陪护：久坐喝水提醒、时段问候等",
    "follow_cursor": "空闲时追着鼠标脚边晃",
    "work_glasses": "陪护/专注时戴上圆框小眼镜",
    "celestial_outfit": "勾选使用新版天子，取消后立即换回原版。选择会自动保存。",
    "wasd_control": "点击桌宠，按 M 切换。A / D 左右移动，允许飞行时 W 上升、S 下降。",
    "auto_interact_shion": "天子空闲时自动照看或随机和紫苑互动",
}

TONE_SELECTOR = "tone"


def _set_tone(widget: QWidget, tone: str) -> None:
    if widget.property(TONE_SELECTOR) == tone:
        return
    widget.setProperty(TONE_SELECTOR, tone)
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)


class PetControlPanel(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("root")
        self.setWindowTitle("双人桌宠控制面板")
        if ICON_PATH.exists():
            self.setWindowIcon(QIcon(str(ICON_PATH)))

        self._checks: Dict[str, Dict[str, QCheckBox]] = {"shion": {}, "tenshi": {}}
        self._action_buttons: Dict[str, List[QPushButton]] = {"shion": [], "tenshi": []}
        self._duo_buttons: List[QPushButton] = []
        self._pomo_buttons: List[QPushButton] = []
        self._last_presence: Optional[Tuple[bool, bool, bool]] = None
        self._starting = False
        self._pending_shion_launch = False
        self._start_started = 0.0
        self._config_grace_until = 0.0
        self._legacy_checked_at = 0.0
        self._legacy_info: Optional[Dict[str, Any]] = None
        self._shion_cfg: Dict[str, Any] = dict(SHION_DEFAULTS)
        self._tenshi_cfg: Dict[str, Any] = dict(TENSHI_DEFAULTS)

        self._build_ui()

        self.link = PetLink("panel", "桌宠控制面板")
        self._panel_snapshot = PeerSnapshot(
            pet_id="panel",
            display_name="桌宠控制面板",
            pid=os.getpid(),
            port=self.link.port,
            state="panel",
        )
        self._refresh_configs(force=True)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(250)

        QTimer.singleShot(0, self._center_on_screen)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        # Keep every action accessible on smaller displays and at high DPI.
        shell = QVBoxLayout(self)
        shell.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea(self)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setWidgetResizable(True)
        page = QWidget()
        page.setObjectName("panelContent")
        self.scroll.setWidget(page)
        shell.addWidget(self.scroll)
        root = QVBoxLayout(page)
        root.setContentsMargins(16, 10, 16, 10)
        root.setSpacing(7)

        header = QHBoxLayout()
        header.setSpacing(8)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        title = QLabel("双人桌宠控制面板")
        title.setObjectName("title")
        subtitle = QLabel("依神紫苑 × 比那名居天子 · 开关、动作与双人互动，一页搞定")
        subtitle.setObjectName("subtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles)
        header.addStretch(1)
        self.badge_shion = QLabel("紫苑 ● 离线")
        self.badge_tenshi = QLabel("天子 ● 离线")
        for badge in (self.badge_shion, self.badge_tenshi):
            badge.setProperty("role", "badge")
            badge.setProperty(TONE_SELECTOR, "offline")
            header.addWidget(badge)
        root.addLayout(header)

        bar = QFrame()
        bar.setObjectName("topBar")
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(12, 6, 12, 6)
        bar_layout.setSpacing(8)
        self.btn_start = QPushButton("启动双人桌宠")
        self.btn_start.setObjectName("primaryButton")
        self.btn_start.clicked.connect(self._start_duo)
        self.btn_stop = QPushButton("全部退出")
        self.btn_stop.setObjectName("dangerButton")
        self.btn_stop.clicked.connect(self._stop_all)
        self.btn_guide = QPushButton("打开使用说明书")
        self.btn_guide.clicked.connect(self._open_guide)
        self.msg_label = QLabel("正在等待桌宠上线…")
        self.msg_label.setObjectName("message")
        self.msg_label.setWordWrap(True)
        self.msg_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        bar_layout.addWidget(self.btn_start)
        bar_layout.addWidget(self.btn_stop)
        bar_layout.addWidget(self.btn_guide)
        bar_layout.addSpacing(4)
        bar_layout.addWidget(self.msg_label, 1)
        root.addWidget(bar)

        cards = QHBoxLayout()
        cards.setSpacing(12)
        shion_card = self._build_pet_card(
            "shion", "依神紫苑（Shion）", SHION_OPTIONS, SHION_ACTIONS, SHION_DEFAULTS
        )
        tenshi_card = self._build_pet_card(
            "tenshi", "比那名居天子（Tenshi）", TENSHI_OPTIONS, TENSHI_ACTIONS, TENSHI_DEFAULTS
        )
        cards.addWidget(shion_card, 1)
        cards.addWidget(tenshi_card, 1)
        root.addLayout(cards, 1)

        duo = QGroupBox("双人互动（凭依华）")
        duo_layout = QVBoxLayout(duo)
        duo_layout.setContentsMargins(12, 14, 12, 10)
        duo_layout.setSpacing(7)

        duo_top = QHBoxLayout()
        duo_top.setSpacing(8)
        self.chk_auto_interact = QCheckBox("自动照看 / 随机互动紫苑")
        self.chk_auto_interact.setToolTip(OPTION_TIPS["auto_interact_shion"])
        self.chk_auto_interact.toggled.connect(self._on_auto_interact_toggled)
        self.btn_duo_random = QPushButton(DUO_RANDOM[1])
        self.btn_duo_random.setObjectName("actionButton")
        self.btn_duo_random.setToolTip(DUO_RANDOM[2])
        self.btn_duo_random.clicked.connect(lambda _=False: self._on_duo_clicked("random"))
        self._duo_buttons.append(self.btn_duo_random)
        duo_top.addWidget(self.chk_auto_interact)
        duo_top.addSpacing(8)
        duo_top.addWidget(self.btn_duo_random)
        duo_top.addStretch(1)
        duo_layout.addLayout(duo_top)

        duo_grid = QGridLayout()
        duo_grid.setHorizontalSpacing(8)
        duo_grid.setVerticalSpacing(6)
        for idx, (kind, label, tip) in enumerate(DUO_ACTIONS):
            btn = QPushButton(label)
            btn.setObjectName("actionButton")
            btn.setToolTip(tip)
            btn.clicked.connect(lambda _=False, k=kind: self._on_duo_clicked(k))
            duo_grid.addWidget(btn, idx // 5, idx % 5)
            self._duo_buttons.append(btn)
            if kind == "keystone_tease":
                self.duo_ride_btn = btn
        for col in range(5):
            duo_grid.setColumnStretch(col, 1)
        duo_layout.addLayout(duo_grid)

        pomo_row = QHBoxLayout()
        pomo_row.setSpacing(6)
        pomo_label = QLabel("双人专注")
        pomo_label.setObjectName("sectionLabel")
        pomo_row.addWidget(pomo_label)
        for label, mode, seconds in [
            ("专注 25 分钟", "focus", 25 * 60),
            ("专注 15 分钟", "focus", 15 * 60),
            ("短歇 5 分钟", "break", 5 * 60),
        ]:
            btn = QPushButton(label)
            btn.setObjectName("actionButton")
            btn.clicked.connect(
                lambda _=False, m=mode, s=seconds: self._on_pomo_clicked(m, s)
            )
            pomo_row.addWidget(btn)
            self._pomo_buttons.append(btn)
        btn_stop_pomo = QPushButton("结束计时")
        btn_stop_pomo.setObjectName("actionButton")
        btn_stop_pomo.clicked.connect(lambda _=False: self._on_pomo_clicked("stop", 0))
        pomo_row.addWidget(btn_stop_pomo)
        self._pomo_buttons.append(btn_stop_pomo)
        pomo_row.addStretch(1)
        duo_layout.addLayout(pomo_row)

        root.addWidget(duo)

        footer = QLabel(
            "点「立绘图鉴」可逐张预览，取消勾选「新版天子立绘」可换回原版。"
            "点击任一桌宠按 M 切换手动控制。A / D 左右移动，开启「允许飞行」后可用 W / S 升降。"
        )
        footer.setObjectName("footer")
        footer.setWordWrap(True)
        root.addWidget(footer)

        self._apply_style()
        screen = QApplication.primaryScreen()
        if screen is not None:
            area = screen.availableGeometry()
            self.resize(min(1120, area.width() - 32), min(760, area.height() - 56))

    def _build_pet_card(
        self,
        pet_id: str,
        title: str,
        options: List[Tuple[str, str]],
        actions: List[Tuple[str, str]],
        defaults: Dict[str, Any],
    ) -> QGroupBox:
        box = QGroupBox(title)
        layout = QVBoxLayout(box)
        layout.setContentsMargins(12, 14, 12, 10)
        layout.setSpacing(6)

        status = QLabel("未运行")
        status.setProperty("role", "status")
        status.setProperty(TONE_SELECTOR, "offline")
        if pet_id == "shion":
            self.status_shion = status
        else:
            self.status_tenshi = status
        layout.addWidget(status)

        section = QLabel("开关")
        section.setObjectName("sectionLabel")
        layout.addWidget(section)

        opts_grid = QGridLayout()
        opts_grid.setHorizontalSpacing(12)
        opts_grid.setVerticalSpacing(4)
        for idx, (attr, label) in enumerate(options):
            cb = QCheckBox(label)
            cb.setToolTip(OPTION_TIPS.get(attr, ""))
            cb.setChecked(bool(defaults.get(attr, False)))
            cb.toggled.connect(
                lambda checked, pid=pet_id, key=attr: self._on_option_toggled(pid, key, checked)
            )
            opts_grid.addWidget(cb, idx // 2, idx % 2)
            self._checks[pet_id][attr] = cb
        opts_grid.setColumnStretch(0, 1)
        opts_grid.setColumnStretch(1, 1)
        layout.addLayout(opts_grid)

        section = QLabel("动作")
        section.setObjectName("sectionLabel")
        if pet_id == "tenshi":
            row = QHBoxLayout()
            row.addWidget(section)
            row.addStretch()
            self.gallery_btn = QPushButton("立绘图鉴")
            self.gallery_btn.setObjectName("actionButton")
            self.gallery_btn.setToolTip("浏览当前整套立绘，点击缩略图在桌面预览")
            self.gallery_btn.clicked.connect(self._show_gallery)
            row.addWidget(self.gallery_btn)
            layout.addLayout(row)
        else:
            layout.addWidget(section)

        act_grid = QGridLayout()
        act_grid.setHorizontalSpacing(6)
        act_grid.setVerticalSpacing(5)
        columns = 4
        slot = 0
        for name, label in actions:
            btn = QPushButton(label)
            btn.setObjectName("actionButton")
            if pet_id == "tenshi" and name == "ride":
                self.ride_btn = btn
                btn.setToolTip("开启天子的「允许飞行」后可用")
            if pet_id == "shion" and name == "fly":
                self.fly_btn = btn
                btn.setToolTip("开启紫苑的「允许飞行」后可用")
            btn.clicked.connect(
                lambda _=False, pid=pet_id, n=name: self._on_action_clicked(pid, n)
            )
            if pet_id == "tenshi" and name == "idle":
                row.insertWidget(2, btn)
            else:
                act_grid.addWidget(btn, slot // columns, slot % columns)
                slot += 1
            self._action_buttons[pet_id].append(btn)
        for col in range(columns):
            act_grid.setColumnStretch(col, 1)
        layout.addLayout(act_grid)
        layout.addStretch(1)
        return box

    def _show_gallery(self) -> None:
        modern = self._checks["tenshi"]["celestial_outfit"].isChecked()
        folder = APP_DIR / "assets" / ("celestial" if modern else "frames")
        frames = TENSHI_ART if modern else TENSHI_ART[:23]
        dlg = QDialog(self)
        edition = "新版" if modern else "原版"
        dlg.setWindowTitle(f"天子立绘图鉴  ·  {edition}  ·  {len(frames)} 张")
        body = QVBoxLayout(dlg)
        grid = QGridLayout()
        grid.setSpacing(6)
        note = QLabel("点击立绘，在桌面预览 8 秒。预览不消耗仙桃或硬币。")
        if self._peer("tenshi") is None:
            note.setText("天子离线中，启动桌宠后可在桌面预览。")
        body.addWidget(note)
        body.addLayout(grid)
        dlg.setStyleSheet("""
            QToolButton { background: #ffffff; color: #423964; border: 1px solid #ded9ef;
                          border-radius: 10px; padding: 3px; }
            QToolButton:hover { border-color: #8a78c2; background: #f6f3ff; }
            QToolButton:checked { border: 2px solid #8364c6; background: #ece6ff; }
        """)

        def preview(name: str, label: str) -> None:
            if self._send_command("tenshi", {"op": "preview", "frame": name}):
                note.setText(f"已点选「{label}」，8 秒后自动恢复。")
            else:
                note.setText("天子离线中，启动桌宠后可在桌面预览。")

        for idx, (name, label) in enumerate(frames):
            tile = QToolButton(dlg)
            tile.setCheckable(True)
            tile.setAutoExclusive(True)
            tile.setFixedSize(112, 128)
            tile.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            tile.setIcon(QIcon(str(folder / f"tenshi_{name}.png")))
            tile.setIconSize(QSize(94, 94))
            tile.setText(label)
            tile.clicked.connect(lambda _, n=name, l=label: preview(n, l))
            grid.addWidget(tile, idx // 7, idx % 7)
        foot = QHBoxLayout()
        foot.addStretch()
        reset = QPushButton("恢复待机")
        reset.clicked.connect(lambda: self._on_action_clicked("tenshi", "idle"))
        reset.clicked.connect(dlg.accept)
        foot.addWidget(reset)
        done = QPushButton("关闭")
        done.clicked.connect(dlg.reject)
        foot.addWidget(done)
        body.addLayout(foot)
        dlg.exec_()
        dlg.deleteLater()

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            QWidget#root, QWidget#panelContent {
                background-color: #f6f2fc;
                color: #403252;
                font-family: "Microsoft YaHei UI", "Microsoft YaHei", "Segoe UI";
                font-size: 12px;
            }
            QLabel#title {
                font-size: 25px;
                font-weight: 800;
                color: #352546;
            }
            QLabel#subtitle {
                font-size: 12px;
                color: #85749b;
            }
            QLabel[role="badge"] {
                background-color: #eee8f8;
                color: #84719a;
                border: 1px solid #ddcff1;
                border-radius: 10px;
                padding: 3px 10px;
                font-weight: 600;
            }
            QLabel[role="badge"][tone="online"] {
                background-color: #e8f7ee;
                color: #2e8b5c;
                border-color: #bfe5cf;
            }
            QLabel[role="badge"][tone="legacy"] {
                background-color: #fff5e3;
                color: #a27020;
                border-color: #f1d8a8;
            }
            QFrame#topBar {
                background-color: #fffaff;
                border: 1px solid #ddcff1;
                border-radius: 13px;
            }
            QLabel#message {
                color: #7c6993;
                font-size: 12px;
            }
            QGroupBox {
                background-color: #fffaff;
                border: 1px solid #ddcff1;
                border-radius: 14px;
                margin-top: 13px;
                padding: 6px;
                font-size: 14px;
                font-weight: 700;
                color: #4b356c;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top left;
                left: 14px;
                padding: 0 5px;
                background-color: transparent;
            }
            QGroupBox QLabel {
                font-weight: 400;
                color: #4d3d60;
            }
            QGroupBox QCheckBox {
                font-weight: 400;
                color: #473759;
                spacing: 6px;
            }
            QLabel#sectionLabel {
                color: #8a6eb6;
                font-size: 12px;
                font-weight: 700;
                padding-top: 2px;
            }
            QLabel[role="status"] {
                color: #9383a8;
                font-size: 12px;
                padding-bottom: 4px;
            }
            QLabel[role="status"][tone="online"] {
                color: #2f8f60;
                font-weight: 600;
            }
            QLabel[role="status"][tone="legacy"] {
                color: #aa771f;
                font-weight: 600;
            }
            QPushButton {
                background-color: #ffffff;
                border: 1px solid #d4c3eb;
                border-radius: 8px;
                padding: 6px 10px;
                color: #433356;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #f2eaff;
                border-color: #b79ade;
            }
            QPushButton:pressed {
                background-color: #e7d9fc;
            }
            QPushButton:disabled {
                color: #b9acc8;
                background-color: #fbf8ff;
                border-color: #ecdfF8;
            }
            QPushButton#primaryButton {
                background-color: #8968d4;
                border-color: #8968d4;
                color: #ffffff;
                font-weight: 700;
                padding: 8px 16px;
            }
            QPushButton#primaryButton:hover {
                background-color: #7a59c6;
                border-color: #7a59c6;
            }
            QPushButton#primaryButton:disabled {
                background-color: #c7b7e6;
                border-color: #c7b7e6;
                color: #f6f2fc;
            }
            QPushButton#dangerButton {
                background-color: #fff2f5;
                border-color: #efc5d0;
                color: #b25a71;
            }
            QPushButton#dangerButton:hover {
                background-color: #ffe5eb;
            }
            QPushButton#actionButton {
                padding: 4px 6px;
            }
            QLabel#footer {
                color: #8e7ea2;
                font-size: 11px;
            }
            """
        )

    # --------------------------------------------------------------- helpers
    def _set_message(self, text: str) -> None:
        self.msg_label.setText(text)

    def _center_on_screen(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        geo = self.frameGeometry()
        geo.moveCenter(avail.center())
        self.move(geo.topLeft())

    def _pythonw(self) -> Path:
        venv_python = APP_DIR / ".venv" / "Scripts" / "pythonw.exe"
        if venv_python.exists():
            return venv_python
        exe = Path(sys.executable)
        if os.name == "nt" and exe.name.lower() == "python.exe":
            candidate = exe.with_name("pythonw.exe")
            if candidate.exists():
                return candidate
        return exe

    def _spawn(self, script: Path) -> bool:
        if not script.exists():
            self._set_message(f"找不到启动脚本：{script.name}")
            QMessageBox.warning(self, "启动失败", f"找不到启动脚本：\n{script}")
            return False
        env = os.environ.copy()
        env["SHION_PET_DIR"] = str(SHION_DIR)
        kwargs: Dict[str, Any] = {
            "cwd": str(APP_DIR),
            "env": env,
            "stdin": subprocess.DEVNULL,
            "stdout": subprocess.DEVNULL,
            "stderr": subprocess.DEVNULL,
        }
        if os.name == "nt":
            kwargs["creationflags"] = getattr(
                subprocess, "CREATE_NEW_PROCESS_GROUP", 0
            ) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= getattr(subprocess, "STARTF_USESHOWWINDOW", 1)
            startupinfo.wShowWindow = getattr(subprocess, "SW_HIDE", 0)
            kwargs["startupinfo"] = startupinfo
        else:
            kwargs["start_new_session"] = True
        try:
            subprocess.Popen([str(self._pythonw()), str(script)], **kwargs)
            return True
        except OSError as exc:
            self._set_message(f"启动失败：{exc}")
            QMessageBox.warning(self, "启动失败", f"无法启动 {script.name}：\n{exc}")
            return False

    def _peer(self, pet_id: str) -> Optional[PeerSnapshot]:
        return self.link.get_peer(pet_id)

    def _send_command(self, pet_id: str, payload: Dict[str, Any]) -> bool:
        peer = self._peer(pet_id)
        if peer is None:
            return False
        try:
            return self.link.send_event("panel_command", pet_id, payload) > 0
        except Exception:
            return False

    def _read_config(self, path: Path, defaults: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return None
        if not isinstance(data, dict):
            return None
        merged = dict(defaults)
        merged.update(data)
        return merged

    def _refresh_configs(self, force: bool = False) -> None:
        shion = self._read_config(SHION_STATE_PATH, SHION_DEFAULTS)
        if shion is not None:
            self._shion_cfg = shion
        tenshi = self._read_config(TENSHI_STATE_PATH, TENSHI_DEFAULTS)
        if tenshi is not None:
            self._tenshi_cfg = tenshi
        peer = self._peer("tenshi")
        if peer and "celestial_outfit" in peer.extra:
            self._tenshi_cfg["celestial_outfit"] = bool(peer.extra["celestial_outfit"])
        if not force and time.monotonic() < self._config_grace_until:
            return
        self._apply_config_checks()

    def _apply_config_checks(self) -> None:
        for attr, cb in self._checks["shion"].items():
            self._set_check_silently(cb, bool(self._shion_cfg.get(attr, SHION_DEFAULTS.get(attr, False))))
        for attr, cb in self._checks["tenshi"].items():
            self._set_check_silently(cb, bool(self._tenshi_cfg.get(attr, TENSHI_DEFAULTS.get(attr, False))))
        self._set_check_silently(
            self.chk_auto_interact,
            bool(self._tenshi_cfg.get("auto_interact_shion", True)),
        )

    @staticmethod
    def _set_check_silently(cb: QCheckBox, value: bool) -> None:
        if cb.isChecked() == value:
            return
        cb.blockSignals(True)
        cb.setChecked(value)
        cb.blockSignals(False)

    @staticmethod
    def _format_pomo(peer: PeerSnapshot) -> str:
        if not peer.pomo_mode:
            return ""
        remaining = max(0, int(round(peer.pomo_remaining)))
        minutes, seconds = divmod(remaining, 60)
        label = "专注" if peer.pomo_mode == "focus" else "休息"
        return f" · {label} {minutes:02d}:{seconds:02d}"

    def _shion_status_text(
        self, peer: Optional[PeerSnapshot], legacy: Optional[Dict[str, Any]]
    ) -> Tuple[str, str]:
        if peer is not None:
            state = STATE_NAMES.get(peer.state, peer.state)
            text = (
                f"在线 · {state} · 心情 {int(round(peer.mood))} · "
                f"饱食 {int(round(peer.hunger))} · 硬币 {peer.coins}{self._format_pomo(peer)}"
            )
            return text, "online"
        if legacy is not None:
            text = (
                f"单人版运行中（不参与双人互动） · 心情 {int(round(legacy.get('mood', 0)))} · "
                f"饱食 {int(round(legacy.get('hunger', 0)))} · 硬币 {int(legacy.get('coins', 0))}"
            )
            return text, "legacy"
        return "未运行 · 点击「启动双人桌宠」唤醒她", "offline"

    def _tenshi_status_text(self, peer: Optional[PeerSnapshot]) -> Tuple[str, str]:
        if peer is not None:
            state = STATE_NAMES.get(peer.state, peer.state)
            peaches = int(peer.extra.get("peaches", 0))
            text = (
                f"在线 · {state} · 心情 {int(round(peer.mood))} · "
                f"饱食 {int(round(peer.hunger))} · 仙桃 {peaches} · "
                f"硬币 {peer.coins}{self._format_pomo(peer)}"
            )
            return text, "online"
        return "未运行 · 点击「启动双人桌宠」唤醒她", "offline"

    def _render_presence(
        self,
        shion: Optional[PeerSnapshot],
        tenshi: Optional[PeerSnapshot],
        legacy: Optional[Dict[str, Any]],
    ) -> None:
        text, tone = self._shion_status_text(shion, legacy)
        self.status_shion.setText(text)
        _set_tone(self.status_shion, tone)
        text, tone = self._tenshi_status_text(tenshi)
        self.status_tenshi.setText(text)
        _set_tone(self.status_tenshi, tone)

        if shion is not None:
            badge_text, badge_tone = "紫苑 ● 在线", "online"
        elif legacy is not None:
            badge_text, badge_tone = "紫苑 ● 单人版", "legacy"
        else:
            badge_text, badge_tone = "紫苑 ● 离线", "offline"
        self.badge_shion.setText(badge_text)
        _set_tone(self.badge_shion, badge_tone)

        if tenshi is not None:
            badge_text, badge_tone = "天子 ● 在线", "online"
        else:
            badge_text, badge_tone = "天子 ● 离线", "offline"
        self.badge_tenshi.setText(badge_text)
        _set_tone(self.badge_tenshi, badge_tone)

    def _update_controls(
        self,
        shion_online: bool,
        tenshi_online: bool,
        legacy: Optional[Dict[str, Any]],
    ) -> None:
        for cb in self._checks["shion"].values():
            cb.setEnabled(shion_online)
        for btn in self._action_buttons["shion"]:
            btn.setEnabled(shion_online)
        for cb in self._checks["tenshi"].values():
            cb.setEnabled(tenshi_online)
        for btn in self._action_buttons["tenshi"]:
            btn.setEnabled(tenshi_online)
        t_fly = self._checks["tenshi"]["flight_enabled"].isChecked()
        s_fly = self._checks["shion"]["flight_enabled"].isChecked()
        self.ride_btn.setEnabled(tenshi_online and t_fly)
        self.fly_btn.setEnabled(shion_online and s_fly)
        both = shion_online and tenshi_online
        for btn in self._duo_buttons:
            btn.setEnabled(both)
        self.duo_ride_btn.setEnabled(both and t_fly and s_fly)
        self.chk_auto_interact.setEnabled(tenshi_online)
        for btn in self._pomo_buttons:
            btn.setEnabled(tenshi_online)
        self.btn_start.setEnabled(not self._starting)
        self.btn_stop.setEnabled(
            shion_online or tenshi_online or legacy is not None or self._starting
        )

    # ---------------------------------------------------------------- actions
    def _start_duo(self) -> None:
        if self._starting:
            return
        shion = self._peer("shion")
        tenshi = self._peer("tenshi")
        if shion is not None and tenshi is not None:
            self._set_message("双宠已经在线啦，直接使用下面的开关和互动按钮就行。")
            return
        if not SHION_BRIDGE_SCRIPT.exists():
            self._set_message("找不到紫苑互动桥接脚本 shion_bridge.py。")
            QMessageBox.warning(
                self, "启动失败", f"找不到紫苑互动桥接脚本：\n{SHION_BRIDGE_SCRIPT}"
            )
            return
        if not (SHION_DIR / "shion_pet.py").exists():
            self._set_message("找不到 shion-pet 目录，无法启动互动版紫苑。")
            QMessageBox.warning(
                self,
                "启动失败",
                "找不到 shion-pet 目录。请确认 shion-pet 和 tenshi-pet 位于桌面同级目录，"
                "或设置环境变量 SHION_PET_DIR。",
            )
            return

        legacy = read_legacy_shion_status() if shion is None else None
        if legacy is not None:
            ans = QMessageBox.question(
                self,
                "切换到双人互动版紫苑",
                f"检测到单人版「{legacy.get('name', '依神紫苑')}」正在运行。\n\n"
                "双人互动需要切换到互动版紫苑（存档完全共用，WASD/M 手动控制会保留）。\n\n"
                "现在关闭单人版并启动双人模式吗？",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes,
            )
            if ans != QMessageBox.Yes:
                self._set_message("已取消启动，单人版紫苑保持运行。")
                return
            if not stop_legacy_shion(timeout=2.5):
                self._set_message("未能关闭单人版紫苑，请先手动退出后再启动双人模式。")
                QMessageBox.warning(
                    self,
                    "无法切换",
                    "未能关闭正在运行的单人版紫苑。请先右键点击紫苑选择「退出桌宠」，再回来启动。",
                )
                return

        self._starting = True
        self._pending_shion_launch = False
        self._start_started = time.monotonic()
        self._set_message("正在启动双人桌宠…")
        if tenshi is None:
            if not self._spawn(TENSHI_SCRIPT):
                self._starting = False
                return
        if shion is None:
            if tenshi is not None:
                if not self._spawn(SHION_BRIDGE_SCRIPT):
                    self._starting = False
                    return
                self._set_message("正在启动紫苑（互动版）…")
            else:
                self._pending_shion_launch = True
        self._update_controls(
            shion is not None,
            tenshi is not None,
            legacy if shion is None else None,
        )

    def _stop_all(self) -> None:
        shion = self._peer("shion")
        tenshi = self._peer("tenshi")
        legacy = read_legacy_shion_status() if shion is None else None
        if shion is None and tenshi is None and legacy is None:
            self._set_message("当前没有正在运行的桌宠。")
            return
        ans = QMessageBox.question(
            self,
            "退出两只桌宠",
            "要让紫苑和天子都先回去休息吗？\n（控制面板会保持打开，之后可以再次启动。）",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if ans != QMessageBox.Yes:
            return
        asked = []
        if shion is not None:
            if self._send_command("shion", {"op": "quit"}):
                asked.append("紫苑")
        if tenshi is not None:
            if self._send_command("tenshi", {"op": "quit"}):
                asked.append("天子")
        if legacy is not None:
            if stop_legacy_shion(timeout=2.5):
                asked.append("单人版紫苑")
            else:
                self._set_message("未能关闭单人版紫苑，请手动退出。")
                return
        self._starting = False
        self._pending_shion_launch = False
        if asked:
            self._set_message(f"已发送退出请求：{'、'.join(asked)}。")
        else:
            self._set_message("没有可退出的在线桌宠。")

    def _open_guide(self) -> None:
        if not GUIDE_PATH.exists():
            QMessageBox.information(
                self, "使用说明书", f"还没有找到说明书：\n{GUIDE_PATH}"
            )
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(GUIDE_PATH)))

    def _on_option_toggled(self, pet_id: str, attr: str, checked: bool) -> None:
        if self._peer(pet_id) is None:
            self._refresh_configs(force=True)
            return
        self._config_grace_until = time.monotonic() + 0.45
        self._send_command(pet_id, {"op": "set_option", "attr": attr, "value": bool(checked)})
        label = dict(SHION_OPTIONS + TENSHI_OPTIONS).get(attr, attr)
        who = "紫苑" if pet_id == "shion" else "天子"
        self._set_message(f"已设置：{who} · {label} → {'开' if checked else '关'}")

    def _on_action_clicked(self, pet_id: str, name: str) -> None:
        if self._peer(pet_id) is None:
            self._set_message("桌宠未上线，动作没有发送。")
            return
        self._config_grace_until = time.monotonic() + 0.2
        self._send_command(pet_id, {"op": "action", "name": name})
        labels = dict(
            (SHION_ACTIONS if pet_id == "shion" else TENSHI_ACTIONS)
        )
        who = "紫苑" if pet_id == "shion" else "天子"
        self._set_message(f"已让{who}播放动作：{labels.get(name, name)}")

    def _on_duo_clicked(self, kind: str) -> None:
        if self._peer("shion") is None or self._peer("tenshi") is None:
            self._set_message("需要紫苑和天子都在线才能玩双人互动。")
            return
        self._send_command("tenshi", {"op": "interact", "kind": kind})
        if kind == "random":
            label = DUO_RANDOM[1]
        else:
            label = next((lbl for k, lbl, _tip in DUO_ACTIONS if k == kind), kind)
        self._set_message(f"已触发双人互动：{label}")

    def _on_pomo_clicked(self, mode: str, seconds: int) -> None:
        if self._peer("tenshi") is None:
            self._set_message("天子未上线，无法启动双人专注。")
            return
        if mode == "stop":
            self._send_command("tenshi", {"op": "pomodoro", "action": "stop"})
            self._set_message("已结束双人专注计时。")
        else:
            self._send_command(
                "tenshi",
                {"op": "pomodoro", "action": "start", "mode": mode, "seconds": seconds},
            )
            self._set_message(f"双人专注已开始：{seconds // 60} 分钟。")

    def _on_auto_interact_toggled(self, checked: bool) -> None:
        if self._peer("tenshi") is None:
            self._refresh_configs(force=True)
            return
        self._config_grace_until = time.monotonic() + 0.45
        if self._send_command(
            "tenshi",
            {"op": "set_option", "attr": "auto_interact_shion", "value": bool(checked)},
        ):
            self._set_message(
                f"天子自动照看/随机互动紫苑：{'开启' if checked else '关闭'}"
            )
        else:
            self._refresh_configs(force=True)

    # ------------------------------------------------------------------ cycle
    def _tick(self) -> None:
        if self.link is None:
            return
        self.link.poll(self._panel_snapshot)

        shion = self._peer("shion")
        tenshi = self._peer("tenshi")
        now = time.monotonic()

        if not self._starting:
            self._refresh_configs()
        else:
            self._refresh_configs()
        now_legacy = shion is None
        legacy = self._legacy_info if now_legacy else None
        if now_legacy and (now - self._legacy_checked_at > 0.8):
            self._legacy_checked_at = now
            self._legacy_info = read_legacy_shion_status()
        if not now_legacy:
            self._legacy_checked_at = 0.0
            self._legacy_info = None
        legacy = self._legacy_info if now_legacy else None

        if self._pending_shion_launch:
            if self._peer("shion") is not None:
                self._pending_shion_launch = False
            elif self._peer("tenshi") is not None or now - self._start_started > 2.5:
                self._pending_shion_launch = False
                self._spawn(SHION_BRIDGE_SCRIPT)
                self._set_message("正在启动紫苑（互动版）…")

        if self._starting:
            if shion is not None and tenshi is not None:
                self._starting = False
                self._pending_shion_launch = False
            elif now - self._start_started > 12.0:
                self._starting = False
                self._pending_shion_launch = False
                if not (shion is not None and tenshi is not None):
                    self._set_message("启动超时了，请稍后重试，或检查宠物窗口是否被安全软件拦截。")

        self._render_presence(shion, tenshi, legacy)
        self._update_controls(shion is not None, tenshi is not None, legacy)

        shion_online = shion is not None
        tenshi_online = tenshi is not None
        cur = (shion_online, tenshi_online, legacy is not None)
        if cur != self._last_presence:
            self._last_presence = cur
            if self._starting:
                if shion_online and tenshi_online:
                    self._set_message("双宠已连线，可以开始互动了。")
            elif shion_online and tenshi_online:
                self._set_message("双宠已连线，可以开始互动了。")
            elif legacy is not None:
                self._set_message(
                    "检测到单人版紫苑正在运行；要双人互动请点击「启动双人桌宠」。"
                )
            elif shion_online or tenshi_online:
                self._set_message("已有一只桌宠在线，点击「启动双人桌宠」补齐另一只。")
            else:
                self._set_message("双宠未运行。点击「启动双人桌宠」一起唤醒她们。")

    def closeEvent(self, event) -> None:
        if getattr(self, "link", None) is not None:
            self.link.close()
        super().closeEvent(event)


def main() -> int:
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setApplicationName("双人桌宠控制面板")
    app.setFont(QFont("Microsoft YaHei UI", 10))

    CONFIG_ROOT.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(PANEL_LOCK_PATH))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        QMessageBox.information(
            None, "双人桌宠控制面板", "控制面板已经在运行啦，快去看看任务栏或窗口列表。"
        )
        return 0

    panel = PetControlPanel()
    panel.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
