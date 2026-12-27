#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Yorigami Shion (依神紫苑) 60/100 FPS Work-Companion Interactive Desktop Pet."""

from __future__ import annotations

import datetime
import json
import math
import os
import random
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

# Force XWayland on GNOME Wayland so frameless transparent windows can move
# globally across screens, stay on top, and query cursor positions reliably.
if (
    os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland"
    and "QT_QPA_PLATFORM" not in os.environ
):
    os.environ["QT_QPA_PLATFORM"] = "xcb"

from PyQt5.QtCore import QLockFile, QPoint, QPointF, QRectF, Qt, QTimer
from PyQt5.QtGui import (
    QColor,
    QFont,
    QFontMetricsF,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)
from PyQt5.QtWidgets import (
    QAction,
    QActionGroup,
    QApplication,
    QMenu,
    QSystemTrayIcon,
    QWidget,
)

APP_DIR = Path(__file__).resolve().parent
FRAMES_DIR = APP_DIR / "assets" / "frames"
ICON_PATH = APP_DIR / "assets" / "icon.png"
CONFIG_PATH = Path.home() / ".config" / "shion_pet" / "state.json"
LOCK_PATH = Path.home() / ".config" / "shion_pet" / "shion_pet.lock"

FRAME_NAMES = [
    "idle_1",
    "idle_2",
    "walk_1",
    "walk_2",
    "drag_1",
    "drag_2",
    "sleep_1",
    "sleep_2",
    "happy_1",
    "happy_2",
    "cry_1",
    "cry_2",
    "sit_beg",
    "dizzy",
    "wave",
    "eat",
    "tea",
    "cheer",
    "watch_1",
    "watch_2",
    "peek_edge",
]

LINES = {
    "startup": [
        "那个…早安呀，今天也一起加油吧！",
        "打扰啦，紫苑来陪你干活咯~",
        "呼哇…今天桌面也很暖和呢。",
    ],
    "greet": [
        "那个…你好呀。",
        "一直在陪着你哦！",
        "喵喵说今天可能会有小幸运…吧？",
        "累了的话随时戳我歇一会儿~",
    ],
    "pat": [
        "唔…摸头的话，会不好意思啦…",
        "好暖和…谢谢你。",
        "嘿嘿，感觉不幸都变少了一点！",
        "再多摸一会儿也可以哦…",
    ],
    "eat": [
        "唔姆唔姆…海苔饭团好好吃！",
        "吃饱了好幸福，干劲回来了！",
        "谢谢投喂！感觉能多陪你看好久代码~",
    ],
    "tea": [
        "呼…热茶好暖手，你也喝口水吧？",
        "歇五分钟吧，肩颈不要太累啦。",
        "慢慢来没关系的，紫苑陪你喝茶~",
    ],
    "cheer": [
        "加油加油！你一定没问题的！",
        "哇…冲鸭！紫苑在下面给你打气！",
        "好厉害呀！继续保持这个节奏~",
    ],
    "watch": [
        "唔…你在忙什么呀？看起来好厉害。",
        "紫苑就乖乖坐在这里看你干活咯。",
        "（托腮）敲键盘的节奏听起来好安心…",
    ],
    "peek": [
        "（偷偷探头）在忙吗…？",
        "嘘…我就偷看一眼，不打扰你。",
        "呼哇，被发现了吗…",
    ],
    "beg": [
        "那个…能不能…施舍一点点硬币呀…",
        "碗里还是空空的…",
        "（摇碗）叮铃…啊，没声音。",
    ],
    "coin_ok": [
        "哇！！真的接住了！谢谢你！",
        "闪闪发亮的硬币！我要好好保管！",
        "好耶！今天不是倒霉日！",
    ],
    "coin_curse": [
        "呜哇…又从破碗洞里漏掉了…",
        "果然是穷神体质吗…明明抓住了…",
        "呜…硬币自己长腿跑掉了…",
    ],
    "poke_cry": [
        "呜呜别戳啦…本来就够倒霉了…",
        "呜…不要欺负贫穷神嘛…",
        "眼泪止不住了啦…",
    ],
    "drag": [
        "哇啊！别拎衣领，会掉下去的！",
        "碗、我的碗要撒了——！",
        "放我下来嘛…呜哇！",
    ],
    "dizzy": [
        "呜…天旋地转的…",
        "星星在转…别晃啦…",
        "脑袋晕乎乎的，变成蚊香眼了…",
    ],
    "sleep": [
        "呼…有点困了，抱着猫眯一会儿…",
        "晚安…希望梦里能捡到五百円…",
    ],
    "wake": [
        "唔嗯…我刚睡着了吗？",
        "啊…继续陪你工作！",
    ],
    "focus_start": [
        "专注模式开始！紫苑会乖乖守在旁边。",
        "好！这段时间不乱跑，静静看你冲刺~",
    ],
    "focus_mid": [
        "专注进行中，腰背稍微挺直一点哦~",
        "稳稳推进中，紫苑一直在陪着你。",
    ],
    "focus_done": [
        "专注完成啦！好棒！快站起来伸个懒腰吧~",
        "叮！时间到！奖励一枚热茶和硬币！",
    ],
    "cpu_busy": [
        "哇…电脑呼呼响了，在跑大任务吗？加油！",
        "CPU 忙起来啦！紫苑举小拳头给你打气！",
    ],
    "break_remind": [
        "已经连续忙了快 50 分钟啦…喝口水休息一下？",
        "眼睛累了吧？看看远处、喝杯热茶吧~",
    ],
    "idle_chat": [
        "今天好像也没捡到硬币呢…",
        "妹妹又跑去哪里挥霍了呀…",
        "鼠标箭头晃来晃去的，像只小蝴蝶。",
        "只要待在你这里就很安心。",
    ],
}

FORTUNES = [
    ("大吉", "难得的大好运！连破碗里都好像闪闪发光！", "cheer", 2, 12),
    ("中吉", "今天挺顺利的哦，适合写代码或者摸个鱼~", "happy", 1, 8),
    ("小吉", "平平稳稳就是最好的运气，喝口热茶吧。", "tea", 1, 5),
    ("末吉", "不好不坏…把钱包稍微捂紧一点点就好。", "watch", 0, 2),
    ("凶", "呜…好像有一点点穷神体质传染过去了…", "cry", 0, -4),
    ("大凶", "快、快保护好钱包！今天请别乱抽卡！", "dizzy", 0, -6),
]

CODE_EXTS = {".py", ".cpp", ".cc", ".c", ".h", ".hpp", ".rs", ".js", ".ts", ".tsx", ".go", ".sh", ".json", ".yaml", ".yml", ".toml"}
IMG_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp"}
DOC_EXTS = {".md", ".txt", ".pdf", ".doc", ".docx", ".csv"}


@dataclass
class Particle:
    kind: str  # heart, star, zzz, tear, wisp, crumb, sparkle, drop, rain, steam, confetti
    x: float
    y: float
    vx: float
    vy: float
    life: float
    max_life: float
    size: float
    angle: float = 0.0
    v_angle: float = 0.0
    color: Tuple[int, int, int] = (255, 120, 160)
    text: str = ""


class CpuMonitor:
    """Lightweight privacy-safe Linux /proc/stat CPU utilization reader."""

    def __init__(self) -> None:
        self.prev_total = 0
        self.prev_idle = 0
        self.last_pct = 0.0
        self._sample()

    def _sample(self) -> Optional[Tuple[int, int]]:
        try:
            with open("/proc/stat", "r", encoding="utf-8") as f:
                parts = f.readline().split()
            if parts[0] != "cpu":
                return None
            vals = [int(x) for x in parts[1:]]
            idle = vals[3] + (vals[4] if len(vals) > 4 else 0)
            total = sum(vals)
            return total, idle
        except Exception:
            return None

    def read_percent(self) -> float:
        s = self._sample()
        if s is None:
            return self.last_pct
        total, idle = s
        dt = total - self.prev_total
        di = idle - self.prev_idle
        self.prev_total, self.prev_idle = total, idle
        if dt > 0:
            self.last_pct = max(0.0, min(100.0, 100.0 * (1.0 - di / dt)))
        return self.last_pct


from pet_flight import FlightMixin, MOTION

