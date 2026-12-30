#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Tenshi Hinanawi (比那名居天子) 60/100 FPS Work-Companion Interactive Desktop Pet.

Inspired by shion-pet (https://github.com/star-plucking/shion-pet) and designed with
real-time two-way interaction with Yorigami Shion (依神紫苑) via pet_link.py.
"""

from __future__ import annotations

import datetime
import json
import math
import duo_scene as scene
import os
import random
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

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
        # Ensure Qt locates platform plugins even under non-ASCII paths (e.g. 杂项/tenshi、).
        os.environ.setdefault("QT_PLUGIN_PATH", str(_cand_plugins))
        os.environ.setdefault("QT_QPA_PLATFORM_PLUGIN_PATH", str(_cand_plugins / "platforms"))
        break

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
    QMessageBox,
    QSystemTrayIcon,
    QWidget,
)

from pet_link import (
    PeerSnapshot,
    PetLink,
    read_legacy_shion_status,
    spawn_detached,
    stop_legacy_shion,
)

APP_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
FRAMES_DIR = APP_DIR / "assets" / "frames"
CELESTIAL_DIR = APP_DIR / "assets" / "celestial"
ICON_PATH = APP_DIR / "assets" / "icon.png"
CONFIG_DIR = Path.home() / ".config" / "touhou_pets"
CONFIG_PATH = CONFIG_DIR / "tenshi_state.json"
LOCK_PATH = CONFIG_DIR / "tenshi_pet.lock"
SHION_BRIDGE_SCRIPT = Path(__file__).resolve().parent / "shion_bridge.py"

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
    "sit_smug",
    "dizzy",
    "wave",
    "eat",
    "tea",
    "cheer",
    "watch_1",
    "watch_2",
    "peek_edge",
    "sword_pose",
    "give_coin",
]

# Best-matching bespoke pose fallbacks for frames not yet generated in assets/frames/.
FRAME_FALLBACKS: Dict[str, Tuple[str, ...]] = {
    "walk_2": ("walk_1", "idle_1"),
    "drag_1": ("happy_2", "wave", "idle_1"),
    "drag_2": ("wave", "happy_2", "idle_1"),
    "sleep_1": ("idle_2", "idle_1"),
    "sleep_2": ("idle_2", "idle_1"),
    "cry_1": ("idle_2", "idle_1"),
    "cry_2": ("idle_1", "idle_2"),
    "sit_smug": ("happy_1", "idle_1"),
    "dizzy": ("idle_2", "idle_1"),
    "watch_1": ("idle_1",),
    "watch_2": ("watch_1", "idle_2", "idle_1"),
    "peek_edge": ("wave", "idle_1"),
    "sword_pose": ("cheer", "wave", "idle_1"),
    "give_coin": ("wave", "happy_1", "idle_1"),
}

LINES = {
    "startup": [
        "哼哼，天界太无聊啦，本小姐亲自来陪你咯！",
        "比那名居天子驾到~今天桌面由我罩着！",
        "呼啊…有意思的事情，让我看看你在忙什么？",
    ],
    "greet": [
        "干嘛呀？想请本小姐吃桃子吗？",
        "哼哼，随时可以叫我哦。",
        "有天人在旁边坐镇，效率肯定翻倍！",
        "要不要试试绯想之剑的气势？",
    ],
    "pat": [
        "喂、别随便碰天人的帽子啦…！",
        "哼…手感不错？那就勉强准你多摸两下。",
        "唔…其实还挺舒服的嘛…咳咳！",
        "再敢揉乱我的桃子帽子就用要石砸你哦！",
    ],
    "eat": [
        "唔姆唔姆！天界的桃子果然天下第一！",
        "好甜~算你懂事，本小姐心情大好！",
        "分紫苑一半的话，她一定会开心到哭吧。",
    ],
    "tea": [
        "呼…天界蜜桃茶配点心，这才叫生活嘛~",
        "你也别一直盯着屏幕了，喝口茶歇会儿！",
        "慢慢来啦，反正本小姐有的是时间。",
    ],
    "cheer": [
        "冲啊！这点小任务哪能难倒你！",
        "哼哼，本小姐给你加持天界的气运！",
        "好厉害嘛！不愧是被天人看中的人！",
    ],
    "sword": [
        "绯想之剑！斩断一切 bug 和坏心情——！",
        "谁敢欺负我和紫苑？先问问我手里的剑！",
        "看好了，这就是天人的真正气场！",
    ],
    "watch": [
        "唔…键盘敲得噼里啪啦的，挺像回事嘛。",
        "我就在这托腮看着你冲刺，可别摸鱼哦。",
        "要石借你当靠垫？开玩笑的啦~",
    ],
    "peek": [
        "（悄悄探头）还在写代码吗~？",
        "嘘…我来看看你有没有偷懒。",
        "嘿嘿，被发现啦！",
    ],
    "sit_smug": [
        "哼哼，这颗仙桃可是超甜的哦，想吃吗？",
        "（得意）紫苑快来看，我又摘了颗大桃子！",
        "坐着看凡间桌面也挺有趣的嘛。",
    ],
    "coin_ok": [
        "叮！运气爆棚！硬币闪闪发光~",
        "果然天人运气就是好，待会儿分给紫苑！",
        "好耶！又是一枚亮晶晶的硬币！",
    ],
    "coin_peach": [
        "哼哼，接住本小姐的天界好运！",
        "今天天象大吉，多赏你一颗大桃子！",
    ],
    "poke_cry": [
        "呜哇别戳啦！帽子要歪掉了！",
        "过分！我要告诉紫苑你欺负我！",
        "呜…天人也是会委屈的嘛…",
    ],
    "drag": [
        "咦？本小姐的要石还在下面呢！",
        "慢一点，帽子要飞啦～",
        "再荡一下！就一下哦。",
    ],
    "dizzy": [
        "呜…天旋地转…要石变成两个了…",
        "别晃啦…桃子都在头顶绕圈圈了…",
        "本小姐晕头转向了…停、停一下…",
    ],
    "sleep": [
        "呼哇…抱着要石眯一会儿，紫苑记得叫我…",
        "午睡时间到…梦里全是水蜜桃…",
    ],
    "wake": [
        "唔嗯…？刚才是谁在喊我？",
        "呼…睡饱啦，精神百倍！",
    ],
    "focus_start": [
        "专注时间开始！有我盯着，不许走神哦~",
        "坐好了！这轮冲刺本小姐全程陪护！",
    ],
    "focus_mid": [
        "过半啦！肩膀放松，继续保持这股气势~",
        "嗯哼，还挺认真的嘛，奖励你个赞！",
    ],
    "focus_done": [
        "专注完成！太棒了！撒花撒花~",
        "时间到！快起来伸懒腰，本小姐请你喝茶！",
    ],
    "cpu_busy": [
        "哇，风扇呼呼转起来了！在跑什么大招？加油！",
        "感受到炽热的斗气了！绯想之剑给你助威！",
    ],
    "break_remind": [
        "已经连续忙 50 分钟啦！快起来喝水活动活动~",
        "再强也不能一直盯着屏幕嘛，喝杯热茶歇五分钟！",
    ],
    "idle_chat": [
        "天界今天风和日丽，适合下凡找紫苑玩~",
        "不知道紫苑的破碗今天有没有又漏硬币…",
        "你要是无聊，就右键叫紫苑出来陪我们吧！",
        "这把绯想之剑可不是装饰品哦。",
    ],
}

# Scarlet-Weather Temperament Fortunes (绯想天气签)
FORTUNES = [
    ("快晴·大吉", "万里无云的大好运！做什么都顺风顺水！", "cheer", 2, 12),
    ("虹彩·中吉", "彩虹挂满天边，适合攻克难题或找紫苑吃桃！", "happy", 1, 8),
    ("晴岚·小吉", "微风正好，泡杯热茶稳步推进吧。", "tea", 1, 5),
    ("雾雨·末吉", "有点小迷雾，记得常保存文件别手滑哦。", "watch", 0, 2),
    ("骤雨·凶", "乌云好像飘过来了…快把钱包和桃子护好！", "cry", 0, -4),
    ("烈震·大凶", "哇要石震起来了！先深呼吸别冲动操作！", "dizzy", 0, -6),
]

CODE_EXTS = {".py", ".cpp", ".cc", ".c", ".h", ".hpp", ".rs", ".js", ".ts", ".tsx", ".go", ".sh", ".json", ".yaml", ".yml", ".toml"}
IMG_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp"}
DOC_EXTS = {".md", ".txt", ".pdf", ".doc", ".docx", ".csv"}


@dataclass
class Particle:
    kind: str  # heart, star, zzz, tear, petal, crumb, sparkle, drop, rain, steam, confetti, peach, coin, slash
    x: float
    y: float
    vx: float
    vy: float
    life: float
    max_life: float
    size: float
    angle: float = 0.0
    v_angle: float = 0.0
    color: Tuple[int, int, int] = (255, 130, 170)
    text: str = ""


class CpuMonitor:
    """Cross-platform privacy-safe CPU load reader (/proc/stat on Linux, loadavg on macOS)."""

    def __init__(self) -> None:
        self.prev_total = 0
        self.prev_idle = 0
        self.last_pct = 0.0
        self.cores = max(1, os.cpu_count() or 4)
        self._sample_linux()

    def _sample_linux(self) -> Optional[Tuple[int, int]]:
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
        s = self._sample_linux()
        if s is not None:
            total, idle = s
            dt = total - self.prev_total
            di = idle - self.prev_idle
            self.prev_total, self.prev_idle = total, idle
            if dt > 0:
                self.last_pct = max(0.0, min(100.0, 100.0 * (1.0 - di / dt)))
            return self.last_pct
        try:
            load1, _, _ = os.getloadavg()
            self.last_pct = max(0.0, min(100.0, (load1 / self.cores) * 100.0))
        except Exception:
            pass
        return self.last_pct


from pet_flight import FlightMixin, MOTION
from pet_animation import Breeze, drag_pose

class TenshiPet(FlightMixin, QWidget):
    """Frameless transparent animated Tenshi Hinanawi work-companion & Shion duo desktop pet."""

    def __init__(self, smoke_render: bool = False):
        super().__init__()
        self.smoke_render = smoke_render

        # Persisted settings & stats
        self.cfg = self._load_config()
        self._init_flight(True)
        self.mood: float = float(self.cfg.get("mood", 88.0))
        self.hunger: float = float(self.cfg.get("hunger", 82.0))
        self.coins: int = int(self.cfg.get("coins", 8))
        self.peaches: int = int(self.cfg.get("peaches", 5))
        self.sprite_size: int = int(self.cfg.get("sprite_size", 220))
        self.target_fps: int = int(self.cfg.get("target_fps", 60))
        self.auto_walk: bool = bool(self.cfg.get("auto_walk", True))
        self.auto_act: bool = bool(self.cfg.get("auto_act", True))
        self.auto_interact_shion: bool = bool(self.cfg.get("auto_interact_shion", True))
        self.show_bubbles: bool = bool(self.cfg.get("show_bubbles", True))
        self.on_top: bool = bool(self.cfg.get("on_top", True))
        self.watch_mode: bool = bool(self.cfg.get("watch_mode", True))
        self.follow_cursor: bool = bool(self.cfg.get("follow_cursor", False))
        self.work_glasses: bool = bool(self.cfg.get("work_glasses", False))
        self.celestial_outfit = bool(self.cfg.get("celestial_outfit", True))
        self.preview_frame = "idle_1"
        self.preferred_screen: int = int(self.cfg.get("screen", 0))

        self._wa_cache: Optional[QRectF] = None
        self._wa_cache_ts: float = 0.0

        # Canvas metrics
        self.pad_x = 0
        self.pad_top = 0
        self.pad_bottom = 0
        self.win_w = 0
        self.win_h = 0
        self.sprite_ground_offset = 0.0
        self._update_metrics()

        # Sprites
        self.raw_pixmaps: Dict[str, QPixmap] = {}
        self.resolved_frame: Dict[str, str] = {}
        self.custom_frames: set = set()
        self.cache_left: Dict[str, QPixmap] = {}
        self.cache_right: Dict[str, QPixmap] = {}
        self.breeze = Breeze(APP_DIR / "assets" / "breeze")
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
        self.next_petal_time = random.uniform(0.7, 1.8)

        # Blink timers
        self.is_blinking = False
        self.blink_stage = 0
        self.blink_timer = random.uniform(1.9, 4.0)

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

        # Walk-to-target callback (used heavily for walking over to Shion!)
        self.walk_target_x: Optional[float] = None
        self.walk_on_arrive: Optional[Callable[[], None]] = None
        self.walk_together_peer = False

        # Peek edge state
        self.peek_side = "right"
        self.peek_saved_x = self.pos_x
        self.peek_saved_y = self.pos_y
        self.peek_progress = 0.0

        # Pomodoro & Work-watching state
        self.pomo_mode: Optional[str] = None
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
        self.sword_aura_life = 0.0

        # Peer-to-peer Shion link
        self.link: Optional[PetLink] = None
        self.next_auto_shion_interact = random.uniform(18.0, 32.0)
        self.shion_comfort_cooldown = 0.0
        self.legacy_shion_notice_cooldown = 8.0
        self._last_shion_seen = False
        if not self.smoke_render:
            self.link = PetLink("tenshi", "比那名居天子", on_event=self._on_peer_event)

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

        # Startup greeting
        self._trigger_wave(self._time_greeting(), duration=3.2)

        # Main tick loop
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
            QTimer.singleShot(400, self._push_beacon_now)

    # ------------------------------------------------------------------ setup
    def _time_greeting(self) -> str:
        hr = datetime.datetime.now().hour
        if 5 <= hr < 11:
            return "早安呀！今天天界也是大晴天，一起加油~"
        if 11 <= hr < 14:
            return "午安！记得吃午饭，本小姐先啃颗仙桃！"
        if 14 <= hr < 18:
            return "下午好呀！无聊的话把紫苑也叫出来玩嘛~"
        if 18 <= hr < 23:
            return "晚上好！辛苦一天了，本小姐陪你收尾！"
        return "夜深啦…天人都要困了，快早点休息嘛。"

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
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            data = {
                "mood": round(self.mood, 1),
                "hunger": round(self.hunger, 1),
                "coins": self.coins,
                "peaches": self.peaches,
                "sprite_size": self.sprite_size,
                "target_fps": self.target_fps,
                "auto_walk": self.auto_walk,
                "flight_enabled": self.flight_enabled,
                "wasd_control": self.wasd_control,
                "auto_act": self.auto_act,
                "auto_interact_shion": self.auto_interact_shion,
                "show_bubbles": self.show_bubbles,
                "on_top": self.on_top,
                "watch_mode": self.watch_mode,
                "follow_cursor": self.follow_cursor,
                "work_glasses": self.work_glasses,
                "celestial_outfit": self.celestial_outfit,
                "screen": self.active_screen_idx,
            }
            tmp = CONFIG_PATH.with_suffix(".tmp")
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, CONFIG_PATH)
        except Exception:
            pass

    def _save_and_decay(self) -> None:
        self.hunger = max(15.0, self.hunger - 0.45)
        self.mood = max(20.0, self.mood - (0.40 if self.hunger < 30 else 0.10))
        # 天界偶尔长新桃子！
        if self.peaches < 9 and random.random() < 0.18:
            self.peaches += 1
        self._save_config()

    def _update_metrics(self) -> None:
        s = self.sprite_size
        self.pad_x = max(78, int(round(s * 0.46)))
        self.pad_top = max(124, int(round(s * 0.58)))
        self.pad_bottom = 4
        self.win_w = s + self.pad_x * 2
        self.win_h = s + self.pad_top + self.pad_bottom
        self.sprite_ground_offset = float(self.win_h - 4)

    def _load_sprites(self) -> None:
        # Load a complete costume or fall back as a set. Never mix two sets
        # during a blink or leave stale frames after a live costume switch.
        self.raw_pixmaps.clear()
        self.resolved_frame.clear()
        if self.celestial_outfit:
            frames = {name: QPixmap(str(CELESTIAL_DIR / f"tenshi_{name}.png"))
                      for name in [*FRAME_NAMES, "ride", "ride_blink", "walk_pass", "peek_blink", "duo_flight"]}
            if all(not pm.isNull() and pm.width() == pm.height() == 512 for pm in frames.values()):
                self.raw_pixmaps.update(frames)
                self.custom_frames = set(frames)
                self.resolved_frame.update({name: name for name in frames})
                return
            self.celestial_outfit = False
        loaded: Dict[str, QPixmap] = {}
        for name in FRAME_NAMES:
            p = FRAMES_DIR / f"tenshi_{name}.png"
            if p.exists():
                pm = QPixmap(str(p))
                if not pm.isNull():
                    loaded[name] = pm
        if "idle_1" not in loaded:
            raise FileNotFoundError(f"Missing master sprite frame: {FRAMES_DIR / 'tenshi_idle_1.png'}")
        self.custom_frames = set(loaded.keys())
        missing: List[str] = []
        for name in FRAME_NAMES:
            if name in loaded:
                self.raw_pixmaps[name] = loaded[name]
                self.resolved_frame[name] = name
                continue
            missing.append(name)
            picked = "idle_1"
            for cand in FRAME_FALLBACKS.get(name, ("idle_1",)):
                if cand in loaded:
                    picked = cand
                    break
            self.raw_pixmaps[name] = loaded[picked]
            self.resolved_frame[name] = picked
        if missing:
            print(f"[TenshiPet] Loaded {len(self.custom_frames)}/{len(FRAME_NAMES)} custom frames; smart fallback active for: {', '.join(missing)}")

        # Extra actions are also available when using the legacy outfit.
        for name in ("peek_edge", "peek_blink", "ride", "ride_blink", "duo_flight"):
            pm = QPixmap(str(CELESTIAL_DIR / f"tenshi_{name}.png"))
            if not pm.isNull():
                self.raw_pixmaps[name] = pm
                self.resolved_frame[name] = name
                self.custom_frames.add(name)

    def _rebuild_scaled_cache(self) -> None:
        s = self.sprite_size
        self.cache_left.clear()
        self.cache_right.clear()
        self.peek_frames = {}
        for name, pm in self.raw_pixmaps.items():
            scaled = pm.scaled(s, s, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.cache_left[name] = scaled
            img = scaled.toImage().mirrored(True, False)
            self.cache_right[name] = QPixmap.fromImage(img)
            if name in ("peek_edge", "peek_blink"):
                # The new pose occupies 370 source pixels above the stone.
                size = round(s * 430 / 370)
                peek = pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self.peek_frames[name, False] = peek
                self.peek_frames[name, True] = QPixmap.fromImage(peek.toImage().mirrored(True, False))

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
        icon = QIcon(self.raw_pixmaps["idle_1"]) if self.celestial_outfit else QIcon(str(ICON_PATH))
        tray = QSystemTrayIcon(icon, self)
        tray.setToolTip("比那名居天子 桌宠 · 紫苑双人互动版")
        tray.activated.connect(self._on_tray_activated)
        menu = QMenu()
        menu.addAction("唤出天子").triggered.connect(self._summon)
        menu.addAction("唤出紫苑一起互动 (双人模式)").triggered.connect(self.launch_shion_duo)
        menu.addSeparator()
        for label, fn in [
            ("随机与紫苑互动", self.interact_with_shion_random),
            ("请紫苑吃仙桃", lambda: self.interact_with_shion("share_peach")),
            ("塞给紫苑硬币", lambda: self.interact_with_shion("give_coin")),
            ("和紫苑开茶会", lambda: self.interact_with_shion("tea_party")),
            ("开始番茄专注 25 分钟 (双人同步)", lambda: self.start_pomodoro("focus", 25 * 60, sync_peer=True)),
            ("绯想之剑！", self.do_sword),
            ("摸摸头", self.do_headpat),
            ("喂天界仙桃", self.do_feed),
            ("天象运势签", self.do_fortune),
            ("抱要石睡觉 / 唤醒", self.toggle_sleep),
        ]:
            menu.addAction(label).triggered.connect(fn)
        menu.addSeparator()
        menu.addAction("退出天子桌宠").triggered.connect(self._quit_app)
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
        self._trigger_wave("本小姐在这里呢~", duration=2.2)

    # ------------------------------------------------------------ screen math
    def _clamp_screen_idx(self, idx: int) -> int:
        screens = QApplication.screens()
        if not screens:
            return 0
        return max(0, min(len(screens) - 1, idx))

    def _read_x11_workarea(self) -> Optional[QRectF]:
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
        return avail.top() + avail.height() - self.win_h

    def _min_pos_x(self, screen_idx: Optional[int] = None) -> float:
        return self._screen_avail(screen_idx).left()

    def _max_pos_x(self, screen_idx: Optional[int] = None) -> float:
        avail = self._screen_avail(screen_idx)
        return avail.left() + avail.width() - self.win_w

    def place_on_screen(self, idx: int, reset_bottom_right: bool = False, offset_from_right: float = 0.0) -> None:
        if getattr(self, "state", "") in (*MOTION, "peek_edge"):
            self._leave_ride()
            self.wasd_keys.clear()
            self._set_state("manual" if self.wasd_control else "idle")
        self.active_screen_idx = self._clamp_screen_idx(idx)
        if reset_bottom_right:
            self.pos_x = max(
                self._min_pos_x(self.active_screen_idx),
                self._max_pos_x(self.active_screen_idx) - offset_from_right,
            )
        else:
            self.pos_x = max(
                self._min_pos_x(self.active_screen_idx),
                min(self._max_pos_x(self.active_screen_idx), self.pos_x),
            )
        self.pos_y = self._floor_pos_y(self.active_screen_idx)
        self.vx = 0.0
        self.vy = 0.0
        self.move(int(round(self.pos_x)), int(round(self.pos_y)))

    # ------------------------------------------------------------ IPC / Shion
    def _make_snapshot(self) -> PeerSnapshot:
        return PeerSnapshot(
            pet_id="tenshi",
            display_name="比那名居天子",
            pid=os.getpid(),
            port=self.link.port if self.link else 0,
            screen=self.active_screen_idx,
            x=self.pos_x,
            y=self.pos_y,
            w=self.win_w,
            h=self.win_h,
            center_x=self.pos_x + self.win_w * 0.5,
            floor_y=self._floor_pos_y(self.active_screen_idx),
            sprite_size=self.sprite_size,
            state=self.state,
            facing_right=self.facing_right,
            mood=self.mood,
            hunger=self.hunger,
            coins=self.coins,
            pomo_mode=self.pomo_mode,
            pomo_remaining=self.pomo_remaining,
            extra={"peaches": self.peaches, "celestial_outfit": self.celestial_outfit,
                   "flight_enabled": self.flight_enabled, "wasd_control": self.wasd_control,
                   "ride_token": self.ride_token,
                   "frame": self._current_frame_name()},
        )

    def _push_beacon_now(self) -> None:
        if self.link:
            self.link.poll(self._make_snapshot(), force_beacon=True)

    def _shion_peer(self) -> Optional[PeerSnapshot]:
        return self.link.get_peer("shion") if self.link else None

    def _pair_stand_pos(self, peer: PeerSnapshot) -> Tuple[float, bool]:
        """Compute ideal pos_x next to Shion (without overlapping) and facing_right toward her."""
        avail = self._screen_avail(self.active_screen_idx)
        my_cx = self.pos_x + self.win_w * 0.5
        sep = (self.sprite_size + peer.sprite_size) * 0.56
        # Prefer standing on the side we are currently on, clamped inside screen
        left_cx = peer.center_x - sep
        right_cx = peer.center_x + sep
        if my_cx <= peer.center_x:
            cand = left_cx if left_cx - self.win_w * 0.5 >= avail.left() - 20 else right_cx
        else:
            cand = right_cx if right_cx + self.win_w * 0.5 <= avail.right() + 20 else left_cx
        target_pos_x = max(self._min_pos_x(), min(self._max_pos_x(), cand - self.win_w * 0.5))
        face_right = (target_pos_x + self.win_w * 0.5) < peer.center_x
        return target_pos_x, face_right

    def _face_peer(self, peer: PeerSnapshot) -> None:
        my_cx = self.pos_x + self.win_w * 0.5
        self.facing_right = my_cx < peer.center_x

    def _walk_to_peer_then(self, peer: PeerSnapshot, on_arrive: Callable[[], None], max_dur: float = 7.0) -> None:
        self._exit_peek()
        if peer.screen != self.active_screen_idx:
            self.active_screen_idx = self._clamp_screen_idx(peer.screen)
            self.pos_y = self._floor_pos_y(self.active_screen_idx)
        target_x, face_right = self._pair_stand_pos(peer)
        if abs(target_x - self.pos_x) <= 26.0:
            self.facing_right = face_right
            self.walk_target_x = None
            self.walk_on_arrive = None
            on_arrive()
            return
        self.walk_dir = 1.0 if target_x > self.pos_x else -1.0
        self.facing_right = self.walk_dir > 0
        self.walk_target_x = target_x
        self.walk_on_arrive = on_arrive
        self.walk_phase = 0.0
        self._set_state("walk", max_dur)

    def _spawn_throw_to_peer(self, kind: str, peer: PeerSnapshot) -> None:
        """Visual projectile particle flung from Tenshi toward Shion's window direction."""
        side = 1.0 if peer.center_x >= (self.pos_x + self.win_w * 0.5) else -1.0
        self.particles.append(
            Particle(
                kind=kind,
                x=self.win_w * 0.5 + side * self.sprite_size * 0.14,
                y=self.pad_top + self.sprite_size * 0.48,
                vx=side * random.uniform(210, 260),
                vy=-170.0,
                life=0.0,
                max_life=0.72,
                size=self.sprite_size * 0.11,
                v_angle=side * 420.0,
                color=(255, 168, 178) if kind == "peach" else (255, 212, 68),
            )
        )

    def launch_shion_duo(self) -> None:
        """Launch interactive Shion bridge cleanly, handling unmodified standalone Shion if open."""
        if self._shion_peer() is not None:
            self.interact_with_shion("greet_pair")
            return
        if not getattr(sys, "frozen", False) and not SHION_BRIDGE_SCRIPT.exists():
            self.say("找不到紫苑互动桥接脚本 shion_bridge.py 啦！", duration=3.5)
            return
        legacy = read_legacy_shion_status()
        if legacy is not None:
            ans = QMessageBox.question(
                self,
                "切换为互动版紫苑",
                f"检测到原版「{legacy['name']}」正在运行（心情 {int(legacy['mood'])}，饱食 {int(legacy['hunger'])}，硬币 {legacy['coins']}）。\n\n"
                "原版暂不支持跨进程互动。要温和关闭原版，并启动可与天子双人互动的紫苑吗？（存档完全共用！）",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes,
            )
            if ans != QMessageBox.Yes:
                self.say("好嘛，那我就远远看着紫苑好了~", duration=3.0)
                return
            stop_legacy_shion(timeout=2.5)
        try:
            if getattr(sys, "frozen", False):
                spawn_detached([sys.executable, "--shion-bridge"])
            else:
                spawn_detached([sys.executable, str(SHION_BRIDGE_SCRIPT)], cwd=APP_DIR)
            # Make room on the right for Shion if Tenshi is hugging the right corner
            if self.pos_x > self._max_pos_x() - self.sprite_size * 0.9:
                self.place_on_screen(
                    self.active_screen_idx,
                    reset_bottom_right=True,
                    offset_from_right=self.sprite_size * 1.15,
                )
            self._trigger_wave("紫苑~快过来陪本小姐玩呀！", duration=3.0)
        except Exception as exc:
            self.say(f"唤出紫苑失败了：{exc}", duration=4.0)

    def interact_with_shion_random(self) -> None:
        peer = self._shion_peer()
        if peer is None:
            self.launch_shion_duo()
            return
        if peer.hunger < 45:
            choice = "share_peach"
        elif peer.coins < 4:
            choice = "give_coin"
        elif peer.state == "cry":
            choice = "comfort_cry"
        else:
            choice = random.choice([
                "greet_pair",
                "share_peach",
                "give_coin",
                *scene.KINDS,
                "tea_party",
                "headpat_peer",
                "cheer_together",
                *(["keystone_tease"] if self.flight_enabled and peer.extra.get("flight_enabled") else []),
            ])
        self.interact_with_shion(choice)

    def interact_with_shion(self, kind: str) -> None:
        peer = self._shion_peer()
        if peer is None:
            legacy = read_legacy_shion_status()
            if legacy is not None:
                self.say("原版紫苑没开互动通道哦~右键点「切换为互动版紫苑」就能一起玩啦！", duration=4.2)
            else:
                self.launch_shion_duo()
            return

        self.idle_since_interact = 0.0
        self.next_auto_shion_interact = random.uniform(28.0, 48.0)

        if kind in scene.KINDS:
            scene.request(self, peer, kind)
            return
        if kind == "keystone_tease":
            self._request_ride(peer)
            return

        def run_action() -> None:
            p_now = self._shion_peer()
            if p_now is None or not self.link:
                return
            self._face_peer(p_now)
            if kind == "greet_pair":
                self._set_state("wave", 2.8)
                self.say("紫苑~下凡来看你啦！今天过得怎么样？", duration=3.0)
                self._spawn_sparkles(6, (255, 210, 110))
                self.link.send_event("greet_pair", "shion", {"from_cx": self.pos_x + self.win_w * 0.5})
            elif kind == "share_peach":
                self.peaches = max(1, self.peaches - 1)
                self._set_state("sit_smug", 3.4)
                self.say("给！天界特产大仙桃，快张嘴吃掉！", duration=3.1)
                self._spawn_throw_to_peer("peach", p_now)
                self.mood = min(100.0, self.mood + 6.0)
                self._save_config()
                QTimer.singleShot(480, lambda: self.link and self.link.send_event("share_peach", "shion", {}))
            elif kind == "give_coin":
                if self.coins > 0:
                    self.coins -= 1
                self._set_state("give_coin", 3.2)
                cursed = random.random() < 0.15  # 天子幸运加成：85% 稳稳接住！
                self.say("拿好咯，本小姐赏你的零花钱！" if not cursed else "接稳啊，这次别再从洞里漏啦！", duration=3.0)
                self._spawn_throw_to_peer("coin", p_now)
                self._save_config()
                QTimer.singleShot(520, lambda: self.link and self.link.send_event("give_coin", "shion", {"cursed": cursed}))
            elif kind == "tea_party":
                self.do_tea("难得陪你喝热茶，歇五分钟嘛~", duration=8.0)
                self.link.send_event("tea_party", "shion", {"duration": 8.0})
            elif kind == "headpat_peer":
                self._set_state("happy", 3.0)
                self.say("乖啦乖啦，有本小姐罩着你怕什么！", duration=3.0)
                self._spawn_hearts(5)
                self.link.send_event("headpat_peer", "shion", {})
            elif kind == "cheer_together":
                self.do_cheer("最强搭档登场！一起加油冲冲冲！", duration=3.8)
                self.link.send_event("cheer_together", "shion", {})
            elif kind == "sleep_together":
                self._set_state("sleep", 0.0)
                self.say("这里晒太阳正好，旁边的位置就让给你吧。", duration=3.4)
                self.link.send_event("sleep_together", "shion", {})
            elif kind == "comfort_cry":
                self.do_sword("喂，谁允许你欺负本小姐的搭档了？", duration=3.4)
                QTimer.singleShot(550, lambda: self.link and self.link.send_event("comfort_cry", "shion", {}))
            elif kind == "walk_together":
                avail = self._screen_avail()
                direction = 1.0 if self.pos_x < avail.center().x() else -1.0
                dur = random.uniform(4.5, 6.5)
                self.do_start_walk(direction)
                self.state_duration = dur
                self.say("走走走，陪本小姐巡视桌面去！", duration=2.8)
                self.link.send_event("walk_together", "shion", {"dir": direction, "dur": dur})

        if kind in ("comfort_cry",):
            self._walk_to_peer_then(peer, run_action, max_dur=5.0)
        else:
            self._walk_to_peer_then(peer, run_action, max_dur=7.5)

    def _on_peer_event(self, kind: str, sender: str, payload: Dict[str, Any]) -> None:
        if sender == "panel":
            if kind == "panel_command":
                self._handle_panel_command(payload)
            return
        if sender != "shion":
            return
        if scene.receive(self, self._shion_peer(), kind, payload):
            return
        if self._ride_event(kind, payload):
            return
        self.idle_since_interact = 0.0
        peer = self._shion_peer()
        if peer:
            self._face_peer(peer)

        if kind == "greet_pair":
            self._set_state("wave", 2.8)
            self.say("你来得正好！我刚想到一个有趣的主意。", duration=3.0)
            self._spawn_sparkles(5, (255, 195, 130))
        elif kind == "hello_arrival":
            self._set_state("happy", 3.0)
            self._spawn_hearts(4)
            self.say("紫苑你终于来啦！快坐本小姐旁边！", duration=3.2)
        elif kind == "coin_result":
            cursed = bool(payload.get("cursed", False))
            if cursed:
                self._set_state("dizzy", 2.8)
                self.dizzy_stars_life = 2.6
                self.say("……紫苑，你那个破碗到底什么时候补啊！", duration=3.5)
            else:
                self._set_state("happy", 2.6)
                self.mood = min(100.0, self.mood + 6.0)
                self._spawn_sparkles(6, (255, 220, 80))
                self.say("哼哼！看吧，本小姐的天界好运灵得很！", duration=3.2)
        elif kind == "headpat_peer":
            self.do_headpat()
            self.say("喂！天人的脑袋可不能随便摸……算了，就这一次。", duration=3.2)
        elif kind == "tea_party":
            dur = float(payload.get("duration", 8.0))
            self.do_tea("好呀~一起喝杯热茶慢慢聊！", duration=dur)
        elif kind == "cheer_together":
            self.do_cheer("嗯！我们俩联手天下无敌！", duration=3.6)
        elif kind == "sleep_together":
            self._set_state("sleep", 0.0)
            self.say("唔…那我也抱着要石靠着你睡啦…", duration=3.2)
        elif kind == "drag_near":
            self._set_state("happy", 2.8)
            self._spawn_hearts(4)
            self.say("哇！紫苑突然凑这么近干嘛呀~", duration=2.8)
        elif kind == "pomo_sync":
            mode = str(payload.get("mode", "focus"))
            secs = float(payload.get("seconds", 25 * 60))
            self.start_pomodoro(mode, secs, sync_peer=False)
        elif kind == "pomo_stop":
            self.stop_pomodoro(sync_peer=False)
        elif kind == "say_reply":
            text = str(payload.get("text", ""))
            st = str(payload.get("state", ""))
            if st == "happy":
                self._set_state("happy", 2.6)
                self._spawn_hearts(3)
            elif st == "smug":
                self._set_state("sit_smug", 3.0)
            elif st == "sword":
                self.do_sword(text, duration=3.0)
                return
            if text:
                self.say(text, duration=float(payload.get("duration", 3.2)))

    def _handle_panel_command(self, payload: Dict[str, Any]) -> None:
        op = str(payload.get("op", ""))
        if op == "set_option":
            attr = str(payload.get("attr", ""))
            if attr in {
                "flight_enabled", "wasd_control",
                "auto_walk",
                "auto_act",
                "auto_interact_shion",
                "show_bubbles",
                "on_top",
                "watch_mode",
                "follow_cursor",
                "work_glasses",
                "celestial_outfit",
            }:
                self._toggle_opt(attr, bool(payload.get("value", False)))
        elif op == "preview":
            frame = str(payload.get("frame", ""))
            if frame in self.custom_frames and not self.dragging:
                self._reset_pose()
                if frame == "peek_edge":
                    self.do_peek(duration=8.0)
                    self.bubble_life = 0.0
                else:
                    self.preview_frame = frame
                    self._set_state("art_preview", 8.0)
        elif op == "action":
            name = str(payload.get("name", ""))
            self.idle_since_interact = 0.0
            actions = {
                "wave": self._trigger_wave,
                "headpat": self.do_headpat,
                "feed": self.do_feed,
                "tea": self.do_tea,
                "cheer": self.do_cheer,
                "sword": self.do_sword,
                "ride": self.do_flight,
                "idle": self._reset_pose,
                "watch": self.do_watch,
                "peek": self.do_peek,
                "fortune": self.do_fortune,
                "coin": self.do_coin_toss,
                "sit_smug": self.do_sit_smug,
                "sleep": self.toggle_sleep,
                "walk": self.do_start_walk,
                "dizzy": lambda: self.do_dizzy(3.2),
                "tease_cry": self.do_tease_cry,
            }
            fn = actions.get(name)
            if fn is not None:
                fn()
        elif op == "interact":
            self.idle_since_interact = 0.0
            kind = str(payload.get("kind", ""))
            if kind == "random":
                self.interact_with_shion_random()
            elif kind in {
                "greet_pair",
                "share_peach",
                "give_coin",
                *scene.KINDS,
                "tea_party",
                "headpat_peer",
                "cheer_together",
                "sleep_together",
                "comfort_cry",
                "keystone_tease",
                "walk_together",
            }:
                self.interact_with_shion(kind)
        elif op == "pomodoro":
            action = str(payload.get("action", ""))
            if action == "start":
                mode = str(payload.get("mode", "focus"))
                try:
                    seconds = float(payload.get("seconds", 25 * 60))
                except (TypeError, ValueError):
                    return
                self.start_pomodoro(mode, seconds, sync_peer=True)
            elif action == "stop":
                self.stop_pomodoro(sync_peer=True)
        elif op == "quit":
            QTimer.singleShot(0, self._quit_app)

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
        self.walk_target_x = None
        self.walk_on_arrive = None
        self._set_state("wave", duration)
        self.vx = 0.0
        self.v_squash = -3.8
        self.say(line or random.choice(LINES["greet"]), duration=max(2.6, duration))
        self._spawn_sparkles(count=5, color=(255, 200, 120))

    def do_headpat(self) -> None:
        self._exit_peek()
        self.walk_target_x = None
        self.walk_on_arrive = None
        self.idle_since_interact = 0.0
        self.mood = min(100.0, self.mood + 9.0)
        self._set_state("happy", 2.8)
        self.vx = 0.0
        self.v_squash = -4.2
        self.say(random.choice(LINES["pat"]), duration=3.0)
        self._spawn_hearts(6)

    def do_feed(self) -> None:
        self._exit_peek()
        self.walk_target_x = None
        self.walk_on_arrive = None
        self.idle_since_interact = 0.0
        self.hunger = min(100.0, self.hunger + 24.0)
        self.mood = min(100.0, self.mood + 7.0)
        self._set_state("eat", 3.4)
        self.vx = 0.0
        self.say(random.choice(LINES["eat"]), duration=3.0)
        self._save_config()

    def do_tea(self, line: Optional[str] = None, duration: float = 6.0) -> None:
        self._exit_peek()
        self.walk_target_x = None
        self.walk_on_arrive = None
        self.idle_since_interact = 0.0
        self.mood = min(100.0, self.mood + 5.0)
        self._set_state("tea", duration)
        self.vx = 0.0
        self.say(line or random.choice(LINES["tea"]), duration=3.6)

    def do_cheer(self, line: Optional[str] = None, duration: float = 3.5) -> None:
        self._exit_peek()
        self.walk_target_x = None
        self.walk_on_arrive = None
        self.idle_since_interact = 0.0
        self._set_state("cheer", duration)
        self.vx = 0.0
        self.v_squash = -4.5
        self.say(line or random.choice(LINES["cheer"]), duration=3.2)
        self._spawn_confetti(16)

    def do_sword(self, line: Optional[str] = None, duration: float = 3.2) -> None:
        self._exit_peek()
        self.walk_target_x = None
        self.walk_on_arrive = None
        self.idle_since_interact = 0.0
        self.mood = min(100.0, self.mood + 6.0)
        self._set_state("sword_pose", duration)
        self.sword_aura_life = duration
        self.vx = 0.0
        self.v_squash = -4.0
        self.say(line or random.choice(LINES["sword"]), duration=3.2)
        self._spawn_sparkles(10, (255, 195, 78))

    def do_watch(self, line: Optional[str] = None, duration: float = 18.0) -> None:
        self._exit_peek()
        self.walk_target_x = None
        self.walk_on_arrive = None
        self.idle_since_interact = 0.0
        self._set_state("watch", duration)
        self.vx = 0.0
        self.v_squash = 2.0
        self.say(line or random.choice(LINES["watch"]), duration=3.2)

    def do_peek(self, side: Optional[str] = None, duration: float = 10.0) -> None:
        self.walk_target_x = None
        self.walk_on_arrive = None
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
        if self.peek_side == "right":
            self.facing_right = False
            self.pos_x = avail.left() + avail.width() - self.win_w
        else:
            self.facing_right = True
            self.pos_x = avail.left()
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

    def _reset_pose(self) -> None:
        self._exit_peek()
        self.walk_target_x = self.walk_on_arrive = None
        self.walk_together_peer = False
        self.vx = self.vy = 0.0
        self.idle_since_interact = 0.0
        self.next_auto_action = 9.0
        self.sword_aura_life = self.raincloud_life = self.dizzy_stars_life = 0.0
        self.bubble_life = 0.0
        self._set_state("watch" if self.pomo_mode == "focus" else "idle")


    def do_sit_smug(self) -> None:
        self._exit_peek()
        self.walk_target_x = None
        self.walk_on_arrive = None
        self.idle_since_interact = 0.0
        self._set_state("sit_smug", 10.0)
        self.vx = 0.0
        self.v_squash = 2.6
        self.say(random.choice(LINES["sit_smug"]), duration=3.4)
        self._spawn_sparkles(count=5, color=(255, 175, 185))

    def do_coin_toss(self) -> None:
        peer = self._shion_peer()
        if peer is not None and abs(peer.center_x - (self.pos_x + self.win_w * 0.5)) < self.sprite_size * 3.0:
            self.interact_with_shion("give_coin")
            return
        self._exit_peek()
        self.idle_since_interact = 0.0
        self._set_state("give_coin", 1.2)
        self.coin_anim = {"t": 0.0, "dur": 0.85, "resolved": False}
        self.say("接好啦，看天人的好运气！", duration=1.5)

    def do_fortune(self) -> None:
        self._exit_peek()
        self.idle_since_interact = 0.0
        rank, msg, st, coin_delta, mood_delta = random.choice(FORTUNES)
        self.coins = max(0, self.coins + coin_delta)
        self.mood = max(5.0, min(100.0, self.mood + mood_delta))
        if coin_delta > 0:
            self.peaches = min(12, self.peaches + 1)
        self._save_config()
        full = f"【{rank}】{msg}" + (f" (硬币 +{coin_delta}, 仙桃 +1)" if coin_delta > 0 else "")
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
        self.walk_target_x = None
        self.walk_on_arrive = None
        self.idle_since_interact = 0.0
        self.mood = max(5.0, self.mood - 6.0)
        self._set_state("cry", 3.6)
        self.vx = 0.0
        self.raincloud_life = 3.8
        self.say(random.choice(LINES["poke_cry"]), duration=3.4)

    def do_dizzy(self, duration: float = 3.2) -> None:
        self._exit_peek()
        self.walk_target_x = None
        self.walk_on_arrive = None
        self._set_state("dizzy", duration)
        self.dizzy_stars_life = duration
        self.vx = 0.0
        self.v_squash = 4.0
        self.say(random.choice(LINES["dizzy"]), duration=2.8)

    def do_start_walk(self, direction: Optional[float] = None) -> None:
        self._exit_peek()
        self.walk_target_x = None
        self.walk_on_arrive = None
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
        self.walk_target_x = None
        self.walk_on_arrive = None
        self.idle_since_interact = 0.0
        if self.state == "sleep":
            self._trigger_wave(random.choice(LINES["wake"]), duration=2.0)
        else:
            self._set_state("sleep", 0.0)
            self.vx = 0.0
            self.say(random.choice(LINES["sleep"]), duration=3.4)

    def start_pomodoro(self, mode: str, seconds: float, sync_peer: bool = True) -> None:
        self._exit_peek()
        self.walk_target_x = None
        self.walk_on_arrive = None
        self.pomo_mode = mode
        self.pomo_total = seconds
        self.pomo_remaining = seconds
        self.pomo_mid_said = False
        if mode == "focus":
            self.do_watch(random.choice(LINES["focus_start"]), duration=0.0)
        else:
            self.do_tea("休息时间到！喝杯蜜桃茶伸个懒腰吧~", duration=0.0)
        if sync_peer and self.link and self._shion_peer() is not None:
            self.link.send_event("pomo_sync", "shion", {"mode": mode, "seconds": seconds})

    def stop_pomodoro(self, sync_peer: bool = True) -> None:
        if self.pomo_mode is not None:
            self.pomo_mode = None
            self.pomo_remaining = 0.0
            self._trigger_wave("好嘛，专注计时就先停下咯~", duration=2.2)
            if sync_peer and self.link and self._shion_peer() is not None:
                self.link.send_event("pomo_stop", "shion", {})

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
            spd = random.uniform(28, 68)
            rx = self.sprite_size * random.uniform(0.28, 0.44)
            ry = self.sprite_size * random.uniform(0.22, 0.36)
            self.particles.append(
                Particle(
                    kind="sparkle",
                    x=cx + math.cos(ang) * rx,
                    y=cy - self.sprite_size * 0.08 + math.sin(ang) * ry,
                    vx=math.cos(ang) * spd,
                    vy=math.sin(ang) * spd - 20,
                    life=0.0,
                    max_life=random.uniform(0.55, 0.95),
                    size=random.uniform(6, 10),
                    color=color,
                )
            )

    def _spawn_confetti(self, count: int = 16) -> None:
        cx = self.win_w * 0.5
        cy = self.pad_top + self.sprite_size * 0.22
        palette = [
            (255, 108, 148),
            (255, 212, 72),
            (92, 185, 255),
            (152, 224, 132),
            (255, 148, 92),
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
                color=(255, 162, 130),
                text=random.choice(["z", "Z"]),
            )
        )

    def _spawn_tear(self) -> None:
        cx = self.win_w * 0.5
        cy = self.pad_top + self.sprite_size * 0.42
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
                    color=(245, 224, 215),
                )
            )

    def _spawn_petal(self) -> None:
        """Ambient scarlet-peach blossom petal drifting softly around the celestial princess."""
        cx = self.win_w * 0.5
        side = random.choice([-1.0, 1.0])
        self.particles.append(
            Particle(
                kind="petal",
                x=cx + side * self.sprite_size * random.uniform(0.18, 0.42),
                y=self.pad_top + self.sprite_size * random.uniform(0.10, 0.45),
                vx=random.uniform(-16, 16),
                vy=random.uniform(14, 28),
                life=0.0,
                max_life=random.uniform(1.8, 2.8),
                size=random.uniform(5.5, 8.5),
                angle=random.uniform(0, 360),
                v_angle=random.uniform(-90, 90),
                color=random.choice([(255, 180, 198), (255, 210, 196), (255, 148, 168)]),
            )
        )

    def _spawn_crumb(self) -> None:
        side = 1.0 if self.facing_right else -1.0
        cx = self.win_w * 0.5 - side * self.sprite_size * 0.04
        cy = self.pad_top + self.sprite_size * 0.50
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
                color=random.choice([(255, 232, 200), (255, 182, 188), (255, 245, 224)]),
            )
        )

    # ------------------------------------------------------------ work watch
    def _update_work_companion(self, dt: float) -> None:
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
                    self.peaches += 1
                    self.mood = min(100.0, self.mood + 15.0)
                    self._save_config()
                    self.do_cheer(random.choice(LINES["focus_done"]), duration=4.2)
                    QTimer.singleShot(4400, self._maybe_auto_break_tea)
                else:
                    self._trigger_wave("休息结束啦，继续元气满满地推进吧~", duration=3.0)

        if not self.watch_mode or self.smoke_render or self.wasd_control or self.state in MOTION:
            return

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
                self.do_sword(random.choice(LINES["cpu_busy"]), duration=3.6)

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

            now_dt = datetime.datetime.now()
            slot = None
            msg = None
            if now_dt.hour == 12 and now_dt.minute < 15:
                slot, msg = f"{now_dt.date()}-lunch", "午饭时间到啦！别光啃桃子，去吃顿好的~"
            elif now_dt.hour == 15 and now_dt.minute < 15:
                slot, msg = f"{now_dt.date()}-afternoon", "下午茶时间！要不要叫紫苑一起来喝茶？"
            elif now_dt.hour == 23 and now_dt.minute < 20:
                slot, msg = f"{now_dt.date()}-night", "都 11 点多啦…忙完快去睡觉，本小姐看着呢。"
            if slot and slot not in self.greeted_slots and self.state in ("idle", "watch", "walk"):
                self.greeted_slots.add(slot)
                if "afternoon" in slot:
                    self.do_tea(msg, duration=6.5)
                else:
                    self.say(msg, duration=4.2)

    def _maybe_auto_break_tea(self) -> None:
        if self.pomo_mode is None and self.state in ("idle", "cheer", "happy"):
            self.start_pomodoro("break", 5 * 60, sync_peer=False)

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
        self.shion_comfort_cooldown = max(0.0, self.shion_comfort_cooldown - dt)

        # Poll IPC bus with Shion
        if self.link is not None:
            self.link.poll(self._make_snapshot())
            shion = self._shion_peer()
            scene.tick(self, shion)
            if shion is not None:
                self._last_shion_seen = True
                # Auto-comfort crying Shion!
                if (
                    self.auto_interact_shion
                    and not self.wasd_control and not shion.extra.get("wasd_control")
                    and shion.state == "cry"
                    and self.shion_comfort_cooldown <= 0
                    and self.state in ("idle", "watch", "walk", "sit_smug", "tea")
                    and not self.dragging
                ):
                    self.shion_comfort_cooldown = 20.0
                    self.interact_with_shion("comfort_cry")
                # Periodic cozy autonomous duo interaction
                elif (
                    self.auto_interact_shion
                    and not self.wasd_control and not shion.extra.get("wasd_control")
                    and self.pomo_mode is None
                    and self.state in ("idle", "watch")
                    and shion.state in ("idle", "watch", "sit_beg", "tea")
                    and not self.dragging
                ):
                    self.next_auto_shion_interact -= dt
                    if self.next_auto_shion_interact <= 0:
                        self.next_auto_shion_interact = random.uniform(32.0, 58.0)
                        self.interact_with_shion_random()
            else:
                self._last_shion_seen = False
                if self.legacy_shion_notice_cooldown > 0:
                    self.legacy_shion_notice_cooldown -= dt
                    if self.legacy_shion_notice_cooldown <= 0 and self.state in ("idle", "watch"):
                        legacy = read_legacy_shion_status()
                        if legacy is not None:
                            if legacy["hunger"] < 35:
                                self.say("紫苑好像饿坏啦！右键切到互动版紫苑，我给她喂仙桃~", duration=4.5)
                            elif legacy["mood"] < 45:
                                self.say("哎呀，旁边的紫苑心情不太好呢…右键切双人互动就能哄她啦！", duration=4.5)
                            else:
                                self.say("发现紫苑在桌面哦！右键点「切换为互动版紫苑」就能一起玩~", duration=4.2)

        self._update_work_companion(dt)

        if self.bubble_life > 0:
            self.bubble_life = max(0.0, self.bubble_life - dt)

        if self.sword_aura_life > 0:
            self.sword_aura_life = max(0.0, self.sword_aura_life - dt)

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

        self.next_petal_time -= dt
        if self.next_petal_time <= 0:
            if self.state in ("idle", "walk", "sit_smug", "watch", "sword_pose"):
                self._spawn_petal()
            self.next_petal_time = random.uniform(0.95, 2.2)

        if self.coin_anim is not None:
            self.coin_anim["t"] += dt
            if not self.coin_anim["resolved"] and self.coin_anim["t"] >= self.coin_anim["dur"]:
                self.coin_anim["resolved"] = True
                self.coins += 1
                self.mood = min(100.0, self.mood + 9.0)
                self._set_state("happy", 2.6)
                self.v_squash = -4.2
                self.say(random.choice(LINES["coin_ok"]), duration=3.0)
                self._spawn_sparkles(count=8, color=(255, 215, 70))
                self._spawn_hearts(3)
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
            target_angle = max(-12., min(12., self.drag_vx * .017)) + math.sin(self.state_time * 4.45) * 2.8
            target_bob = -1.6 + math.sin(self.state_time * 5.7) * 1.65 + max(-3., min(3., self.drag_vy * .003))
            self.drag_vx *= math.pow(0.08, dt)
            self.drag_vy *= math.pow(0.08, dt)

        elif self.state in MOTION:
            target_bob, target_angle = self._motion_step(dt)

        elif self.state == "peek_edge":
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
                self._set_state("watch" if self.pomo_mode == "focus" else "idle")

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
                    self._check_drag_near_shion()
                    if self.state == "fall":
                        self._set_state("idle", 0.0)

        elif self.state == "walk":
            speed = max(56.0, self.sprite_size * 0.36) if self.walk_target_x is not None else max(48.0, self.sprite_size * 0.31)
            self.pos_x += self.walk_dir * speed * dt
            self.walk_phase += dt * 7.8
            target_bob = -abs(math.sin(self.walk_phase)) * 2.4
            target_angle = self.walk_dir * .75 + math.sin(self.walk_phase) * .55
            min_x = self._min_pos_x(self.active_screen_idx)
            max_x = self._max_pos_x(self.active_screen_idx)

            if self.walk_target_x is not None:
                remaining = self.walk_target_x - self.pos_x
                if abs(remaining) <= 12.0 or (remaining * self.walk_dir < 0) or self.state_time >= self.state_duration:
                    self.pos_x = max(min_x, min(max_x, self.walk_target_x))
                    cb = self.walk_on_arrive
                    self.walk_target_x = None
                    self.walk_on_arrive = None
                    if cb is not None:
                        cb()
                    else:
                        self._set_state("idle", 0.0)
                else:
                    self.pos_x = max(min_x, min(max_x, self.pos_x))
            else:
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

        elif self.state == "art_preview":
            if self.state_time >= self.state_duration:
                self._set_state("watch" if self.pomo_mode == "focus" else "idle")

        elif self.state == "sword_pose":
            target_bob = math.sin(self.state_time * 4.2) * 3.0
            target_angle = math.sin(self.state_time * 3.5) * 2.2
            if random.random() < dt * 4.0:
                self._spawn_sparkles(1, (255, 198, 72))
            if self.state_duration > 0 and self.state_time >= self.state_duration:
                self._set_state("idle", 0.0)

        elif self.state == "give_coin":
            target_bob = -abs(math.sin(self.state_time * 6.0)) * 5.0
            target_angle = (1.0 if self.facing_right else -1.0) * 3.0
            if self.state_duration > 0 and self.state_time >= self.state_duration:
                self._set_state("idle", 0.0)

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

        elif self.state == "sit_smug":
            target_bob = math.sin(self.global_time * 3.0) * 1.5
            target_angle = math.sin(self.global_time * 2.0) * 2.2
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

            if self.follow_cursor and not self.smoke_render and self.pomo_mode is None:
                cur = self.cursor().pos()
                avail = self._screen_avail(self.active_screen_idx)
                if avail.contains(QPointF(cur.x(), cur.y())):
                    my_cx = self.pos_x + self.win_w * 0.5
                    diff = cur.x() - my_cx
                    if abs(diff) > 190.0:
                        self.do_start_walk(1.0 if diff > 0 else -1.0)
                        self.state_duration = min(3.2, abs(diff) / max(48.0, self.sprite_size * 0.31))

            if self.pomo_mode == "focus":
                self._set_state("watch", 0.0)
            elif self.auto_act and self.idle_since_interact > 115.0 and not self.follow_cursor:
                self._set_state("sleep", 0.0)
                self.say(random.choice(LINES["sleep"]), duration=3.4)
            else:
                self.next_auto_action -= dt
                if self.next_auto_action <= 0 and self.coin_anim is None:
                    self.next_auto_action = random.uniform(7.5, 14.0)
                    roll = random.random()
                    if self.auto_walk and roll < 0.32:
                        self.do_start_walk()
                    elif self.auto_act and roll < 0.46:
                        self.do_watch(duration=random.uniform(10.0, 18.0))
                    elif self.auto_act and roll < 0.60:
                        self.do_sit_smug()
                    elif self.auto_act and roll < 0.72:
                        self.do_tea(duration=random.uniform(6.0, 10.0))
                    elif self.auto_act and roll < 0.82:
                        self.do_sword(duration=3.2)
                    elif self.auto_act and roll < 0.90:
                        self.do_peek(duration=random.uniform(7.0, 11.0))
                    elif self.auto_act and roll < 0.97:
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
            elif p.kind == "peach" or p.kind == "coin":
                p.vy += 420.0 * dt
            elif p.kind == "confetti":
                p.vy += 175.0 * dt
                p.vx *= math.pow(0.42, dt)
            elif p.kind == "heart":
                p.x += math.sin(p.life * 6.0 + p.size) * 18.0 * dt
            elif p.kind == "petal":
                p.x += math.sin(p.life * 3.0 + p.size) * 24.0 * dt
            elif p.kind in ("zzz", "steam"):
                p.x += math.sin(p.life * 3.5 + p.size) * 14.0 * dt
            p.angle += p.v_angle * dt
            alive.append(p)
        self.particles = alive

        if not self.smoke_render:
            self.update()

    def _check_drag_near_shion(self) -> None:
        peer = self._shion_peer()
        if peer is None or not self.link:
            return
        dist = abs((self.pos_x + self.win_w * 0.5) - peer.center_x)
        if dist <= self.sprite_size * 1.45:
            self._face_peer(peer)
            self._set_state("happy", 2.5)
            self._spawn_hearts(4)
            self.say("嘿嘿，降落在紫苑旁边啦！", duration=2.6)
            self.link.send_event("drag_near", "shion", {})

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
            if self.celestial_outfit:
                return "drag_2" if drag_pose(t) == 1 else "drag_1"
            return "drag_1" if int(t * 7.5) % 2 == 0 else "drag_2"
        air = self._air_frame()
        if air:
            return air
        if self.state == "art_preview":
            return self.preview_frame
        if self.state == "peek_edge":
            return "peek_edge"
        if self.state == "fall":
            return "drag_2" if self.vy > 420 else "drag_1"
        if self.state == "walk" or (self.state == "manual" and self.manual_moving):
            step = "walk_pass" if "walk_pass" in self.cache_left else "idle_1"
            seq = ("walk_1", step, "walk_2", step)
            return seq[int(self.walk_phase / (math.pi * 0.5)) % 4]
        if self.state == "sleep":
            return "sleep_1" if int(self.global_time * 1.1) % 2 == 0 else "sleep_2"
        if self.state == "happy":
            return "happy_1" if int(t * 6.5) % 2 == 0 else "happy_2"
        if self.state == "cheer":
            return "cheer" if int(t * 4.5) % 3 != 2 else "happy_2"
        if self.state == "sword_pose":
            return "sword_pose"
        if self.state == "give_coin":
            return "give_coin"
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
        if self.state == "sit_smug":
            return "sit_smug"
        if self.state == "wave":
            return "wave"
        return "idle_2" if self.is_blinking else "idle_1"

    # -------------------------------------------------------------- painting
    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        self._render_onto(painter)
        scene.paint(self, painter)
        painter.end()

    def _render_onto(self, p: QPainter) -> None:
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)

        frac_x = 0.0 if self.smoke_render else (self.pos_x - round(self.pos_x))
        frac_y = 0.0 if self.smoke_render else (self.pos_y - round(self.pos_y))
        frame_name = self._current_frame_name()

        if frame_name == "duo_flight" and self.breeze.paint(p, self, frac_x, frac_y):
            return
        if self._paint_motion(p, frame_name, frac_x, frac_y):
            return

        pomo_lift = 24.0 if self.pomo_mode is not None else 0.0

        # 1. Ground contact shadow
        floor_y = self._floor_pos_y(self.active_screen_idx)
        height_above = max(0.0, floor_y - self.pos_y) if not self.smoke_render else 0.0
        sh_factor = max(0.0, 1.0 - height_above / 260.0)
        if sh_factor > 0.05:
            wide = self.state in ("sleep", "watch", "sit_smug", "dizzy")
            sh_w = self.sprite_size * (0.60 if wide else 0.48) * (0.65 + 0.35 * sh_factor)
            sh_h = self.sprite_size * 0.068
            sh_cx = self.win_w * 0.5 + frac_x
            sh_cy = self.sprite_ground_offset - pomo_lift + 1.0 + frac_y
            grad = QRadialGradient(QPointF(sh_cx, sh_cy), sh_w * 0.5)
            grad.setColorAt(0.0, QColor(42, 34, 62, int(74 * sh_factor)))
            grad.setColorAt(0.7, QColor(42, 34, 62, int(26 * sh_factor)))
            grad.setColorAt(1.0, QColor(42, 34, 62, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(grad)
            p.drawEllipse(QRectF(sh_cx - sh_w * 0.5, sh_cy - sh_h * 0.5, sh_w, sh_h))

        # 1.5 Golden aura behind Sword of Hisou!
        if self.sword_aura_life > 0:
            aura_a = min(1.0, self.sword_aura_life / 0.6)
            acx = self.win_w * 0.5 + frac_x
            acy = self.pad_top + self.sprite_size * 0.52 + self.bob_y + frac_y - pomo_lift
            r = self.sprite_size * (0.56 + 0.05 * math.sin(self.global_time * 9.0))
            g = QRadialGradient(QPointF(acx, acy), r)
            g.setColorAt(0.0, QColor(255, 224, 118, int(92 * aura_a)))
            g.setColorAt(0.55, QColor(255, 118, 92, int(46 * aura_a)))
            g.setColorAt(1.0, QColor(255, 118, 92, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawEllipse(QPointF(acx, acy), r, r * 0.92)

        # 2. Sprite draw anchored at feet
        pm = self.cache_right[frame_name] if self.facing_right else self.cache_left[frame_name]
        lifted = self.dragging and self.celestial_outfit
        if lifted:
            index = drag_pose(self.state_time)
            if index >= 2:
                pm = self.breeze.drag(index, self.sprite_size, self.facing_right, pm)
        pivot_x = self.win_w * 0.5 + frac_x
        pivot_y = self.sprite_ground_offset - pomo_lift + frac_y + self.bob_y
        p.save()
        # Suspend the lifted pose from the upper body, letting the boots swing free.
        hinge = self.sprite_size * .69 if lifted else 0.
        p.translate(pivot_x, pivot_y - hinge)
        p.rotate(self.angle_deg)
        p.translate(0., hinge)
        # Maintain a fixed height for every grounded gait and blink frame.
        if not (self.celestial_outfit and frame_name in (
                "idle_1", "idle_2", "walk_1", "walk_2", "walk_pass")):
            p.scale(self.squash_x, self.squash_y)
        if frame_name in ("ride", "ride_blink"):
            p.scale(1.16, 1.16)
        draw_x = -self.sprite_size * 0.5
        draw_y = -self.sprite_size * (486.0 / 512.0)
        p.drawPixmap(QPointF(draw_x, draw_y), pm)

        if self.work_glasses and frame_name in ("idle_1", "idle_2", "watch_1", "watch_2", "wave", "tea", "sit_smug", "eat"):
            self._draw_round_glasses(p, self.resolved_frame.get(frame_name, frame_name))
        p.restore()

        # 3. Dynamic vector overlays (Sword of Hisou & Keystone props auto-appear when dedicated PNGs aren't loaded)
        if self.state == "sword_pose" and "sword_pose" not in self.custom_frames:
            self._draw_hisou_sword(p, frac_x, frac_y - pomo_lift)
        if self.state in ("sleep", "watch") and f"{self.state}_1" not in self.custom_frames:
            self._draw_keystone_prop(p, frac_x, frac_y - pomo_lift)
        if self.coin_anim is not None:
            self._draw_coin_toss(p, frac_x, frac_y)
        if self.raincloud_life > 0:
            self._draw_raincloud(p, frac_x, frac_y)
        if self.dizzy_stars_life > 0:
            self._draw_dizzy_stars(p, frac_x, frac_y)

        # 4. Particles
        self._draw_particles(p)

        # 5. Pomodoro countdown badge
        if self.pomo_mode is not None:
            self._draw_pomo_badge(p, frac_x, frac_y)

        # 6. Speech bubble
        if self.bubble_life > 0 and self.bubble_text:
            if frame_name in ("ride", "ride_blink"):
                pomo_lift += self.sprite_size * .10
            self._draw_bubble(p, frac_x, frac_y - pomo_lift)

    def _draw_round_glasses(self, p: QPainter, frame_name: str) -> None:
        s = self.sprite_size
        # Coordinates are calibrated to normalized 512x512 eye centers relative to pivot (256, 486).
        if frame_name in ("watch_1", "watch_2"):
            eye_y, cx_off, sep = -s * 0.489, -s * 0.027, s * 0.063
        elif frame_name == "sit_smug":
            eye_y, cx_off, sep = -s * 0.505, -s * 0.031, s * 0.064
        else:
            eye_y, cx_off, sep = -s * 0.566, -s * 0.038, s * 0.066
        cx = -cx_off if self.facing_right else cx_off
        r = s * 0.056
        pen = QPen(QColor(156, 98, 42), max(1.4, s * 0.0085))
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.setBrush(QColor(255, 240, 225, 38))
        p.drawEllipse(QPointF(cx - sep, eye_y), r, r * 0.90)
        p.drawEllipse(QPointF(cx + sep, eye_y), r, r * 0.90)
        p.drawLine(QPointF(cx - sep + r, eye_y), QPointF(cx + sep - r, eye_y))
        p.setPen(QPen(QColor(255, 255, 255, 175), max(1.0, s * 0.0065), Qt.SolidLine, Qt.RoundCap))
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
        accent = QColor(235, 90, 92) if self.pomo_mode == "focus" else QColor(246, 162, 92)
        p.save()
        p.setPen(QPen(QColor(58, 42, 66), 1.6))
        p.setBrush(QColor(255, 250, 245, 244))
        p.drawRoundedRect(QRectF(bx, by, bw, bh), 10, 10)
        p.setPen(Qt.NoPen)
        p.setBrush(accent)
        p.drawEllipse(QPointF(bx + 8, by + bh * 0.5), 3.4, 3.4)
        p.setPen(QColor(52, 38, 60))
        p.drawText(QRectF(bx + 12, by, bw - 14, bh), Qt.AlignCenter, label)
        p.restore()

    def _draw_hisou_sword(self, p: QPainter, fx: float, fy: float) -> None:
        """Vector Sword of Hisou (绯想之剑) held diagonally beside her raised fist."""
        s = self.sprite_size
        side = 1.0 if self.facing_right else -1.0
        hx = self.win_w * 0.5 + fx + side * s * 0.25
        hy = self.pad_top + s * 0.52 + self.bob_y + fy
        p.save()
        p.translate(hx, hy)
        p.rotate(side * (24.0 + math.sin(self.global_time * 5.0) * 4.0))
        # Blade glow
        blade_len = s * 0.44
        p.setPen(Qt.NoPen)
        glow = QLinearGradient(0, 0, 0, -blade_len)
        glow.setColorAt(0.0, QColor(255, 210, 90, 150))
        glow.setColorAt(0.6, QColor(255, 110, 82, 125))
        glow.setColorAt(1.0, QColor(255, 240, 170, 0))
        p.setBrush(glow)
        p.drawPolygon(QPolygonF([
            QPointF(-s * 0.045, -s * 0.04),
            QPointF(s * 0.045, -s * 0.04),
            QPointF(0, -blade_len * 1.12),
        ]))
        # Steel-scarlet celestial blade
        bgrad = QLinearGradient(-s * 0.02, 0, s * 0.02, -blade_len)
        bgrad.setColorAt(0.0, QColor(255, 232, 168))
        bgrad.setColorAt(0.45, QColor(255, 116, 98))
        bgrad.setColorAt(1.0, QColor(255, 248, 224))
        p.setPen(QPen(QColor(112, 42, 48), max(1.4, s * 0.008)))
        p.setBrush(bgrad)
        p.drawPolygon(QPolygonF([
            QPointF(-s * 0.022, -s * 0.03),
            QPointF(s * 0.022, -s * 0.03),
            QPointF(s * 0.015, -blade_len * 0.85),
            QPointF(0, -blade_len),
            QPointF(-s * 0.015, -blade_len * 0.85),
        ]))
        # Golden guard & hilt
        p.setPen(QPen(QColor(112, 68, 24), max(1.3, s * 0.007)))
        p.setBrush(QColor(246, 198, 72))
        p.drawRoundedRect(QRectF(-s * 0.068, -s * 0.042, s * 0.136, s * 0.028), 3, 3)
        p.setBrush(QColor(168, 42, 54))
        p.drawRoundedRect(QRectF(-s * 0.018, -s * 0.014, s * 0.036, s * 0.105), 3, 3)
        p.setBrush(QColor(246, 198, 72))
        p.drawEllipse(QPointF(0, s * 0.098), s * 0.022, s * 0.022)
        p.restore()

    def _draw_keystone_prop(self, p: QPainter, fx: float, fy: float) -> None:
        """Cute floating Keystone (要石) beside Tenshi during watch/sleep fallback states."""
        s = self.sprite_size
        side = -1.0 if self.facing_right else 1.0
        kx = self.win_w * 0.5 + fx + side * s * 0.36
        ky = self.pad_top + s * 0.72 + math.sin(self.global_time * 2.1) * 4.0 + fy
        w, h = s * 0.14, s * 0.19
        p.save()
        p.translate(kx, ky)
        p.rotate(side * -6.0)
        p.setPen(QPen(QColor(58, 52, 62), max(1.4, s * 0.008)))
        g = QLinearGradient(-w * 0.5, -h * 0.5, w * 0.5, h * 0.5)
        g.setColorAt(0.0, QColor(186, 180, 174))
        g.setColorAt(1.0, QColor(124, 118, 114))
        p.setBrush(g)
        p.drawRoundedRect(QRectF(-w * 0.5, -h * 0.5, w, h), 5, 5)
        # Cute red shimenawa rope band
        p.setPen(QPen(QColor(196, 56, 62), max(2.2, s * 0.015), Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(-w * 0.48, -h * 0.08), QPointF(w * 0.48, -h * 0.08))
        p.setBrush(QColor(255, 248, 236))
        p.setPen(QPen(QColor(102, 48, 52), 1.0))
        p.drawPolygon(QPolygonF([QPointF(-3, -h * 0.06), QPointF(3, -h * 0.06), QPointF(5, h * 0.14), QPointF(-1, h * 0.14)]))
        p.restore()

    def _draw_coin_icon(self, p: QPainter, x: float, y: float, r: float, spin_x: float = 1.0) -> None:
        p.save()
        p.translate(x, y)
        p.scale(max(0.22, spin_x), 1.0)
        p.setPen(QPen(QColor(115, 72, 18), 2.0))
        grad = QLinearGradient(-r, -r, r, r)
        grad.setColorAt(0.0, QColor(255, 245, 160))
        grad.setColorAt(0.5, QColor(255, 200, 48))
        grad.setColorAt(1.0, QColor(225, 145, 22))
        p.setBrush(grad)
        p.drawEllipse(QPointF(0, 0), r, r)
        p.setBrush(QColor(150, 96, 22, 175))
        p.setPen(Qt.NoPen)
        p.drawRect(QRectF(-r * 0.25, -r * 0.25, r * 0.50, r * 0.50))
        p.restore()

    def _draw_peach_icon(self, p: QPainter, x: float, y: float, r: float, rot_deg: float = 0.0) -> None:
        p.save()
        p.translate(x, y)
        p.rotate(rot_deg)
        grad = QRadialGradient(QPointF(-r * 0.2, -r * 0.2), r * 1.2)
        grad.setColorAt(0.0, QColor(255, 238, 220))
        grad.setColorAt(0.55, QColor(255, 178, 178))
        grad.setColorAt(1.0, QColor(242, 118, 134))
        p.setPen(QPen(QColor(105, 52, 58), 1.6))
        p.setBrush(grad)
        path = QPainterPath()
        path.moveTo(0, -r * 0.85)
        path.cubicTo(r * 1.05, -r * 0.45, r * 0.95, r * 0.85, 0, r * 0.95)
        path.cubicTo(-r * 0.95, r * 0.85, -r * 1.05, -r * 0.45, 0, -r * 0.85)
        p.drawPath(path)
        # Leaf
        p.setBrush(QColor(112, 186, 98))
        leaf = QPainterPath()
        leaf.moveTo(0, -r * 0.72)
        leaf.cubicTo(r * 0.55, -r * 1.25, r * 0.95, -r * 0.90, r * 0.15, -r * 0.62)
        p.drawPath(leaf)
        p.restore()

    def _draw_coin_toss(self, p: QPainter, fx: float, fy: float) -> None:
        a = self.coin_anim
        u = min(1.0, a["t"] / max(0.01, a["dur"]))
        cx = self.win_w * 0.5 + fx
        hand_y = self.pad_top + self.sprite_size * 0.62 + self.bob_y + fy
        side = 1.0 if self.facing_right else -1.0
        start_x = cx - side * self.sprite_size * 0.34
        start_y = self.pad_top + self.sprite_size * 0.30
        x = start_x + (cx - start_x) * u
        y = start_y + (hand_y - start_y) * (u * u) - math.sin(u * math.pi) * self.sprite_size * 0.25
        self._draw_coin_icon(p, x, y, self.sprite_size * 0.070, abs(math.cos(u * math.pi * 6.0)))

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
            elif pt.kind == "peach":
                self._draw_peach_icon(p, pt.x, pt.y, pt.size * 0.65, pt.angle)
            elif pt.kind == "coin":
                self._draw_coin_icon(p, pt.x, pt.y, pt.size * 0.52, abs(math.cos(u * math.pi * 5.0)))
            elif pt.kind == "confetti":
                p.translate(pt.x, pt.y)
                p.rotate(pt.angle)
                p.setPen(Qt.NoPen)
                p.setBrush(col)
                p.drawRoundedRect(QRectF(-pt.size * 0.55, -pt.size * 0.32, pt.size * 1.1, pt.size * 0.64), 1.5, 1.5)
            elif pt.kind == "petal":
                p.translate(pt.x, pt.y)
                p.rotate(pt.angle)
                p.setPen(QPen(QColor(185, 86, 108, 120), 0.8))
                p.setBrush(col)
                p.drawEllipse(QPointF(0, 0), pt.size * 0.72, pt.size * 0.42)
            elif pt.kind == "steam":
                r = pt.size * (0.7 + 0.7 * u)
                g = QRadialGradient(QPointF(pt.x, pt.y), r)
                g.setColorAt(0.0, QColor(248, 252, 255, 195))
                g.setColorAt(0.65, QColor(218, 206, 224, 110))
                g.setColorAt(1.0, QColor(218, 206, 224, 0))
                p.setPen(Qt.NoPen)
                p.setBrush(g)
                p.drawEllipse(QPointF(pt.x, pt.y), r, r * 0.85)
            elif pt.kind == "zzz":
                f = QFont()
                f.setPointSize(int(max(10, pt.size * (0.85 + 0.35 * u))))
                f.setBold(True)
                p.setFont(f)
                p.setPen(QPen(QColor(68, 40, 58), 3.0))
                p.drawText(QPointF(pt.x + 1, pt.y + 1), pt.text)
                p.setPen(col)
                p.drawText(QPointF(pt.x, pt.y), pt.text)
            elif pt.kind == "rain":
                p.setPen(QPen(col, 2.0, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(QPointF(pt.x, pt.y), QPointF(pt.x - 2.0, pt.y + pt.size))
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
        max_tw = min(self.win_w - 24, max(195.0, self.sprite_size * 1.12))
        text_rect = fm.boundingRect(QRectF(0, 0, max_tw, 200), Qt.TextWordWrap, self.bubble_text)
        bw = max(72.0, text_rect.width() + 20.0)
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
        p.setPen(QPen(QColor(72, 42, 62), 2.0))
        p.setBrush(QColor(255, 249, 245, 245))
        p.drawRoundedRect(QRectF(bx, by, bw, bh), 11, 11)
        tail_x = max(bx + 16, min(bx + bw - 16, cx))
        tail = QPolygonF([
            QPointF(tail_x - 6.5, by + bh - 2.5),
            QPointF(tail_x + 6.5, by + bh - 2.5),
            QPointF(tail_x, by + bh + 7),
        ])
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 249, 245, 245))
        p.drawPolygon(tail)
        p.setPen(QPen(QColor(72, 42, 62), 2.0))
        p.drawLine(QPointF(tail_x - 6, by + bh), QPointF(tail_x, by + bh + 7))
        p.drawLine(QPointF(tail_x + 6, by + bh), QPointF(tail_x, by + bh + 7))
        p.setPen(QColor(52, 34, 48))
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
                self.do_sword(f"哦？{name}！让绯想之剑帮你把 bug 全斩了！", duration=3.5)
            elif ext in IMG_EXTS:
                self._set_state("happy", 3.0)
                self._spawn_hearts(5)
                self.say(f"这张 {name} 挺好看的嘛，借我瞅瞅！", duration=3.5)
            elif ext in DOC_EXTS:
                self.do_watch(f"在写 {name} 吗？本小姐帮你盯着进度~", duration=8.0)
            else:
                self.do_feed()
                self.say(f"收到「{name}」啦！虽然不如桃子香…", duration=3.4)
        elif md.hasText():
            txt = md.text().strip().splitlines()[0][:18]
            self._set_state("happy", 2.6)
            self._spawn_sparkles(6, (255, 220, 120))
            self.say(f"收到密信：「{txt}」…哼哼，我知道啦！", duration=3.6)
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
                self.walk_target_x = None
                self.walk_on_arrive = None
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

        if self.pat_cooldown <= 0 and self.state in ("idle", "sit_smug", "wave", "watch", "tea"):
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
                self._check_drag_near_shion()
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
            self._trigger_wave("嘿嘿，被你抓到啦！", duration=2.2)
        elif self.state == "sit_smug":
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
        elif k == Qt.Key_K:
            self.do_sword()
        elif k == Qt.Key_V:
            self.do_watch()
        elif k == Qt.Key_E:
            self.do_peek()
        elif k == Qt.Key_O:
            self.do_fortune()
        elif k == Qt.Key_C:
            self.do_coin_toss()
        elif k == Qt.Key_B:
            self.do_sit_smug()
        elif k == Qt.Key_S:
            self.toggle_sleep()
        elif k == Qt.Key_W:
            self.do_start_walk()
        elif k == Qt.Key_I:
            self.interact_with_shion_random()
        elif k == Qt.Key_Escape:
            self._quit_app()

    # ----------------------------------------------------------- context menu
    def _show_context_menu(self, global_pos: QPoint) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background: #fff9f5; border: 1px solid #593b52; border-radius: 8px; padding: 4px; color: #311f2d; }"
            "QMenu::item { padding: 5px 18px; border-radius: 4px; }"
            "QMenu::item:selected { background: #ffdce4; color: #3c182a; }"
            "QMenu::item:disabled { color: #6e4f63; font-weight: bold; }"
        )
        pomo_str = ""
        if self.pomo_mode is not None:
            mm, ss = divmod(max(0, int(self.pomo_remaining)), 60)
            pomo_str = f"  |  {'专注' if self.pomo_mode == 'focus' else '休息'} {mm:02d}:{ss:02d}"
        status = menu.addAction(
            f"比那名居天子  |  心情 {int(self.mood)}  饱食 {int(self.hunger)}  仙桃 {self.peaches}  硬币 {self.coins}{pomo_str}"
        )
        status.setEnabled(False)
        menu.addSeparator()

        # Shion duo interaction submenu!
        peer = self._shion_peer()
        legacy = None if peer else read_legacy_shion_status()
        shion_menu = menu.addMenu("与依神紫苑互动 (凭依华)")
        if peer is not None:
            p_info = shion_menu.addAction(
                f"紫苑已连线  |  心情 {int(peer.mood)}  饱食 {int(peer.hunger)}  硬币 {peer.coins}"
            )
            p_info.setEnabled(False)
            shion_menu.addSeparator()
            for label, kind in [
                ("随机双人互动  (I)", "random"),
                ("走过去打招呼", "greet_pair"),
                ("投喂紫苑大仙桃", "share_peach"),
                ("塞给紫苑硬币 (85%接住!)", "give_coin"),
                ("强运与不幸", "luck_test"),
                ("紫苑悄悄靠近", "sit_close"),
                ("双人热茶茶会", "tea_party"),
                ("摸摸紫苑的头", "headpat_peer"),
                ("凭依华联合欢呼", "cheer_together"),
                ("绯想之剑护短安慰", "comfort_cry"),
                ("带紫苑同乘要石飞一圈", "keystone_tease"),
                ("一起散步巡游", "walk_together"),
                ("并肩打盹睡觉", "sleep_together"),
            ]:
                if kind == "random":
                    shion_menu.addAction(label).triggered.connect(self.interact_with_shion_random)
                else:
                    shion_menu.addAction(label).triggered.connect(lambda _=False, k=kind: self.interact_with_shion(k))
            shion_menu.addSeparator()
            a_auto = QAction("自动照看/随机互动紫苑", shion_menu, checkable=True)
            a_auto.setChecked(self.auto_interact_shion)
            a_auto.triggered.connect(lambda checked: self._toggle_opt("auto_interact_shion", checked))
            shion_menu.addAction(a_auto)
        else:
            if legacy is not None:
                l_info = shion_menu.addAction(
                    f"检测到原版紫苑 (心情 {int(legacy['mood'])} 饱食 {int(legacy['hunger'])} 硬币 {legacy['coins']})"
                )
                l_info.setEnabled(False)
                shion_menu.addAction("切换为互动版紫苑并开始双人互动").triggered.connect(self.launch_shion_duo)
            else:
                shion_menu.addAction("唤出紫苑一起玩 (双人互动)").triggered.connect(self.launch_shion_duo)

        work_menu = menu.addMenu("工作陪护")
        work_menu.addAction("开始专注 25 分钟 (双人同步)").triggered.connect(
            lambda: self.start_pomodoro("focus", 25 * 60, sync_peer=True)
        )
        work_menu.addAction("快速专注 15 分钟 (双人同步)").triggered.connect(
            lambda: self.start_pomodoro("focus", 15 * 60, sync_peer=True)
        )
        work_menu.addAction("短歇喝茶 5 分钟 (双人同步)").triggered.connect(
            lambda: self.start_pomodoro("break", 5 * 60, sync_peer=True)
        )
        if self.pomo_mode is not None:
            work_menu.addAction("结束当前计时").triggered.connect(lambda: self.stop_pomodoro(sync_peer=True))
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
        act_menu.addAction("乘要石飞行").triggered.connect(lambda: self.do_flight())
        for label, fn in [
            ("拔出绯想之剑  (K)", lambda: self.do_sword()),
            ("托腮围观工作  (V)", lambda: self.do_watch()),
            ("边缘探头偷看  (E)", lambda: self.do_peek()),
            ("握拳加油打气  (G)", lambda: self.do_cheer()),
            ("喝蜜桃热茶  (T)", lambda: self.do_tea()),
            ("吃天界仙桃  (F)", self.do_feed),
            ("摸摸头（哼）  (P / 蹭头)", self.do_headpat),
            ("得意坐姿赏桃  (B)", self.do_sit_smug),
            ("抛硬币  (C)", self.do_coin_toss),
            ("绯想天气运势签  (O)", self.do_fortune),
            ("挥手打招呼  (Space)", lambda: self._trigger_wave()),
            ("散步巡游" if self.wasd_control else "散步巡游  (W)", lambda: self.do_start_walk()),
            ("晕头转圈（彩蛋）", lambda: self.do_dizzy(3.2)),
            ("戳哭她（彩蛋）", self.do_tease_cry),
            ("抱要石睡觉 / 唤醒  (双击)" if self.wasd_control else "抱要石睡觉 / 唤醒  (S / 双击)", self.toggle_sleep),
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
        if self.wasd_control:
            self.activateWindow()
            self.setFocus(Qt.MouseFocusReason)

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
        self._trigger_wave("天人巡视到这边屏幕啦~", duration=2.0)

    def _toggle_opt(self, attr: str, checked: bool) -> None:
        setattr(self, attr, checked)
        self._flight_option(attr, checked)
        if attr == "celestial_outfit":
            self._load_sprites()
            self._rebuild_scaled_cache()
            if self.state in ("art_preview", "ride"):
                self._reset_pose()
            if self.tray:
                icon = QIcon(self.raw_pixmaps["idle_1"]) if self.celestial_outfit else QIcon(str(ICON_PATH))
                self.tray.setIcon(icon)
            self.update()
            if checked and not self.celestial_outfit:
                self.say("新版立绘不完整，先用原版。")
        elif attr == "on_top":
            self._apply_window_flags(initial=False)
        elif attr == "show_bubbles" and not checked:
            self.bubble_life = 0.0
        elif attr == "work_glasses" and checked:
            self.say("戴上圆框小眼镜，勉强装一下认真~", duration=2.4)
        elif attr == "follow_cursor" and checked:
            self.say("哼哼，跟着你的鼠标晃来晃去咯~", duration=2.2)
        self._save_config()

    def _quit_app(self) -> None:
        self._save_config()
        self._leave_ride()
        if self.link is not None:
            self.link.close()
        if self.tray is not None:
            self.tray.hide()
        QApplication.quit()


def render_smoke_sheet(out_path: str) -> None:
    """Offscreen visual check of all key Tenshi states + VFX."""
    app = QApplication.instance() or QApplication(sys.argv)
    pet = TenshiPet(smoke_render=True)
    pet.sprite_size = 210
    pet._update_metrics()
    pet._rebuild_scaled_cache()
    pet.resize(pet.win_w, pet.win_h)

    scenarios = [
        ("Wave 挥手打招呼", lambda p: (setattr(p, "work_glasses", False), p._trigger_wave("早安！今天也是大晴天~", 3.0), [p._tick(0.016) for _ in range(18)])),
        ("Watch + Glasses 专注陪护", lambda p: (setattr(p, "work_glasses", True), p.start_pomodoro("focus", 25 * 60, sync_peer=False), [p._tick(0.016) for _ in range(25)])),
        ("Sword 绯想之剑", lambda p: (setattr(p, "work_glasses", False), setattr(p, "pomo_mode", None), p.do_sword("绯想之剑！斩断bug！", 3.4), [p._tick(0.016) for _ in range(22)])),
        ("Peek Edge 边缘探头", lambda p: (setattr(p, "sword_aura_life", 0.0), p.do_peek("right", 10.0), [p._tick(0.016) for _ in range(28)])),
        ("Eat 鼓腮吃仙桃", lambda p: (p._exit_peek(), p.do_feed(), [p._tick(0.016) for _ in range(24)])),
        ("Tea + Steam 蜜桃热茶", lambda p: (setattr(p, "work_glasses", True), p.do_tea("喝口热茶歇会儿吧~", 6.0), [p._spawn_steam() for _ in range(3)], [p._tick(0.016) for _ in range(30)])),
        ("Cheer + Confetti 欢呼", lambda p: (setattr(p, "work_glasses", False), p.do_cheer("凭依华最强搭档！", 3.5), [p._tick(0.016) for _ in range(22)])),
        ("Sit Smug 赏桃互动", lambda p: (p.do_sit_smug(), [p._tick(0.016) for _ in range(20)])),
        ("Give Coin 塞硬币给紫苑", lambda p: (p._set_state("give_coin", 3.0), p.say("拿好咯，本小姐赏你的！", 3.0), p._spawn_sparkles(6, (255, 215, 75)), [p._tick(0.016) for _ in range(18)])),
        ("Dizzy 蚊香眼 + 金星", lambda p: (p.do_dizzy(3.2), [p._tick(0.016) for _ in range(24)])),
        ("Cry + Cloud 委屈破防", lambda p: (p.do_tease_cry(), [p._tick(0.016) for _ in range(28)])),
        ("Sleep + zZ 抱要石打盹", lambda p: (p._set_state("sleep"), p.say("呼…梦里全是桃子…", 3.0), [p._spawn_zzz() for _ in range(2)], [p._tick(0.016) for _ in range(24)])),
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
        pet.sword_aura_life = 0.0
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
    print("Saved tenshi smoke render sheet:", out_path)


def main() -> int:
    if "--shion-bridge" in sys.argv:
        import shion_bridge
        return shion_bridge.main()
    if "--smoke-render" in sys.argv:
        idx = sys.argv.index("--smoke-render")
        out_path = sys.argv[idx + 1] if idx + 1 < len(sys.argv) else "docs/smoke_preview.png"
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
        print("Tenshi desktop pet is already running.")
        return 0

    pet = TenshiPet(smoke_render=False)
    # A live artwork refresh should leave the character where the user put her.
    resume_x = os.environ.pop("TENSHI_RESUME_X", "")
    if resume_x:
        try:
            x = float(resume_x)
        except ValueError:
            x = pet.pos_x
        if math.isfinite(x):
            pet.pos_x = x
            pet.facing_right = os.environ.pop("TENSHI_RESUME_RIGHT", "0") == "1"
            pet.place_on_screen(pet.active_screen_idx)
    pet.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