class ShionPet(FlightMixin, QWidget):
    """Frameless transparent animated Yorigami Shion work-companion desktop pet."""

    def __init__(self, smoke_render: bool = False):
        super().__init__()
        self.smoke_render = smoke_render

        # Persisted settings & stats
        self.cfg = self._load_config()
        self._init_flight(False)
        self.mood: float = float(self.cfg.get("mood", 85.0))
        self.hunger: float = float(self.cfg.get("hunger", 80.0))
        self.coins: int = int(self.cfg.get("coins", 3))
        self.sprite_size: int = int(self.cfg.get("sprite_size", 220))
        self.target_fps: int = int(self.cfg.get("target_fps", 60))
        self.auto_walk: bool = bool(self.cfg.get("auto_walk", True))
        self.auto_act: bool = bool(self.cfg.get("auto_act", True))
        self.show_bubbles: bool = bool(self.cfg.get("show_bubbles", True))
        self.on_top: bool = bool(self.cfg.get("on_top", True))
        self.watch_mode: bool = bool(self.cfg.get("watch_mode", True))
        self.follow_cursor: bool = bool(self.cfg.get("follow_cursor", False))
        self.work_glasses: bool = bool(self.cfg.get("work_glasses", False))
        self.preferred_screen: int = int(self.cfg.get("screen", 0))

        # Screen workarea cache (avoid spawning xprop at 60 FPS)
        self._wa_cache: Optional[QRectF] = None
        self._wa_cache_ts: float = 0.0

        # Canvas padding
        self.pad_x = 0
        self.pad_top = 0
        self.pad_bottom = 0
        self.win_w = 0
        self.win_h = 0
        self.sprite_ground_offset = 0.0
        self._update_metrics()

        # Sprites
        self.raw_pixmaps: Dict[str, QPixmap] = {}
        self.cache_left: Dict[str, QPixmap] = {}
        self.cache_right: Dict[str, QPixmap] = {}
        self._load_sprites()
        self._rebuild_scaled_cache()

        # Window setup
        if sys.platform == "darwin":
            self.setAttribute(Qt.WA_MacAlwaysShowToolWindow, True)
        self._apply_window_flags(initial=True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WA_Hover, True)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAcceptDrops(True)
        self.resize(self.win_w, self.win_h)

        # Position & physics
        self.active_screen_idx = self._clamp_screen_idx(self.preferred_screen)
        self.pos_x = 0.0
        self.pos_y = 0.0
        self.vx = 0.0
        self.vy = 0.0
        self.facing_right = False
        self.place_on_screen(self.active_screen_idx, reset_bottom_right=True)

        # Animation / state machine
        self.state = "idle"
        self.state_time = 0.0
        self.state_duration = 0.0
        self.global_time = 0.0
        self.idle_since_interact = 0.0
        self.next_auto_action = random.uniform(4.5, 9.0)
        self.next_wisp_time = random.uniform(0.8, 2.0)

        # Blink timers
        self.is_blinking = False
        self.blink_stage = 0
        self.blink_timer = random.uniform(1.8, 3.8)

        # Secondary physics
        self.angle_deg = 0.0
        self.v_angle = 0.0
        self.squash_x = 1.0
        self.squash_y = 1.0
        self.v_squash = 0.0
        self.bob_y = 0.0
        self.hover_look = 0.0
        self.walk_phase = 0.0
        self.walk_dir = -1.0

        self._focus_after_menu = False

        # Peek edge state
        self.peek_side = "right"  # "left" or "right"
        self.peek_saved_x = self.pos_x
        self.peek_saved_y = self.pos_y
        self.peek_progress = 0.0

        # Pomodoro & Work-watching state
        self.pomo_mode: Optional[str] = None  # "focus" | "break" | None
        self.pomo_remaining = 0.0
        self.pomo_total = 0.0
        self.pomo_mid_said = False
        self.cpu_mon = CpuMonitor()
        self.cpu_sample_timer = 0.0
        self.cpu_high_streak = 0
        self.cpu_cheer_cooldown = 0.0
        self.last_cursor_pos = QPoint()
        self.active_work_seconds = 0.0
        self.idle_cursor_seconds = 0.0
        self.break_remind_cooldown = 0.0
        self.greeted_slots: set = set()
        self.cursor_poll_timer = 0.0

        # Effects & mini-games
        self.particles: List[Particle] = []
        self.bubble_text = ""
        self.bubble_life = 0.0
        self.bubble_max = 3.2
        self.coin_anim: Optional[dict] = None
        self.raincloud_life = 0.0
        self.dizzy_stars_life = 0.0

        # Mouse tracking
        self.dragging = False
        self.drag_moved = False
        self.drag_start_global = QPoint()
        self.drag_offset = QPointF()
        self.drag_prev_gx = 0.0
        self.drag_prev_t = 0.0
        self.drag_vx = 0.0
        self.drag_vy = 0.0
        self.shake_flips: List[float] = []
        self.last_drag_sign = 0
        self.click_times: List[float] = []
        self.pat_prev_x: Optional[float] = None
        self.pat_last_sign = 0
        self.pat_flips: List[float] = []
        self.pat_cooldown = 0.0
        self.last_click_release_time = 0.0

        # System tray
        self.tray: Optional[QSystemTrayIcon] = None
        if not self.smoke_render:
            self._setup_tray()

        # Startup greeting (time-of-day aware!)
        self._trigger_wave(self._time_greeting(), duration=3.0)

        # High-FPS tick loop
        self.last_tick = time.perf_counter()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self._tick)
        self._apply_fps()

        self.save_timer = QTimer(self)
        self.save_timer.timeout.connect(self._save_and_decay)
        if not self.smoke_render:
            self.save_timer.start(25000)
            self.timer.start()

    # ------------------------------------------------------------------ setup
    def _time_greeting(self) -> str:
        hr = datetime.datetime.now().hour
        if 5 <= hr < 11:
            return "早安呀！今天也一起加油吧~"
        if 11 <= hr < 14:
            return "中午好！等下记得好好吃饭哦。"
        if 14 <= hr < 18:
            return "下午好！紫苑来陪你干活咯~"
        if 18 <= hr < 23:
            return "晚上好，辛苦啦！陪你收尾~"
        return "夜深了哦…注意别熬太晚啦。"

    def _load_config(self) -> dict:
        try:
            if CONFIG_PATH.exists():
                return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
        return {}

    def _save_config(self) -> None:
        if self.smoke_render:
            return
        try:
            CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
            data = {
                "mood": round(self.mood, 1),
                "hunger": round(self.hunger, 1),
                "coins": self.coins,
                "sprite_size": self.sprite_size,
                "target_fps": self.target_fps,
                "auto_walk": self.auto_walk,
                "flight_enabled": self.flight_enabled,
                "auto_act": self.auto_act,
                "show_bubbles": self.show_bubbles,
                "on_top": self.on_top,
                "watch_mode": self.watch_mode,
                "follow_cursor": self.follow_cursor,
                "work_glasses": self.work_glasses,
                "wasd_control": self.wasd_control,
                "screen": self.active_screen_idx,
            }
            CONFIG_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def _save_and_decay(self) -> None:
        self.hunger = max(10.0, self.hunger - 0.5)
        self.mood = max(15.0, self.mood - (0.45 if self.hunger < 30 else 0.12))
        self._save_config()

    def _update_metrics(self) -> None:
        s = self.sprite_size
        self.pad_x = max(78, int(round(s * 0.46)))
        self.pad_top = max(124, int(round(s * 0.58)))
        # Keep bottom padding minimal so feet sit flush on the screen bottom edge
        # without Mutter pushing the window upward!
        self.pad_bottom = 4
        self.win_w = s + self.pad_x * 2
        self.win_h = s + self.pad_top + self.pad_bottom
        self.sprite_ground_offset = float(self.win_h - 4)

    def _load_sprites(self) -> None:
        for name in (*FRAME_NAMES, "ride", "ride_blink"):
            p = FRAMES_DIR / f"shion_{name}.png"
            pm = QPixmap(str(p))
            if pm.isNull():
                raise FileNotFoundError(f"Missing sprite frame: {p}")
            self.raw_pixmaps[name] = pm

    def _rebuild_scaled_cache(self) -> None:
        s = self.sprite_size
        self.cache_left.clear()
        self.cache_right.clear()
        for name, pm in self.raw_pixmaps.items():
            scaled = pm.scaled(s, s, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.cache_left[name] = scaled
            img = scaled.toImage().mirrored(True, False)
            self.cache_right[name] = QPixmap.fromImage(img)

    def _apply_window_flags(self, initial: bool = False) -> None:
        flags = Qt.FramelessWindowHint | Qt.Tool
        if self.on_top:
            flags |= Qt.WindowStaysOnTopHint
        was_visible = self.isVisible()
        self.setWindowFlags(flags)
        if not initial and was_visible:
            self.show()

    def _apply_fps(self) -> None:
        interval = max(8, int(round(1000.0 / max(15, self.target_fps))))
        self.timer.setInterval(interval)

    def _setup_tray(self) -> None:
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        icon = QIcon(str(ICON_PATH)) if ICON_PATH.exists() else QIcon()
        tray = QSystemTrayIcon(icon, self)
        tray.setToolTip("依神紫苑 桌宠 · 工作陪护版")
        tray.activated.connect(self._on_tray_activated)
        menu = QMenu()
        menu.addAction("唤出紫苑").triggered.connect(self._summon)
        menu.addSeparator()
        for label, fn in [
            ("开始番茄专注 25 分钟", lambda: self.start_pomodoro("focus", 25 * 60)),
            ("认真陪我工作", self.do_watch),
            ("边缘探头偷看", lambda: self.do_peek()),
            ("捧热茶歇会儿", self.do_tea),
            ("摸摸头", self.do_headpat),
            ("投喂饭团", self.do_feed),
            ("扔枚硬币", self.do_coin_toss),
            ("今日运势抽签", self.do_fortune),
            ("哄睡觉 / 唤醒", self.toggle_sleep),
        ]:
            menu.addAction(label).triggered.connect(fn)
        menu.addSeparator()
        menu.addAction("退出桌宠").triggered.connect(self._quit_app)
        tray.setContextMenu(menu)
        tray.show()
        self.tray = tray

    def _on_tray_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self._summon()

    def _summon(self) -> None:
        self.show()
        self.raise_()
        if self.state == "peek_edge":
            self._exit_peek()
        self.place_on_screen(self.active_screen_idx, reset_bottom_right=True)
        self._trigger_wave("我在这里哦~", duration=2.2)

    # ------------------------------------------------------------ screen math
    def _clamp_screen_idx(self, idx: int) -> int:
        screens = QApplication.screens()
        if not screens:
            return 0
        return max(0, min(len(screens) - 1, idx))

    def _read_x11_workarea(self) -> Optional[QRectF]:
        """Read _NET_WORKAREA on Linux X11/XWayland (cached 5s) so Dock margins are respected."""
        if not sys.platform.startswith("linux"):
            return None
        now = time.monotonic()
        if self._wa_cache_ts > 0.0 and (now - self._wa_cache_ts) < 5.0:
            return self._wa_cache
        self._wa_cache_ts = now
        try:
            import re
            import subprocess
            out = subprocess.check_output(
                ["xprop", "-root", "_NET_WORKAREA"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=0.5,
            )
            m = re.search(r"=\s*(\d+),\s*(\d+),\s*(\d+),\s*(\d+)", out)
            if m:
                x, y, w, h = (int(m.group(k)) for k in range(1, 5))
                self._wa_cache = QRectF(x, y, w, h)
                return self._wa_cache
        except Exception:
            pass
        return self._wa_cache

    def _screen_avail(self, idx: Optional[int] = None) -> QRectF:
        screens = QApplication.screens()
        if not screens:
            return QRectF(0, 0, 1920, 1080)
        i = self.active_screen_idx if idx is None else self._clamp_screen_idx(idx)
        g = screens[i].availableGeometry()
        rect = QRectF(g.x(), g.y(), g.width(), g.height())
        wa = self._read_x11_workarea()
        if wa is not None:
            inter = rect.intersected(wa)
            if inter.width() > 200 and inter.height() > 200:
                return inter
        return rect

    def _detect_screen_for_center(self, cx: float, cy: float) -> int:
        screens = QApplication.screens()
        for i, sc in enumerate(screens):
            if sc.geometry().contains(int(cx), int(cy)):
                return i
        return self.active_screen_idx

    def _floor_pos_y(self, screen_idx: Optional[int] = None) -> float:
        avail = self._screen_avail(screen_idx)
        # Keep the entire window inside avail so Mutter never clamps it upward
        return avail.top() + avail.height() - self.win_h

    def _min_pos_x(self, screen_idx: Optional[int] = None) -> float:
        avail = self._screen_avail(screen_idx)
        return avail.left()

    def _max_pos_x(self, screen_idx: Optional[int] = None) -> float:
        avail = self._screen_avail(screen_idx)
        return avail.left() + avail.width() - self.win_w

    def place_on_screen(self, idx: int, reset_bottom_right: bool = False) -> None:
        if getattr(self, "state", "") in (*MOTION, "peek_edge"):
            self._leave_ride()
            self.wasd_keys.clear()
            self._set_state("manual" if self.wasd_control else "idle")
        self.active_screen_idx = self._clamp_screen_idx(idx)
        if reset_bottom_right:
            self.pos_x = self._max_pos_x(self.active_screen_idx)
        else:
            self.pos_x = max(
                self._min_pos_x(self.active_screen_idx),
                min(self._max_pos_x(self.active_screen_idx), self.pos_x),
            )
        self.pos_y = self._floor_pos_y(self.active_screen_idx)
        self.vx = 0.0
        self.vy = 0.0
        self.move(int(round(self.pos_x)), int(round(self.pos_y)))

    # ------------------------------------------------------- state transitions
    def _set_state(self, state: str, duration: float = 0.0) -> None:
        self._before_state(state)
        self.state = state
        self.state_time = 0.0
        self.state_duration = duration

    def say(self, text: str, duration: float = 3.2) -> None:
        if not self.show_bubbles:
            return
        self.bubble_text = text
        self.bubble_max = max(1.5, duration)
        self.bubble_life = self.bubble_max

    def _exit_peek(self) -> None:
        if self.state != "peek_edge":
            return
        self.pos_x = max(self._min_pos_x(), min(self._max_pos_x(), self.peek_saved_x))
        self.pos_y = self._floor_pos_y(self.active_screen_idx)
        self.move(int(round(self.pos_x)), int(round(self.pos_y)))

    def _trigger_wave(self, line: Optional[str] = None, duration: float = 2.2) -> None:
        self._exit_peek()
        self._set_state("wave", duration)
        self.vx = 0.0
        self.v_squash = -3.8
        self.say(line or random.choice(LINES["greet"]), duration=max(2.6, duration))
        self._spawn_sparkles(count=5, color=(120, 225, 255))

    def do_headpat(self) -> None:
        self._exit_peek()
        self.idle_since_interact = 0.0
        self.mood = min(100.0, self.mood + 9.0)
        self._set_state("happy", 2.8)
        self.vx = 0.0
        self.v_squash = -4.2
        self.say(random.choice(LINES["pat"]), duration=3.0)
        self._spawn_hearts(6)

    def do_feed(self) -> None:
        self._exit_peek()
        self.idle_since_interact = 0.0
        self.hunger = min(100.0, self.hunger + 24.0)
        self.mood = min(100.0, self.mood + 6.0)
        self._set_state("eat", 3.4)
        self.vx = 0.0
        self.say(random.choice(LINES["eat"]), duration=3.0)
        self._save_config()

    def do_tea(self, line: Optional[str] = None, duration: float = 6.0) -> None:
        self._exit_peek()
        self.idle_since_interact = 0.0
        self.mood = min(100.0, self.mood + 5.0)
        self._set_state("tea", duration)
        self.vx = 0.0
        self.say(line or random.choice(LINES["tea"]), duration=3.6)

    def do_cheer(self, line: Optional[str] = None, duration: float = 3.5) -> None:
        self._exit_peek()
        self.idle_since_interact = 0.0
        self._set_state("cheer", duration)
        self.vx = 0.0
        self.v_squash = -4.5
        self.say(line or random.choice(LINES["cheer"]), duration=3.2)
        self._spawn_confetti(16)

    def do_watch(self, line: Optional[str] = None, duration: float = 18.0) -> None:
        self._exit_peek()
        self.idle_since_interact = 0.0
        self._set_state("watch", duration)
        self.vx = 0.0
        self.v_squash = 2.0
        self.say(line or random.choice(LINES["watch"]), duration=3.2)

    def do_peek(self, side: Optional[str] = None, duration: float = 10.0) -> None:
        self.idle_since_interact = 0.0
        if self.state != "peek_edge":
            self.peek_saved_x = self.pos_x
            self.peek_saved_y = self.pos_y
        self.peek_side = side or random.choice(["left", "right"])
        self.peek_progress = 0.0
        self.vx = 0.0
        self.vy = 0.0
        self.angle_deg = 0.0
        self.v_angle = 0.0
        avail = self._screen_avail(self.active_screen_idx)
        # Keep the window strictly INSIDE workarea so Mutter/XWayland never pushes it off-edge;
        # the sprite itself is drawn flush against the window's left or right edge in _render_onto!
        if self.peek_side == "right":
            self.facing_right = False
            self.pos_x = avail.left() + avail.width() - self.win_w
        else:
            self.facing_right = True
            self.pos_x = avail.left()
        # Hang around mid-lower screen height so she doesn't sit on taskbar
        self.pos_y = max(
            avail.top(),
            min(
                avail.top() + avail.height() - self.win_h,
                avail.top() + avail.height() * random.uniform(0.36, 0.56) - self.pad_top,
            ),
        )
        self.move(int(round(self.pos_x)), int(round(self.pos_y)))
        self._set_state("peek_edge", duration)
        self.say(random.choice(LINES["peek"]), duration=3.2)

    def do_beg(self) -> None:
        self._exit_peek()
        self.idle_since_interact = 0.0
        self._set_state("sit_beg", 12.0)
        self.vx = 0.0
        self.v_squash = 2.6
        self.say(random.choice(LINES["beg"]), duration=3.5)
        self._spawn_sparkles(count=4, color=(255, 220, 120))

    def do_coin_toss(self) -> None:
        self._exit_peek()
        self.idle_since_interact = 0.0
        cursed = random.random() < 0.30
        if self.state == "sleep":
            self._set_state("sit_beg", 1.2)
        self.coin_anim = {"t": 0.0, "dur": 0.85, "cursed": cursed, "resolved": False}
        self.say("咦…那、那是硬币吗？", duration=1.5)

    def do_fortune(self) -> None:
        self._exit_peek()
        self.idle_since_interact = 0.0
        rank, msg, st, coin_delta, mood_delta = random.choice(FORTUNES)
        self.coins = max(0, self.coins + coin_delta)
        self.mood = max(5.0, min(100.0, self.mood + mood_delta))
        self._save_config()
        full = f"【{rank}】{msg}" + (f" (硬币 +{coin_delta})" if coin_delta > 0 else "")
        if st == "cheer":
            self.do_cheer(full, duration=3.6)
        elif st == "happy":
            self._set_state("happy", 3.2)
            self._spawn_hearts(5)
            self.say(full, duration=4.2)
        elif st == "tea":
            self.do_tea(full, duration=4.8)
        elif st == "watch":
            self.do_watch(full, duration=5.0)
        elif st == "cry":
            self._set_state("cry", 3.4)
            self.raincloud_life = 3.6
            self.say(full, duration=4.2)
        else:
            self.do_dizzy(duration=3.2)
            self.say(full, duration=4.2)

    def do_tease_cry(self) -> None:
        self._exit_peek()
        self.idle_since_interact = 0.0
        self.mood = max(5.0, self.mood - 6.0)
        self._set_state("cry", 3.6)
        self.vx = 0.0
        self.raincloud_life = 3.8
        self.say(random.choice(LINES["poke_cry"]), duration=3.4)

    def do_dizzy(self, duration: float = 3.2) -> None:
        self._exit_peek()
        self._set_state("dizzy", duration)
        self.dizzy_stars_life = duration
        self.vx = 0.0
        self.v_squash = 4.0
        self.say(random.choice(LINES["dizzy"]), duration=2.8)

    def do_start_walk(self, direction: Optional[float] = None) -> None:
        self._exit_peek()
        if direction is None:
            avail = self._screen_avail()
            cx = self.pos_x + self.win_w * 0.5
            if cx < avail.left() + 260:
                direction = 1.0
            elif cx > avail.right() - 260:
                direction = -1.0
            else:
                direction = random.choice([-1.0, 1.0])
        self.walk_dir = direction
        self.facing_right = direction > 0
        self.walk_phase = 0.0
        self._set_state("walk", random.uniform(3.5, 8.0))

    def toggle_sleep(self) -> None:
        self._exit_peek()
        self.idle_since_interact = 0.0
        if self.state == "sleep":
            self._trigger_wave(random.choice(LINES["wake"]), duration=2.0)
        else:
            self._set_state("sleep", 0.0)
            self.vx = 0.0
            self.say(random.choice(LINES["sleep"]), duration=3.4)

    def start_pomodoro(self, mode: str, seconds: float) -> None:
        self._exit_peek()
        self.pomo_mode = mode
        self.pomo_total = seconds
        self.pomo_remaining = seconds
        self.pomo_mid_said = False
        if mode == "focus":
            self.do_watch(random.choice(LINES["focus_start"]), duration=0.0)
        else:
            self.do_tea("休息时间到！端杯热茶伸个懒腰吧~", duration=0.0)

    def stop_pomodoro(self) -> None:
        if self.pomo_mode is not None:
            self.pomo_mode = None
            self.pomo_remaining = 0.0
            self._trigger_wave("好的，专注计时已结束~", duration=2.2)

    # -------------------------------------------------------------- particles
    def _sprite_center(self) -> Tuple[float, float]:
        return self.win_w * 0.5, self.pad_top + self.sprite_size * 0.52 + self.bob_y

    def _spawn_hearts(self, count: int = 5) -> None:
        cx, cy = self._sprite_center()
        for _ in range(count):
            self.particles.append(
                Particle(
                    kind="heart",
                    x=cx + random.uniform(-self.sprite_size * 0.28, self.sprite_size * 0.28),
                    y=cy - self.sprite_size * random.uniform(0.22, 0.42),
                    vx=random.uniform(-22, 22),
                    vy=random.uniform(-58, -32),
                    life=0.0,
                    max_life=random.uniform(1.0, 1.65),
                    size=random.uniform(10, 16),
                    color=random.choice([(255, 110, 155), (255, 145, 180), (255, 85, 130)]),
                )
            )

    def _spawn_sparkles(self, count: int = 6, color=(255, 220, 90)) -> None:
        cx, cy = self._sprite_center()
        for _ in range(count):
            ang = random.uniform(0, math.tau)
            spd = random.uniform(22, 62)
            self.particles.append(
                Particle(
                    kind="sparkle",
                    x=cx + random.uniform(-self.sprite_size * 0.22, self.sprite_size * 0.22),
                    y=cy + random.uniform(-self.sprite_size * 0.22, self.sprite_size * 0.14),
                    vx=math.cos(ang) * spd,
                    vy=math.sin(ang) * spd - 20,
                    life=0.0,
                    max_life=random.uniform(0.55, 0.95),
                    size=random.uniform(6, 11),
                    color=color,
                )
            )

    def _spawn_confetti(self, count: int = 16) -> None:
        cx = self.win_w * 0.5
        cy = self.pad_top + self.sprite_size * 0.22
        palette = [
            (255, 108, 148),
            (255, 212, 72),
            (92, 215, 245),
            (152, 224, 132),
            (196, 150, 255),
        ]
        for _ in range(count):
            ang = random.uniform(-math.pi * 0.9, -math.pi * 0.1)
            spd = random.uniform(65, 155)
            self.particles.append(
                Particle(
                    kind="confetti",
                    x=cx + random.uniform(-18, 18),
                    y=cy + random.uniform(-10, 10),
                    vx=math.cos(ang) * spd,
                    vy=math.sin(ang) * spd - 20,
                    life=0.0,
                    max_life=random.uniform(1.0, 1.7),
                    size=random.uniform(6, 9),
                    angle=random.uniform(0, 360),
                    v_angle=random.uniform(-240, 240),
                    color=random.choice(palette),
                )
            )

    def _spawn_steam(self) -> None:
        side = 1.0 if self.facing_right else -1.0
        cx = self.win_w * 0.5 - side * self.sprite_size * 0.04
        cy = self.pad_top + self.sprite_size * 0.48
        self.particles.append(
            Particle(
                kind="steam",
                x=cx + random.uniform(-6, 6),
                y=cy,
                vx=random.uniform(-8, 8),
                vy=random.uniform(-34, -22),
                life=0.0,
                max_life=random.uniform(1.2, 1.7),
                size=random.uniform(6, 11),
                color=(255, 255, 255),
            )
        )

    def _spawn_zzz(self) -> None:
        cx = self.win_w * 0.5 + self.sprite_size * 0.26
        cy = self.pad_top + self.sprite_size * 0.24
        self.particles.append(
            Particle(
                kind="zzz",
                x=cx + random.uniform(-6, 8),
                y=cy,
                vx=random.uniform(10, 20),
                vy=random.uniform(-34, -22),
                life=0.0,
                max_life=random.uniform(1.8, 2.4),
                size=random.uniform(13, 19),
                color=(120, 185, 255),
                text=random.choice(["z", "Z"]),
            )
        )

    def _spawn_tear(self) -> None:
        cx = self.win_w * 0.5
        cy = self.pad_top + self.sprite_size * 0.36
        side = random.choice([-1.0, 1.0])
        self.particles.append(
            Particle(
                kind="tear",
                x=cx + side * self.sprite_size * 0.14,
                y=cy,
                vx=side * random.uniform(18, 42),
                vy=random.uniform(-25, -5),
                life=0.0,
                max_life=random.uniform(0.6, 0.95),
                size=random.uniform(5, 8),
                color=(130, 205, 255),
            )
        )

    def _spawn_dust(self, count: int = 5) -> None:
        cx = self.win_w * 0.5
        by = self.sprite_ground_offset - 4
        for _ in range(count):
            side = random.choice([-1.0, 1.0])
            self.particles.append(
                Particle(
                    kind="drop",
                    x=cx + side * random.uniform(8, 28),
                    y=by + random.uniform(-4, 2),
                    vx=side * random.uniform(35, 85),
                    vy=random.uniform(-40, -10),
                    life=0.0,
                    max_life=random.uniform(0.35, 0.55),
                    size=random.uniform(4, 7),
                    color=(215, 224, 238),
                )
            )

    def _spawn_wisp(self) -> None:
        cx = self.win_w * 0.5
        side = random.choice([-1.0, 1.0])
        self.particles.append(
            Particle(
                kind="wisp",
                x=cx + side * self.sprite_size * random.uniform(0.24, 0.34),
                y=self.pad_top + self.sprite_size * random.uniform(0.68, 0.80),
                vx=random.uniform(-10, 10),
                vy=random.uniform(-28, -15),
                life=0.0,
                max_life=random.uniform(1.1, 1.8),
                size=random.uniform(5, 9),
                color=(75, 215, 250),
            )
        )

    def _spawn_crumb(self) -> None:
        side = 1.0 if self.facing_right else -1.0
        cx = self.win_w * 0.5 - side * self.sprite_size * 0.05
        cy = self.pad_top + self.sprite_size * 0.44
        self.particles.append(
            Particle(
                kind="crumb",
                x=cx + random.uniform(-8, 8),
                y=cy,
                vx=random.uniform(-48, 48),
                vy=random.uniform(-55, -20),
                life=0.0,
                max_life=random.uniform(0.45, 0.72),
                size=random.uniform(3.2, 5.2),
                color=random.choice([(255, 250, 240), (242, 232, 215), (48, 62, 52)]),
            )
        )

    # ------------------------------------------------------------ work watch
    def _update_work_companion(self, dt: float) -> None:
        # 1. Pomodoro countdown
        if self.pomo_mode is not None:
            self.pomo_remaining -= dt
            if (
                self.pomo_mode == "focus"
                and not self.pomo_mid_said
                and self.pomo_total >= 600
                and self.pomo_remaining <= self.pomo_total * 0.5
            ):
                self.pomo_mid_said = True
                self.say(random.choice(LINES["focus_mid"]), duration=3.5)
            if self.pomo_remaining <= 0:
                finished = self.pomo_mode
                self.pomo_mode = None
                self.pomo_remaining = 0.0
                if finished == "focus":
                    self.coins += 2
                    self.mood = min(100.0, self.mood + 15.0)
                    self._save_config()
                    self.do_cheer(random.choice(LINES["focus_done"]), duration=4.2)
                    QTimer.singleShot(4400, lambda: self._maybe_auto_break_tea())
                else:
                    self._trigger_wave("休息好啦，继续元气满满地干活吧~", duration=3.0)

        if not self.watch_mode or self.smoke_render or self.wasd_control or self.state in MOTION:
            return

        # 2. CPU load monitor (every 3.5s, pure /proc/stat read)
        self.cpu_cheer_cooldown = max(0.0, self.cpu_cheer_cooldown - dt)
        self.cpu_sample_timer += dt
        if self.cpu_sample_timer >= 3.5:
            self.cpu_sample_timer = 0.0
            pct = self.cpu_mon.read_percent()
            if pct >= 65.0:
                self.cpu_high_streak += 1
            else:
                self.cpu_high_streak = 0
            if (
                self.cpu_high_streak >= 2
                and self.cpu_cheer_cooldown <= 0
                and self.state in ("idle", "watch", "walk")
                and self.pomo_mode is None
            ):
                self.cpu_cheer_cooldown = 180.0
                self.do_cheer(random.choice(LINES["cpu_busy"]), duration=3.6)

        # 3. Cursor activity / sedentary break reminder (every 2s)
        self.break_remind_cooldown = max(0.0, self.break_remind_cooldown - dt)
        self.cursor_poll_timer += dt
        if self.cursor_poll_timer >= 2.0:
            self.cursor_poll_timer = 0.0
            cur = self.cursor().pos()
            dist = abs(cur.x() - self.last_cursor_pos.x()) + abs(cur.y() - self.last_cursor_pos.y())
            self.last_cursor_pos = cur
            if dist > 6:
                self.active_work_seconds += 2.0
                self.idle_cursor_seconds = 0.0
            else:
                self.idle_cursor_seconds += 2.0
                if self.idle_cursor_seconds >= 180.0:
                    self.active_work_seconds = 0.0
            if (
                self.active_work_seconds >= 50 * 60
                and self.break_remind_cooldown <= 0
                and self.pomo_mode is None
                and self.state in ("idle", "watch", "walk")
            ):
                self.active_work_seconds = 0.0
                self.break_remind_cooldown = 40 * 60
                self.do_tea(random.choice(LINES["break_remind"]), duration=8.0)

            # Time-of-day one-shot reminders
            now_dt = datetime.datetime.now()
            slot = None
            msg = None
            if now_dt.hour == 12 and now_dt.minute < 15:
                slot, msg = f"{now_dt.date()}-lunch", "到中午饭点啦，先去吃点好吃的吧~"
            elif now_dt.hour == 15 and now_dt.minute < 15:
                slot, msg = f"{now_dt.date()}-afternoon", "下午容易犯困呢，要不要歇会儿喝杯茶？"
            elif now_dt.hour == 23 and now_dt.minute < 20:
                slot, msg = f"{now_dt.date()}-night", "已经 11 点多啦…忙完记得早点休息哦。"
            if slot and slot not in self.greeted_slots and self.state in ("idle", "watch", "walk"):
                self.greeted_slots.add(slot)
                if "afternoon" in slot:
                    self.do_tea(msg, duration=6.5)
                else:
                    self.say(msg, duration=4.2)

    def _maybe_auto_break_tea(self) -> None:
        if self.pomo_mode is None and not self.wasd_control and self.state in ("idle", "cheer", "happy"):
            self.start_pomodoro("break", 5 * 60)

    # ------------------------------------------------------------ tick & sim
    def _tick(self, forced_dt: Optional[float] = None) -> None:
        now = time.perf_counter()
        if forced_dt is not None:
            dt = forced_dt
        else:
            dt = max(0.001, min(0.05, now - self.last_tick))
            self.last_tick = now

        self.global_time += dt
        self.state_time += dt
        self.idle_since_interact += dt
        self.pat_cooldown = max(0.0, self.pat_cooldown - dt)

        self._update_work_companion(dt)

        if self.bubble_life > 0:
            self.bubble_life = max(0.0, self.bubble_life - dt)

        if self.raincloud_life > 0:
            self.raincloud_life = max(0.0, self.raincloud_life - dt)
            if random.random() < dt * 16.0:
                cx = self.win_w * 0.5
                self.particles.append(
                    Particle(
                        kind="rain",
                        x=cx + random.uniform(-28, 28),
                        y=self.pad_top + self.sprite_size * 0.08,
                        vx=-18.0,
                        vy=random.uniform(180, 240),
                        life=0.0,
                        max_life=random.uniform(0.30, 0.48),
                        size=random.uniform(7, 11),
                        color=(135, 195, 250),
                    )
                )

        if self.dizzy_stars_life > 0:
            self.dizzy_stars_life = max(0.0, self.dizzy_stars_life - dt)

        self.next_wisp_time -= dt
        if self.next_wisp_time <= 0:
            if self.state in ("idle", "walk", "sit_beg", "watch"):
                self._spawn_wisp()
            self.next_wisp_time = random.uniform(1.1, 2.6)

        if self.coin_anim is not None:
            self.coin_anim["t"] += dt
            if not self.coin_anim["resolved"] and self.coin_anim["t"] >= self.coin_anim["dur"]:
                self.coin_anim["resolved"] = True
                if self.coin_anim["cursed"]:
                    self.raincloud_life = 3.6
                    self.mood = max(10.0, self.mood - 3.0)
                    self._set_state("cry", 3.2)
                    self.say(random.choice(LINES["coin_curse"]), duration=3.3)
                    self._spawn_sparkles(count=4, color=(150, 175, 220))
                else:
                    self.coins += 1
                    self.mood = min(100.0, self.mood + 10.0)
                    self._set_state("happy", 2.8)
                    self.v_squash = -4.5
                    self.say(random.choice(LINES["coin_ok"]), duration=3.0)
                    self._spawn_sparkles(count=8, color=(255, 215, 70))
                    self._spawn_hearts(4)
                self._save_config()
                self.coin_anim = None

        self._update_blink(dt)

        # Spring squash/stretch
        a_sq = -110.0 * (self.squash_y - 1.0) - 11.5 * self.v_squash
        self.v_squash += a_sq * dt
        self.squash_y = max(0.74, min(1.26, self.squash_y + self.v_squash * dt))
        self.squash_x = 1.0 / math.sqrt(max(0.5, self.squash_y))

        target_angle = 0.0
        target_bob = 0.0
        floor_y = self._floor_pos_y(self.active_screen_idx)


        self._flight_clock(dt)
        if self.dragging:
            target_angle = max(-24.0, min(24.0, -self.drag_vx * 0.032))
            self.drag_vx *= math.pow(0.08, dt)
            self.drag_vy *= math.pow(0.08, dt)
            target_bob = math.sin(self.global_time * 18.0) * 1.8
            if random.random() < dt * 2.8:
                self.particles.append(
                    Particle(
                        kind="tear",
                        x=self.win_w * 0.5 + random.choice([-1, 1]) * self.sprite_size * 0.22,
                        y=self.pad_top + self.sprite_size * 0.28,
                        vx=random.uniform(-25, 25),
                        vy=-20.0,
                        life=0.0,
                        max_life=0.55,
                        size=5.0,
                        color=(145, 220, 255),
                    )
                )

        elif self.state in MOTION:
            target_bob, target_angle = self._motion_step(dt)

        elif self.state == "peek_edge":
            # Smooth slide out from bezel edge
            dur = max(1.0, self.state_duration)
            if self.state_time < 0.35:
                self.peek_progress = self.state_time / 0.35
            elif self.state_duration > 0 and self.state_time > dur - 0.35:
                self.peek_progress = max(0.0, (dur - self.state_time) / 0.35)
            else:
                self.peek_progress = 1.0
            target_bob = math.sin(self.global_time * 2.4) * 2.2
            target_angle = 0.0
            if self.state_duration > 0 and self.state_time >= self.state_duration:
                self._exit_peek()
                self._set_state("idle", 0.0)

        elif self.state == "fall":
            self.vy += 1950.0 * dt
            self.pos_x += self.vx * dt
            self.pos_y += self.vy * dt
            self.vx *= math.pow(0.45, dt)
            min_x = self._min_pos_x(self.active_screen_idx)
            max_x = self._max_pos_x(self.active_screen_idx)
            if self.pos_x < min_x:
                self.pos_x = min_x
                self.vx = abs(self.vx) * 0.55
            elif self.pos_x > max_x:
                self.pos_x = max_x
                self.vx = -abs(self.vx) * 0.55
            target_angle = max(-20.0, min(20.0, self.vx * 0.03))
            stretch = min(0.14, abs(self.vy) / 6200.0)
            self.squash_y = 1.0 + stretch
            self.squash_x = 1.0 / math.sqrt(self.squash_y)
            if self.pos_y >= floor_y:
                impact = self.vy
                self.pos_y = floor_y
                self.vy = 0.0
                self.vx = 0.0
                self.squash_y = max(0.76, 1.0 - min(0.24, impact / 3200.0))
                self.v_squash = 0.0
                self._spawn_dust(7)
                if impact > 680.0:
                    self.do_dizzy(duration=3.2)
                else:
                    self._set_state("idle", 0.0)

        elif self.state == "walk":
            speed = max(48.0, self.sprite_size * 0.31)
            self.pos_x += self.walk_dir * speed * dt
            self.walk_phase += dt * 7.4
            target_bob = -abs(math.sin(self.walk_phase)) * 6.5
            target_angle = self.walk_dir * 3.0 + math.sin(self.walk_phase) * 1.4
            min_x = self._min_pos_x(self.active_screen_idx)
            max_x = self._max_pos_x(self.active_screen_idx)
            if self.pos_x <= min_x:
                self.pos_x = min_x
                self.walk_dir = 1.0
                self.facing_right = True
            elif self.pos_x >= max_x:
                self.pos_x = max_x
                self.walk_dir = -1.0
                self.facing_right = False
            if self.state_time >= self.state_duration:
                if self.follow_cursor:
                    self._set_state("watch", 3.5)
                else:
                    self._set_state("idle", 0.0)
                    self.next_auto_action = random.uniform(4.5, 9.0)


        elif self.state == "happy":
            target_bob = -abs(math.sin(self.state_time * 9.5)) * 12.0
            target_angle = math.sin(self.state_time * 10.5) * 4.2
            if random.random() < dt * 2.6:
                self._spawn_hearts(1)
            if self.state_duration > 0 and self.state_time >= self.state_duration:
                self._set_state("watch" if self.pomo_mode == "focus" else "idle", 0.0)

        elif self.state == "cheer":
            target_bob = -abs(math.sin(self.state_time * 11.2)) * 14.0
            target_angle = math.sin(self.state_time * 11.2) * 5.0
            if random.random() < dt * 3.5:
                self._spawn_confetti(1)
            if self.state_duration > 0 and self.state_time >= self.state_duration:
                self._set_state("happy", 1.4)

        elif self.state == "eat":
            target_bob = -abs(math.sin(self.state_time * 10.0)) * 3.2
            target_angle = math.sin(self.state_time * 5.8) * 2.2
            br = math.sin(self.state_time * 12.0)
            self.squash_y = 1.0 + 0.025 * br
            self.squash_x = 1.0 - 0.016 * br
            if random.random() < dt * 7.0:
                self._spawn_crumb()
            if self.state_time >= self.state_duration:
                self._set_state("happy", 2.0)
                self.v_squash = -4.0
                self._spawn_hearts(5)

        elif self.state == "tea":
            br = math.sin(self.global_time * 2.0)
            self.squash_y = 1.0 + 0.016 * br
            self.squash_x = 1.0 - 0.010 * br
            target_angle = math.sin(self.global_time * 1.4) * 1.6
            if random.random() < dt * 2.2:
                self._spawn_steam()
            if self.state_duration > 0 and self.state_time >= self.state_duration:
                self._set_state("idle", 0.0)

        elif self.state == "watch":
            br = math.sin(self.global_time * 2.2)
            self.squash_y = 1.0 + 0.014 * br
            self.squash_x = 1.0 - 0.008 * br
            self._update_cursor_look(dt)
            target_angle = self.hover_look * 3.2
            if self.state_duration > 0 and self.state_time >= self.state_duration:
                self._set_state("idle", 0.0)

        elif self.state == "cry":
            target_angle = math.sin(self.state_time * 34.0) * 1.8
            target_bob = math.sin(self.state_time * 16.0) * 1.1
            if random.random() < dt * 5.0:
                self._spawn_tear()
            if self.state_duration > 0 and self.state_time >= self.state_duration:
                self._set_state("idle", 0.0)

        elif self.state == "dizzy":
            target_angle = math.sin(self.state_time * 7.5) * 7.0 * max(
                0.2, 1.0 - self.state_time / max(0.5, self.state_duration)
            )
            target_bob = math.sin(self.state_time * 10.0) * 1.4
            if self.state_duration > 0 and self.state_time >= self.state_duration:
                self._set_state("idle", 0.0)

        elif self.state == "sleep":
            br = math.sin(self.global_time * 2.1)
            self.squash_y = 1.0 + 0.022 * br
            self.squash_x = 1.0 - 0.014 * br
            target_angle = math.sin(self.global_time * 0.9) * 1.0
            if random.random() < dt * 0.9:
                self._spawn_zzz()

        elif self.state == "sit_beg":
            target_bob = math.sin(self.global_time * 3.0) * 1.4
            target_angle = math.sin(self.global_time * 2.0) * 2.0
            if self.state_duration > 0 and self.state_time >= self.state_duration:
                self._set_state("idle", 0.0)

        elif self.state == "wave":
            target_bob = -abs(math.sin(min(math.pi * 2, self.state_time * 6.5))) * 6.8
            target_angle = math.sin(self.state_time * 8.0) * 3.5
            if self.state_duration > 0 and self.state_time >= self.state_duration:
                self._set_state("watch" if self.pomo_mode == "focus" else "idle", 0.0)

        else:  # idle
            br = math.sin(self.global_time * 2.7)
            self.squash_y = 1.0 + 0.016 * br
            self.squash_x = 1.0 - 0.010 * br
            self._update_cursor_look(dt)
            target_angle = self.hover_look * 2.8

            # Follow-cursor mode: walk gently beside mouse horizontal position
            if self.follow_cursor and not self.smoke_render and self.pomo_mode is None and not self.wasd_control:
                cur = self.cursor().pos()
                avail = self._screen_avail(self.active_screen_idx)
                if avail.contains(QPointF(cur.x(), cur.y())):
                    my_cx = self.pos_x + self.win_w * 0.5
                    diff = cur.x() - my_cx
                    if abs(diff) > 190.0:
                        self.do_start_walk(1.0 if diff > 0 else -1.0)
                        self.state_duration = min(3.2, abs(diff) / max(48.0, self.sprite_size * 0.31))

            if self.wasd_control:
                pass
            elif self.pomo_mode == "focus":
                self._set_state("watch", 0.0)
            elif self.auto_act and self.idle_since_interact > 110.0 and not self.follow_cursor:
                self._set_state("sleep", 0.0)
                self.say(random.choice(LINES["sleep"]), duration=3.4)
            else:
                self.next_auto_action -= dt
                if self.next_auto_action <= 0 and self.coin_anim is None:
                    self.next_auto_action = random.uniform(7.5, 14.0)
                    roll = random.random()
                    if self.auto_walk and roll < 0.36:
                        self.do_start_walk()
                    elif self.auto_act and roll < 0.52:
                        self.do_watch(duration=random.uniform(10.0, 18.0))
                    elif self.auto_act and roll < 0.66:
                        self.do_beg()
                    elif self.auto_act and roll < 0.78:
                        self.do_tea(duration=random.uniform(6.0, 10.0))
                    elif self.auto_act and roll < 0.88:
                        self.do_peek(duration=random.uniform(7.0, 11.0))
                    elif self.auto_act and roll < 0.96:
                        self.say(random.choice(LINES["idle_chat"]), duration=3.0)

        # Spring angle smoothing
        k_a = 125.0 if self.dragging else 95.0
        d_a = 11.0 if self.dragging else 10.5
        a_ang = k_a * (target_angle - self.angle_deg) - d_a * self.v_angle
        self.v_angle += a_ang * dt
        self.angle_deg += self.v_angle * dt
        self.bob_y += (target_bob - self.bob_y) * min(1.0, dt * 16.0)

        if not self.dragging and self.state not in ("fall", "peek_edge", *MOTION):
            self.pos_y += (floor_y - self.pos_y) * min(1.0, dt * 14.0)

        if not self.smoke_render:
            nx, ny = int(round(self.pos_x)), int(round(self.pos_y))
            if nx != self.x() or ny != self.y():
                self.move(nx, ny)

        # Update particles
        alive: List[Particle] = []
        for p in self.particles:
            p.life += dt
            if p.life >= p.max_life:
                continue
            p.x += p.vx * dt
            p.y += p.vy * dt
            if p.kind in ("tear", "crumb", "drop"):
                p.vy += 320.0 * dt
            elif p.kind == "confetti":
                p.vy += 175.0 * dt
                p.vx *= math.pow(0.42, dt)
            elif p.kind == "heart":
                p.x += math.sin(p.life * 6.0 + p.size) * 18.0 * dt
            elif p.kind in ("zzz", "steam"):
                p.x += math.sin(p.life * 3.5 + p.size) * 14.0 * dt
            p.angle += p.v_angle * dt
            alive.append(p)
        self.particles = alive

        if not self.smoke_render:
            self.update()

    def _update_cursor_look(self, dt: float) -> None:
        if self.smoke_render:
            return
        cur = self.mapFromGlobal(self.cursor().pos())
        dx = cur.x() - self.win_w * 0.5
        dy = cur.y() - (self.pad_top + self.sprite_size * 0.45)
        if dx * dx + dy * dy < (self.sprite_size * 1.8) ** 2:
            self.hover_look += (max(-1.0, min(1.0, dx / 130.0)) - self.hover_look) * min(1.0, dt * 8.0)
        else:
            self.hover_look *= math.pow(0.15, dt)

    def _update_blink(self, dt: float) -> None:
        if self.state not in ("idle", "watch", "manual", "peek_edge", "landing", "flight"):
            self.is_blinking = False
            self.blink_stage = 0
            return
        self.blink_timer -= dt
        if self.blink_timer > 0:
            return
        if self.blink_stage == 0:
            self.is_blinking = True
            self.blink_stage = 1
            self.blink_timer = 0.14
        elif self.blink_stage == 1 and random.random() < 0.28:
            self.is_blinking = False
            self.blink_stage = 2
            self.blink_timer = 0.11
        elif self.blink_stage == 2:
            self.is_blinking = True
            self.blink_stage = 3
            self.blink_timer = 0.12
        else:
            self.is_blinking = False
            self.blink_stage = 0
            self.blink_timer = random.uniform(2.2, 4.8)

    def _current_frame_name(self) -> str:
        t = self.state_time
        if self.dragging:
            return "drag_1" if int(t * 7.5) % 2 == 0 else "drag_2"
        air = self._air_frame()
        if air:
            return air
        if self.state == "peek_edge":
            return "peek_edge"
        if self.state == "fall":
            return "drag_2" if self.vy > 420 else "drag_1"
        if self.state == "walk":
            seq = ("walk_1", "idle_1", "walk_2", "idle_1")
            return seq[int(self.walk_phase / (math.pi * 0.5)) % 4]
        if self.state == "manual":
            if self.manual_moving:
                seq = ("walk_1", "idle_1", "walk_2", "idle_1")
                return seq[int(self.walk_phase / (math.pi * 0.5)) % 4]
            return "idle_2" if self.is_blinking else "idle_1"
        if self.state == "sleep":
            return "sleep_1" if int(self.global_time * 1.1) % 2 == 0 else "sleep_2"
        if self.state == "happy":
            return "happy_1" if int(t * 6.5) % 2 == 0 else "happy_2"
        if self.state == "cheer":
            return "cheer" if int(t * 4.5) % 3 != 2 else "happy_2"
        if self.state == "eat":
            return "eat"
        if self.state == "tea":
            return "tea"
        if self.state == "watch":
            return "watch_2" if self.is_blinking else "watch_1"
        if self.state == "cry":
            return "cry_1" if int(t * 7.0) % 2 == 0 else "cry_2"
        if self.state == "dizzy":
            return "dizzy"
        if self.state == "sit_beg":
            return "sit_beg"
        if self.state == "wave":
            return "wave"
        return "idle_2" if self.is_blinking else "idle_1"

    # -------------------------------------------------------------- painting
    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        self._render_onto(painter)
        painter.end()

    def _render_onto(self, p: QPainter) -> None:
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)

        frac_x = 0.0 if self.smoke_render else (self.pos_x - round(self.pos_x))
        frac_y = 0.0 if self.smoke_render else (self.pos_y - round(self.pos_y))
        frame_name = self._current_frame_name()

        if self.state == "peek_edge":
            pm = self.cache_right[frame_name] if self.facing_right else self.cache_left[frame_name]
            slide_dist = self.sprite_size * 0.42
            ease = 1.0 - (1.0 - self.peek_progress) ** 3
            offset_x = (1.0 - ease) * (-slide_dist if self.peek_side == "left" else slide_dist)
            # Draw flush against the literal window border (no pad_x gap!)
            if self.peek_side == "right":
                draw_x = (self.win_w - self.sprite_size) + offset_x + frac_x
                bubble_shift = self.win_w * 0.5 - self.sprite_size * 0.24
            else:
                draw_x = offset_x + frac_x
                bubble_shift = -(self.win_w * 0.5 - self.sprite_size * 0.24)
            draw_y = self.pad_top + self.bob_y + frac_y
            p.drawPixmap(QPointF(draw_x, draw_y), pm)
            if self.bubble_life > 0 and self.bubble_text:
                self._draw_bubble(p, frac_x + bubble_shift, frac_y)
            return

        if self._paint_motion(p, frame_name, frac_x, frac_y):
            return

        pomo_lift = 24.0 if self.pomo_mode is not None else 0.0

        # 1. Soft ground contact shadow
        floor_y = self._floor_pos_y(self.active_screen_idx)
        height_above = max(0.0, floor_y - self.pos_y) if not self.smoke_render else 0.0
        sh_factor = max(0.0, 1.0 - height_above / 260.0)
        if sh_factor > 0.05:
            wide = self.state in ("sleep", "watch", "sit_beg", "dizzy")
            sh_w = self.sprite_size * (0.60 if wide else 0.48) * (0.65 + 0.35 * sh_factor)
            sh_h = self.sprite_size * 0.068
            sh_cx = self.win_w * 0.5 + frac_x
            sh_cy = self.sprite_ground_offset - pomo_lift + 1.0 + frac_y
            grad = QRadialGradient(QPointF(sh_cx, sh_cy), sh_w * 0.5)
            grad.setColorAt(0.0, QColor(28, 38, 66, int(72 * sh_factor)))
            grad.setColorAt(0.7, QColor(28, 38, 66, int(26 * sh_factor)))
            grad.setColorAt(1.0, QColor(28, 38, 66, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(grad)
            p.drawEllipse(QRectF(sh_cx - sh_w * 0.5, sh_cy - sh_h * 0.5, sh_w, sh_h))

        # 2. Sprite draw with transform pivot at feet
        pm = self.cache_right[frame_name] if self.facing_right else self.cache_left[frame_name]
        pivot_x = self.win_w * 0.5 + frac_x
        pivot_y = self.sprite_ground_offset - pomo_lift + frac_y + self.bob_y
        p.save()
        p.translate(pivot_x, pivot_y)
        p.rotate(self.angle_deg)
        p.scale(self.squash_x, self.squash_y)
        draw_x = -self.sprite_size * 0.5
        draw_y = -self.sprite_size * (486.0 / 512.0)
        p.drawPixmap(QPointF(draw_x, draw_y), pm)

        # Optional cute round reading glasses overlay!
        if self.work_glasses and frame_name in ("idle_1", "idle_2", "watch_1", "watch_2", "wave", "tea", "sit_beg", "eat"):
            self._draw_round_glasses(p, frame_name)
        p.restore()

        # 3. Dynamic vector overlays
        if self.coin_anim is not None:
            self._draw_coin_toss(p, frac_x, frac_y)
        if self.raincloud_life > 0:
            self._draw_raincloud(p, frac_x, frac_y)
        if self.dizzy_stars_life > 0:
            self._draw_dizzy_stars(p, frac_x, frac_y)

        # 4. Particles
        self._draw_particles(p)

        # 5. Pomodoro countdown badge right under her feet
        if self.pomo_mode is not None:
            self._draw_pomo_badge(p, frac_x, frac_y)

        # 6. Speech bubble
        if self.bubble_life > 0 and self.bubble_text:
            self._draw_bubble(p, frac_x, frac_y - pomo_lift)

    def _draw_round_glasses(self, p: QPainter, frame_name: str) -> None:
        s = self.sprite_size
        # Measured directly from normalized 512x512 sclera/pupil coordinates relative to pivot (256, 486)
        if frame_name in ("watch_1", "watch_2"):
            eye_y, cx_off, sep = -s * 0.515, -s * 0.032, s * 0.068
        elif frame_name == "sit_beg":
            eye_y, cx_off, sep = -s * 0.502, -s * 0.033, s * 0.066
        else:
            eye_y, cx_off, sep = -s * 0.549, -s * 0.033, s * 0.068
        cx = -cx_off if self.facing_right else cx_off
        r = s * 0.056
        pen = QPen(QColor(118, 78, 48), max(1.4, s * 0.0085))
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.setBrush(QColor(215, 240, 255, 42))
        p.drawEllipse(QPointF(cx - sep, eye_y), r, r * 0.90)
        p.drawEllipse(QPointF(cx + sep, eye_y), r, r * 0.90)
        p.drawLine(QPointF(cx - sep + r, eye_y), QPointF(cx + sep - r, eye_y))
        # Subtle glass glint
        p.setPen(QPen(QColor(255, 255, 255, 170), max(1.0, s * 0.0065), Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(cx - sep - r * 0.45, eye_y - r * 0.34), QPointF(cx - sep - r * 0.16, eye_y - r * 0.06))
        p.drawLine(QPointF(cx + sep - r * 0.45, eye_y - r * 0.34), QPointF(cx + sep - r * 0.16, eye_y - r * 0.06))

    def _draw_pomo_badge(self, p: QPainter, fx: float, fy: float) -> None:
        secs = max(0, int(math.ceil(self.pomo_remaining)))
        mm, ss = divmod(secs, 60)
        label = f"{'专注' if self.pomo_mode == 'focus' else '休息'} {mm:02d}:{ss:02d}"
        font = QFont()
        font.setPointSize(8)
        font.setBold(True)
        p.setFont(font)
        fm = QFontMetricsF(font)
        bw = fm.horizontalAdvance(label) + 18.0
        bh = 20.0
        cx = self.win_w * 0.5 + fx
        bx = cx - bw * 0.5
        by = self.win_h - bh - 2.0 + fy
        accent = QColor(255, 118, 138) if self.pomo_mode == "focus" else QColor(92, 198, 168)
        p.save()
        p.setPen(QPen(QColor(46, 56, 86), 1.6))
        p.setBrush(QColor(255, 251, 242, 242))
        p.drawRoundedRect(QRectF(bx, by, bw, bh), 10, 10)
        p.setPen(Qt.NoPen)
        p.setBrush(accent)
        p.drawEllipse(QPointF(bx + 8, by + bh * 0.5), 3.4, 3.4)
        p.setPen(QColor(42, 48, 72))
        p.drawText(QRectF(bx + 12, by, bw - 14, bh), Qt.AlignCenter, label)
        p.restore()

    def _draw_coin_toss(self, p: QPainter, fx: float, fy: float) -> None:
        a = self.coin_anim
        u = min(1.0, a["t"] / max(0.01, a["dur"]))
        cx = self.win_w * 0.5 + fx
        bowl_y = self.pad_top + self.sprite_size * 0.66 + self.bob_y + fy
        side = 1.0 if self.facing_right else -1.0
        start_x = cx - side * self.sprite_size * 0.46
        start_y = self.pad_top + self.sprite_size * 0.30
        if a["cursed"] and u > 0.62:
            k = (u - 0.62) / 0.38
            x = cx + k * self.sprite_size * 0.42 * side
            y = bowl_y - math.sin(k * math.pi) * self.sprite_size * 0.26 + k * 25.0
        else:
            t_in = min(1.0, u / 0.62) if a["cursed"] else u
            x = start_x + (cx - start_x) * t_in
            y = start_y + (bowl_y - start_y) * (t_in * t_in) - math.sin(t_in * math.pi) * self.sprite_size * 0.22

        r = self.sprite_size * 0.072
        spin_x = max(0.20, abs(math.cos(u * math.pi * 6.0)))
        p.save()
        p.translate(x, y)
        p.scale(spin_x, 1.0)
        p.setPen(QPen(QColor(115, 72, 18), 2.2))
        grad = QLinearGradient(-r, -r, r, r)
        grad.setColorAt(0.0, QColor(255, 245, 160))
        grad.setColorAt(0.5, QColor(255, 200, 48))
        grad.setColorAt(1.0, QColor(225, 145, 22))
        p.setBrush(grad)
        p.drawEllipse(QPointF(0, 0), r, r)
        p.setBrush(QColor(150, 96, 22, 175))
        p.setPen(Qt.NoPen)
        p.drawRect(QRectF(-r * 0.26, -r * 0.26, r * 0.52, r * 0.52))
        p.restore()

    def _draw_raincloud(self, p: QPainter, fx: float, fy: float) -> None:
        alpha = min(1.0, self.raincloud_life / 0.6)
        cx = self.win_w * 0.5 + fx + math.sin(self.global_time * 3.0) * 5.0
        cy = self.pad_top + self.sprite_size * 0.01 + fy
        s = self.sprite_size * 0.175
        puffs = [
            (QPointF(cx - s * 0.72, cy + s * 0.12), s * 0.48, s * 0.36),
            (QPointF(cx + s * 0.72, cy + s * 0.14), s * 0.46, s * 0.34),
            (QPointF(cx - s * 0.22, cy - s * 0.18), s * 0.56, s * 0.45),
            (QPointF(cx + s * 0.28, cy - s * 0.10), s * 0.46, s * 0.38),
        ]
        p.save()
        p.setOpacity(alpha)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(42, 52, 78))
        for center, rx, ry in puffs:
            p.drawEllipse(center, rx + 2.8, ry + 2.8)
        p.drawRoundedRect(QRectF(cx - s * 0.85 - 2.8, cy - 2.8, s * 1.70 + 5.6, s * 0.48 + 5.6), 9, 9)
        p.setBrush(QColor(96, 114, 152))
        for center, rx, ry in puffs:
            p.drawEllipse(center, rx, ry)
        p.drawRoundedRect(QRectF(cx - s * 0.85, cy, s * 1.70, s * 0.48), 7, 7)
        p.setBrush(QColor(135, 155, 194, 175))
        p.drawEllipse(QPointF(cx - s * 0.24, cy - s * 0.28), s * 0.28, s * 0.16)
        p.restore()

    def _draw_dizzy_stars(self, p: QPainter, fx: float, fy: float) -> None:
        alpha = min(1.0, self.dizzy_stars_life / 0.45)
        cx = self.win_w * 0.5 + fx
        cy = self.pad_top + self.sprite_size * 0.10 + fy + self.bob_y
        rx = self.sprite_size * 0.26
        ry = self.sprite_size * 0.068
        p.save()
        p.setOpacity(alpha)
        p.setPen(QPen(QColor(255, 224, 96, 145), 1.6, Qt.DashLine))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(cx, cy), rx, ry)
        for i in range(3):
            ang = self.global_time * 5.2 + i * (math.tau / 3.0)
            sx = cx + math.cos(ang) * rx
            sy = cy + math.sin(ang) * ry
            depth = 0.72 + 0.34 * ((math.sin(ang) + 1.0) * 0.5)
            self._draw_star(p, sx, sy, self.sprite_size * 0.056 * depth, ang * 2.0, QColor(255, 224, 70))
        p.restore()

    def _draw_star(self, p: QPainter, x: float, y: float, r: float, rot: float, color: QColor) -> None:
        p.save()
        p.translate(x, y)
        p.rotate(math.degrees(rot))
        pts = [
            QPointF(
                math.cos(-math.pi * 0.5 + i * math.pi / 5.0) * (r if i % 2 == 0 else r * 0.46),
                math.sin(-math.pi * 0.5 + i * math.pi / 5.0) * (r if i % 2 == 0 else r * 0.46),
            )
            for i in range(10)
        ]
        p.setPen(QPen(QColor(110, 72, 18), max(1.2, r * 0.14)))
        p.setBrush(color)
        p.drawPolygon(QPolygonF(pts))
        p.restore()

    def _draw_heart(self, p: QPainter, x: float, y: float, s: float, color: QColor) -> None:
        p.save()
        p.translate(x, y)
        path = QPainterPath()
        path.moveTo(0, s * 0.35)
        path.cubicTo(-s * 0.9, -s * 0.2, -s * 0.55, -s * 0.95, 0, -s * 0.35)
        path.cubicTo(s * 0.55, -s * 0.95, s * 0.9, -s * 0.2, 0, s * 0.35)
        p.setPen(QPen(QColor(125, 38, 72, 200), 1.4))
        p.setBrush(color)
        p.drawPath(path)
        p.restore()

    def _draw_particles(self, p: QPainter) -> None:
        for pt in self.particles:
            u = pt.life / pt.max_life
            alpha = 1.0 - (u * u)
            if u < 0.14:
                alpha *= u / 0.14
            p.save()
            p.setOpacity(max(0.0, min(1.0, alpha)))
            col = QColor(*pt.color)
            if pt.kind == "heart":
                self._draw_heart(p, pt.x, pt.y, pt.size * (0.8 + 0.3 * math.sin(u * math.pi)), col)
            elif pt.kind == "sparkle":
                self._draw_star(p, pt.x, pt.y, pt.size * (1.0 - 0.5 * u), u * 3.0, col)
            elif pt.kind == "confetti":
                p.translate(pt.x, pt.y)
                p.rotate(pt.angle)
                p.setPen(Qt.NoPen)
                p.setBrush(col)
                p.drawRoundedRect(QRectF(-pt.size * 0.55, -pt.size * 0.32, pt.size * 1.1, pt.size * 0.64), 1.5, 1.5)
            elif pt.kind == "steam":
                r = pt.size * (0.7 + 0.7 * u)
                g = QRadialGradient(QPointF(pt.x, pt.y), r)
                g.setColorAt(0.0, QColor(248, 252, 255, 195))
                g.setColorAt(0.65, QColor(196, 212, 232, 110))
                g.setColorAt(1.0, QColor(186, 206, 228, 0))
                p.setPen(Qt.NoPen)
                p.setBrush(g)
                p.drawEllipse(QPointF(pt.x, pt.y), r, r * 0.85)
            elif pt.kind == "zzz":
                f = QFont("Sans Serif", int(max(10, pt.size * (0.85 + 0.35 * u))))
                f.setBold(True)
                p.setFont(f)
                p.setPen(QPen(QColor(34, 48, 86), 3.0))
                p.drawText(QPointF(pt.x + 1, pt.y + 1), pt.text)
                p.setPen(col)
                p.drawText(QPointF(pt.x, pt.y), pt.text)
            elif pt.kind == "rain":
                p.setPen(QPen(col, 2.0, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(pt.x, pt.y), QPointF(pt.x - 2.0, pt.y + pt.size))
            elif pt.kind == "wisp":
                g = QRadialGradient(QPointF(pt.x, pt.y), pt.size)
                g.setColorAt(0.0, QColor(180, 250, 255, 220))
                g.setColorAt(0.55, QColor(70, 200, 245, 130))
                g.setColorAt(1.0, QColor(70, 200, 245, 0))
                p.setPen(Qt.NoPen)
                p.setBrush(g)
                p.drawEllipse(QPointF(pt.x, pt.y), pt.size, pt.size * 1.25)
            elif pt.kind == "tear":
                p.setPen(QPen(QColor(52, 85, 135), 1.0))
                p.setBrush(col)
                p.drawEllipse(QPointF(pt.x, pt.y), pt.size * 0.65, pt.size * 0.9)
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(col)
                p.drawEllipse(QPointF(pt.x, pt.y), pt.size * 0.55, pt.size * 0.55)
            p.restore()

    def _draw_bubble(self, p: QPainter, fx: float, fy: float) -> None:
        fade = 1.0
        if self.bubble_life < 0.45:
            fade = self.bubble_life / 0.45
        elif self.bubble_max - self.bubble_life < 0.18:
            fade = (self.bubble_max - self.bubble_life) / 0.18

        font = QFont()
        font.setPointSize(9)
        font.setBold(True)
        p.setFont(font)
        fm = QFontMetricsF(font)
        max_tw = min(self.win_w - 24, max(195.0, self.sprite_size * 1.10))
        text_rect = fm.boundingRect(QRectF(0, 0, max_tw, 200), Qt.TextWordWrap, self.bubble_text)
        bw = max(70.0, text_rect.width() + 20.0)
        bh = text_rect.height() + 13.0
        cx = self.win_w * 0.5 + fx
        bx = max(8.0, min(self.win_w - bw - 8.0, cx - bw * 0.5))
        extra_lift = 0.0
        if self.raincloud_life > 0:
            extra_lift = self.sprite_size * 0.14
        elif self.dizzy_stars_life > 0:
            extra_lift = self.sprite_size * 0.06
        by = max(6.0, self.pad_top - bh - 12.0 - extra_lift + fy)

        p.save()
        p.setOpacity(max(0.0, min(1.0, fade)))
        p.setPen(QPen(QColor(46, 56, 86), 2.0))
        p.setBrush(QColor(255, 251, 242, 244))
        p.drawRoundedRect(QRectF(bx, by, bw, bh), 11, 11)
        tail_x = max(bx + 16, min(bx + bw - 16, cx))
        tail = QPolygonF([
            QPointF(tail_x - 6.5, by + bh - 2.5),
            QPointF(tail_x + 6.5, by + bh - 2.5),
            QPointF(tail_x, by + bh + 7),
        ])
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 251, 242, 244))
        p.drawPolygon(tail)
        p.setPen(QPen(QColor(46, 56, 86), 2.0))
        p.drawLine(QPointF(tail_x - 6, by + bh), QPointF(tail_x, by + bh + 7))
        p.drawLine(QPointF(tail_x + 6, by + bh), QPointF(tail_x, by + bh + 7))
        p.setPen(QColor(42, 48, 72))
        p.drawText(QRectF(bx + 10, by + 6, bw - 20, bh - 10), Qt.AlignCenter | Qt.TextWordWrap, self.bubble_text)
        p.restore()

    # ------------------------------------------------- drag & drop interaction
    def dragEnterEvent(self, event) -> None:
        md = event.mimeData()
        if md.hasUrls() or md.hasText():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        self.idle_since_interact = 0.0
        md = event.mimeData()
        if md.hasUrls():
            url = md.urls()[0]
            name = Path(url.toLocalFile() or url.fileName()).name
            ext = Path(name).suffix.lower()
            if ext in CODE_EXTS:
                self.do_cheer(f"哇，{name}！代码看起来好厉害…加油！", duration=3.5)
            elif ext in IMG_EXTS:
                self._set_state("happy", 3.0)
                self._spawn_hearts(5)
                self.say(f"是好看的图片 {name} 吗？", duration=3.5)
            elif ext in DOC_EXTS:
                self.do_watch(f"在写 {name} 吗？紫苑陪你看！", duration=8.0)
            else:
                self.do_feed()
                self.say(f"收到「{name}」啦！虽然不能吃…", duration=3.4)
        elif md.hasText():
            txt = md.text().strip().splitlines()[0][:18]
            self._set_state("happy", 2.6)
            self._spawn_sparkles(6, (255, 220, 120))
            self.say(f"收到纸条：「{txt}」…谢谢分享！", duration=3.6)
        event.acceptProposedAction()

    # ------------------------------------------------------------ mouse / keys
    def wheelEvent(self, event) -> None:
        step = 15 if event.angleDelta().y() > 0 else -15
        new_px = max(130, min(360, self.sprite_size + step))
        if new_px != self.sprite_size:
            self._set_sprite_size(new_px)
            self.say(f"大小：{new_px}px", duration=1.5)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.RightButton:
            self._show_context_menu(event.globalPos())
            return
        if event.button() != Qt.LeftButton:
            return
        self.activateWindow()
        self.setFocus(Qt.MouseFocusReason)
        self.idle_since_interact = 0.0
        self.dragging = False
        self.drag_moved = False
        self.drag_start_global = event.globalPos()
        self.drag_offset = QPointF(event.globalPos().x() - self.pos_x, event.globalPos().y() - self.pos_y)
        self.drag_prev_gx = float(event.globalPos().x())
        self.drag_prev_t = time.perf_counter()
        self.drag_vx = 0.0
        self.drag_vy = 0.0
        self.shake_flips.clear()
        self.last_drag_sign = 0

    def mouseMoveEvent(self, event) -> None:
        if event.buttons() & Qt.LeftButton:
            delta = event.globalPos() - self.drag_start_global
            if not self.dragging and (abs(delta.x()) > 5 or abs(delta.y()) > 5):
                self._exit_peek()
                self.dragging = True
                self.drag_moved = True
                if self.state != "drag":
                    self._set_state("drag", 0.0)
                    self.say(random.choice(LINES["drag"]), duration=1.8)
            if self.dragging:
                now = time.perf_counter()
                dt = max(0.004, now - self.drag_prev_t)
                gx = float(event.globalPos().x())
                raw_vx = (gx - self.drag_prev_gx) / dt
                self.drag_vx = 0.55 * self.drag_vx + 0.45 * raw_vx
                self.drag_vy = (event.globalPos().y() - (self.pos_y + self.drag_offset.y())) / dt
                self.drag_prev_gx = gx
                self.drag_prev_t = now
                if abs(raw_vx) > 650.0:
                    sign = 1 if raw_vx > 0 else -1
                    if self.last_drag_sign != 0 and sign != self.last_drag_sign:
                        self.shake_flips.append(now)
                        self.shake_flips = [t for t in self.shake_flips if now - t < 1.1]
                    self.last_drag_sign = sign
                self.pos_x = event.globalPos().x() - self.drag_offset.x()
                self.pos_y = event.globalPos().y() - self.drag_offset.y()
                self.move(int(round(self.pos_x)), int(round(self.pos_y)))
            return

        # Head-pat gesture detection
        if self.pat_cooldown <= 0 and self.state in ("idle", "sit_beg", "wave", "watch", "tea"):
            lx, ly = event.pos().x(), event.pos().y()
            in_head_x = abs(lx - self.win_w * 0.5) < self.sprite_size * 0.30
            in_head_y = self.pad_top + self.sprite_size * 0.04 < ly < self.pad_top + self.sprite_size * 0.42
            if in_head_x and in_head_y:
                now = time.perf_counter()
                if self.pat_prev_x is not None:
                    dx = lx - self.pat_prev_x
                    if abs(dx) > 4.0:
                        sign = 1 if dx > 0 else -1
                        if self.pat_last_sign != 0 and sign != self.pat_last_sign:
                            self.pat_flips.append(now)
                            self.pat_flips = [t for t in self.pat_flips if now - t < 1.0]
                            if len(self.pat_flips) >= 4:
                                self.pat_flips.clear()
                                self.pat_cooldown = 3.2
                                self.do_headpat()
                        self.pat_last_sign = sign
                self.pat_prev_x = lx
            else:
                self.pat_prev_x = None
                self.pat_last_sign = 0

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.LeftButton:
            return
        now = time.perf_counter()
        if self.dragging:
            self.dragging = False
            cx = self.pos_x + self.win_w * 0.5
            cy = self.pos_y + self.pad_top + self.sprite_size * 0.5
            self.active_screen_idx = self._detect_screen_for_center(cx, cy)
            self._save_config()
            floor_y = self._floor_pos_y(self.active_screen_idx)
            if len(self.shake_flips) >= 4 and self.pos_y >= floor_y - 25:
                self.do_dizzy(duration=3.2)
                return
            if self.pos_y < floor_y - 8:
                self.vx = max(-520.0, min(520.0, self.drag_vx * 0.35))
                self.vy = max(-220.0, min(180.0, self.drag_vy * 0.12))
                self._set_state("fall", 0.0)
                if len(self.shake_flips) >= 4:
                    self.say("呜哇哇别晃啦——！", duration=1.5)
            else:
                self.pos_y = floor_y
                self.squash_y = 0.88
                self.v_squash = 0.0
                self._set_state("idle", 0.0)
            return

        if self.wasd_control or self.state in MOTION:
            return
        self.click_times.append(now)
        self.click_times = [t for t in self.click_times if now - t < 1.8]
        if len(self.click_times) >= 4:
            self.click_times.clear()
            self.do_tease_cry()
            return
        if now - self.last_click_release_time < 0.28:
            return
        self.last_click_release_time = now
        if self.state == "sleep":
            self._trigger_wave(random.choice(LINES["wake"]), duration=2.0)
        elif self.state == "peek_edge":
            self._trigger_wave("呼哇，被你发现啦！", duration=2.2)
        elif self.state == "sit_beg":
            self.do_coin_toss()
        elif self.state in ("idle", "walk", "watch", "tea"):
            self._trigger_wave(random.choice(LINES["greet"]), duration=1.9)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.toggle_sleep()

    def keyPressEvent(self, event) -> None:
        k = event.key()
        if self._motion_key(event):
            return
        if k == Qt.Key_Space:
            self._trigger_wave()
        elif k == Qt.Key_P:
            self.do_headpat()
        elif k == Qt.Key_F:
            self.do_feed()
        elif k == Qt.Key_T:
            self.do_tea()
        elif k == Qt.Key_G:
            self.do_cheer()
        elif k == Qt.Key_V:
            self.do_watch()
        elif k == Qt.Key_E:
            self.do_peek()
        elif k == Qt.Key_O:
            self.do_fortune()
        elif k == Qt.Key_C:
            self.do_coin_toss()
        elif k == Qt.Key_B:
            self.do_beg()
        elif k == Qt.Key_S:
            self.toggle_sleep()
        elif k == Qt.Key_W:
            self.do_start_walk()
        elif k == Qt.Key_Escape:
            self._quit_app()

    # ----------------------------------------------------------- context menu
    def _show_context_menu(self, global_pos: QPoint) -> None:
        self._focus_after_menu = False
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background: #fffbf2; border: 1px solid #354160; border-radius: 8px; padding: 4px; color: #242c44; }"
            "QMenu::item { padding: 5px 18px; border-radius: 4px; }"
            "QMenu::item:selected { background: #dceaff; color: #1a2442; }"
            "QMenu::item:disabled { color: #566380; font-weight: bold; }"
        )
        pomo_str = ""
        if self.pomo_mode is not None:
            mm, ss = divmod(max(0, int(self.pomo_remaining)), 60)
            pomo_str = f"  |  {'专注' if self.pomo_mode == 'focus' else '休息'} {mm:02d}:{ss:02d}"
        mode_str = "  |  WASD 手动控制" if self.wasd_control else ""
        status = menu.addAction(
            f"依神紫苑  |  心情 {int(self.mood)}  饱食 {int(self.hunger)}  硬币 {self.coins}{pomo_str}{mode_str}"
        )
        status.setEnabled(False)
        menu.addSeparator()

        work_menu = menu.addMenu("工作陪护")
        work_menu.addAction("开始专注 25 分钟").triggered.connect(lambda: self.start_pomodoro("focus", 25 * 60))
        work_menu.addAction("快速专注 15 分钟").triggered.connect(lambda: self.start_pomodoro("focus", 15 * 60))
        work_menu.addAction("短歇喝茶 5 分钟").triggered.connect(lambda: self.start_pomodoro("break", 5 * 60))
        if self.pomo_mode is not None:
            work_menu.addAction("结束当前计时").triggered.connect(self.stop_pomodoro)
        work_menu.addSeparator()
        for label, attr in [
            ("围观工作（CPU加油/久坐喝水/时段问候）", "watch_mode"),
            ("追着鼠标脚边晃", "follow_cursor"),
            ("戴上圆框小眼镜", "work_glasses"),
        ]:
            a = QAction(label, work_menu, checkable=True)
            a.setChecked(getattr(self, attr))
            a.triggered.connect(lambda checked, k=attr: self._toggle_opt(k, checked))
            work_menu.addAction(a)

        act_menu = menu.addMenu("点播动作")
        for label, fn in [
            ("托腮围观工作  (V)", lambda: self.do_watch()),
            ("边缘探头偷看  (E)", lambda: self.do_peek()),
            ("握拳加油打气  (G)", lambda: self.do_cheer()),
            ("捧热茶休息  (T)", lambda: self.do_tea()),
            ("吃海苔饭团  (F)", self.do_feed),
            ("摸摸头开心  (P / 蹭头)", self.do_headpat),
            ("扔枚硬币  (C / 讨钱时点她)", self.do_coin_toss),
            ("坐下讨钱  (B)", self.do_beg),
            ("今日运势抽签  (O)", self.do_fortune),
            ("挥手打招呼  (Space)", lambda: self._trigger_wave()),
            ("幽灵飞行", self.do_flight),
            ("散步走走" if self.wasd_control else "散步走走  (W)", lambda: self.do_start_walk()),
            ("晕头转圈（彩蛋）", lambda: self.do_dizzy(3.2)),
            ("戳哭她（彩蛋）", self.do_tease_cry),
            (
                "哄睡觉 / 唤醒  (双击)" if self.wasd_control else "哄睡觉 / 唤醒  (S / 双击)",
                self.toggle_sleep,
            ),
        ]:
            act_menu.addAction(label).triggered.connect(fn)

        menu.addSeparator()

        size_menu = menu.addMenu("角色大小（支持滚轮缩放）")
        size_group = QActionGroup(size_menu)
        for label, px in [("小巧 150px", 150), ("默认 220px", 220), ("偏大 280px", 280), ("超大 340px", 340)]:
            a = QAction(label, size_menu, checkable=True)
            a.setChecked(self.sprite_size == px)
            a.triggered.connect(lambda _=False, v=px: self._set_sprite_size(v))
            size_group.addAction(a)
            size_menu.addAction(a)

        fps_menu = menu.addMenu("渲染帧率")
        fps_group = QActionGroup(fps_menu)
        for fps in (30, 60, 100):
            a = QAction(f"{fps} FPS", fps_menu, checkable=True)
            a.setChecked(self.target_fps == fps)
            a.triggered.connect(lambda _=False, v=fps: self._set_fps(v))
            fps_group.addAction(a)
            fps_menu.addAction(a)

        screens = QApplication.screens()
        if len(screens) > 1:
            sc_menu = menu.addMenu("移动到屏幕")
            for i, sc in enumerate(screens):
                g = sc.geometry()
                a = QAction(f"屏幕 {i+1}: {sc.name()} ({g.width()}x{g.height()})", sc_menu, checkable=True)
                a.setChecked(self.active_screen_idx == i)
                a.triggered.connect(lambda _=False, idx=i: self._move_screen(idx))
                sc_menu.addAction(a)

        menu.addSeparator()
        for label, attr in [
            ("WASD 手动控制（M，需点击桌宠）", "wasd_control"),
            ("允许飞行", "flight_enabled"),
            ("自动漫步", "auto_walk"),
            ("随机小动作 / 自动打盹", "auto_act"),
            ("台词气泡", "show_bubbles"),
            ("窗口置顶", "on_top"),
        ]:
            a = QAction(label, menu, checkable=True)
            a.setChecked(getattr(self, attr))
            a.triggered.connect(lambda checked, k=attr: self._toggle_opt(k, checked))
            menu.addAction(a)

        menu.addSeparator()
        menu.addAction("回到右下角").triggered.connect(
            lambda: (self._exit_peek(), self.place_on_screen(self.active_screen_idx, reset_bottom_right=True))
        )
        menu.addAction("退出桌宠  (Esc)").triggered.connect(self._quit_app)
        menu.exec_(global_pos)
        if self._focus_after_menu:
            self.activateWindow()
            self.setFocus()
        self._focus_after_menu = False

    def _set_sprite_size(self, px: int) -> None:
        old_cx = self.pos_x + self.win_w * 0.5
        altitude = max(0., self._floor_pos_y() - self.pos_y)
        self.sprite_size = px
        self._update_metrics()
        self._rebuild_scaled_cache()
        self.resize(self.win_w, self.win_h)
        self.pos_x = old_cx - self.win_w * 0.5
        if self.state == "manual":
            self.pos_y = self._floor_pos_y() - altitude
        elif self.state == "peek_edge":
            self.pos_x = self._min_pos_x() if self.peek_side == "left" else self._max_pos_x()
            self.pos_y = min(self.pos_y, self._floor_pos_y())
        elif self.state not in ("fall", *MOTION):
            self.pos_y = self._floor_pos_y()
        self.pos_x = max(self._min_pos_x(), min(self._max_pos_x(), self.pos_x))
        self.move(int(round(self.pos_x)), int(round(self.pos_y)))
        self._save_config()

    def _set_fps(self, fps: int) -> None:
        self.target_fps = fps
        self._apply_fps()
        self.say(f"已切换到 {fps} FPS~", duration=1.8)
        self._save_config()

    def _move_screen(self, idx: int) -> None:
        self._exit_peek()
        self.place_on_screen(idx, reset_bottom_right=True)
        self._save_config()
        self._trigger_wave("搬家到这边啦~", duration=2.0)

    def _toggle_opt(self, attr: str, checked: bool) -> None:
        setattr(self, attr, checked)
        self._flight_option(attr, checked)
        if attr == "on_top":
            self._apply_window_flags(initial=False)
        elif attr == "show_bubbles" and not checked:
            self.bubble_life = 0.0
        elif attr == "work_glasses" and checked:
            self.say("戴上圆框小眼镜，认真陪你工作！", duration=2.4)
        elif attr == "follow_cursor" and checked:
            self.say("好耶，跟着你的鼠标晃悠咯~", duration=2.2)
        elif attr == "wasd_control":
            self._focus_after_menu = checked
        self._save_config()

    def _quit_app(self) -> None:
        self._save_config()
        self._leave_ride()
        if self.tray is not None:
            self.tray.hide()
        QApplication.quit()


def render_smoke_sheet(out_path: str) -> None:
    """Offscreen visual check of all 12 new/upgraded states + VFX."""
    app = QApplication.instance() or QApplication(sys.argv)
    pet = ShionPet(smoke_render=True)
    pet.sprite_size = 210
    pet._update_metrics()
    pet._rebuild_scaled_cache()
    pet.resize(pet.win_w, pet.win_h)

    scenarios = [
        ("Wave 挥手打招呼", lambda p: (setattr(p, "work_glasses", False), p._trigger_wave("早上好呀！一起加油~", 3.0), [p._tick(0.016) for _ in range(18)])),
        ("Watch + Glasses 专注陪护", lambda p: (setattr(p, "work_glasses", True), p.start_pomodoro("focus", 25 * 60), [p._tick(0.016) for _ in range(25)])),
        ("Peek Edge 屏幕探头", lambda p: (setattr(p, "work_glasses", False), setattr(p, "pomo_mode", None), p.do_peek("right", 10.0), [p._tick(0.016) for _ in range(28)])),
        ("Eat 鼓腮吃海苔饭团", lambda p: (p._exit_peek(), p.do_feed(), [p._tick(0.016) for _ in range(24)])),
        ("Tea + Steam 喝热茶提醒", lambda p: (setattr(p, "work_glasses", True), p.do_tea("喝口热茶休息一下吧~", 6.0), [p._spawn_steam() for _ in range(3)], [p._tick(0.016) for _ in range(30)])),
        ("Cheer + Confetti 加油打气", lambda p: (setattr(p, "work_glasses", False), p.do_cheer("专注完成！好棒！", 3.5), [p._tick(0.016) for _ in range(22)])),
        ("Dizzy 蚊香眼 + 金星", lambda p: (p.do_dizzy(3.2), [p._tick(0.016) for _ in range(24)])),
        ("Happy + Hearts 摸头开心", lambda p: (p.do_headpat(), [p._tick(0.016) for _ in range(22)])),
        ("Beg + Coin 讨钱抛币", lambda p: (p.do_beg(), p.do_coin_toss(), [p._tick(0.016) for _ in range(20)])),
        ("Cry + Cloud 穷神破防", lambda p: (p.do_tease_cry(), [p._tick(0.016) for _ in range(28)])),
        ("Sleep + zZ 抱猫打盹", lambda p: (p._set_state("sleep"), p.say("呼…晚安…", 3.0), [p._spawn_zzz() for _ in range(2)], [p._tick(0.016) for _ in range(24)])),
        ("Walk + Flip 散步镜像", lambda p: (p.do_start_walk(1.0), p.say("跟着你逛桌面~", 3.0), [p._tick(0.016) for _ in range(18)])),
    ]

    cols, rows = 4, 3
    cw, ch = 285, 305
    sheet = QPixmap(cols * cw, rows * ch)
    sheet.fill(QColor(34, 40, 52))
    sp = QPainter(sheet)
    sp.setRenderHint(QPainter.Antialiasing, True)
    tf = QFont()
    tf.setPointSize(10)
    tf.setBold(True)
    for idx, (title, setup) in enumerate(scenarios):
        pet.particles.clear()
        pet.coin_anim = None
        pet.raincloud_life = 0.0
        pet.dizzy_stars_life = 0.0
        pet.bubble_life = 0.0
        pet.pomo_mode = None
        pet.dragging = False
        pet.angle_deg = 0.0
        pet.v_angle = 0.0
        pet.squash_y = 1.0
        pet.v_squash = 0.0
        pet.facing_right = False
        setup(pet)

        tile = QPixmap(pet.win_w, pet.win_h)
        tile.fill(Qt.transparent)
        tp = QPainter(tile)
        pet._render_onto(tp)
        tp.end()

        r, c = divmod(idx, cols)
        x0, y0 = c * cw, r * ch
        sp.setPen(QPen(QColor(72, 82, 106), 1))
        sp.setBrush(QColor(42, 49, 64) if (r + c) % 2 == 0 else QColor(238, 242, 248))
        sp.drawRect(x0 + 4, y0 + 4, cw - 8, ch - 8)
        scaled = tile.scaled(cw - 14, ch - 36, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        sp.drawPixmap(x0 + (cw - scaled.width()) // 2, y0 + 6, scaled)
        sp.setFont(tf)
        sp.setPen(QColor(235, 240, 248) if (r + c) % 2 == 0 else QColor(36, 44, 62))
        sp.drawText(QRectF(x0 + 6, y0 + ch - 27, cw - 12, 22), Qt.AlignCenter, title)
    sp.end()
    sheet.save(out_path, "PNG")
    print("Saved v2 smoke render sheet:", out_path)


def main() -> int:
    if "--smoke-render" in sys.argv:
        idx = sys.argv.index("--smoke-render")
        out_path = sys.argv[idx + 1] if idx + 1 < len(sys.argv) else "/tmp/shion_v2_smoke.png"
        render_smoke_sheet(out_path)
        return 0

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(LOCK_PATH))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        print("Shion desktop pet is already running.")
        return 0

    pet = ShionPet(smoke_render=False)
    pet.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
