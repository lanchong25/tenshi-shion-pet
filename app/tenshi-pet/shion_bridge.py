#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Non-invasive interactive wrapper around the local shion-pet repo.

Allows Yorigami Shion (依神紫苑) to interact two-way with Tenshi Hinanawi (比那名居天子)
via pet_link.py WITHOUT modifying any file in ../shion-pet!
Shares Shion's real saved state (~/.config/shion_pet/state.json) so peaches and coins
gifted by Tenshi persist across restarts.
"""

from __future__ import annotations

import importlib.util
import math
import duo_scene as scene
import os
import random
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional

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

from PyQt5.QtCore import QLockFile, QPoint, Qt, QTimer
from PyQt5.QtWidgets import QAction, QApplication, QMenu

from pet_link import (
    CONFIG_ROOT,
    PeerSnapshot,
    PetLink,
    read_legacy_shion_status,
    spawn_detached,
)

APP_DIR = Path(__file__).resolve().parent
TENSHI_SCRIPT = APP_DIR / "tenshi_pet.py"
SHION_DUO_LOCK = CONFIG_ROOT / "shion_duo.lock"


def _locate_shion_module() -> Path:
    exe_parent = Path(sys.executable).resolve().parent
    candidates = [
        Path(os.environ["SHION_PET_DIR"]) / "shion_pet.py" if os.environ.get("SHION_PET_DIR") else None,
        APP_DIR.parent / "shion-pet" / "shion_pet.py",
        Path.home() / "Desktop" / "杂项" / "shion-pet" / "shion_pet.py",
        Path.home() / "shion-pet" / "shion_pet.py",
        exe_parent.parent.parent.parent / "shion-pet" / "shion_pet.py",
    ]
    for p in candidates:
        if p is not None and p.exists():
            return p
    raise FileNotFoundError(
        "未找到 shion-pet/shion_pet.py。请将 shion-pet 克隆到与本目录同级的位置，或设置环境变量 SHION_PET_DIR。"
    )


def _load_shion_module(path: Path):
    spec = importlib.util.spec_from_file_location("shion_pet_upstream", str(path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Failed to load spec from {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


_shion_path = _locate_shion_module()
_shion_mod = _load_shion_module(_shion_path)


class LinkedShionPet(_shion_mod.ShionPet):
    """ShionPet subclass equipped with PetLink two-way interactions with Tenshi."""

    def __init__(self, smoke_render: bool = False):
        self.link: Optional[PetLink] = None
        self.walk_target_x: Optional[float] = None
        self.walk_on_arrive: Optional[Callable[[], None]] = None
        self.tenshi_comfort_cooldown = 0.0
        self.next_auto_tenshi_interact = random.uniform(28.0, 50.0)
        self._greeted_tenshi = False
        super().__init__(smoke_render=smoke_render)

        if not self.smoke_render:
            self.link = PetLink("shion", "依神紫苑", on_event=self._on_peer_event)
            # Position neatly beside Tenshi if Tenshi is already open
            QTimer.singleShot(350, self._sync_initial_position)
            if self.tray is not None:
                self.tray.setToolTip("依神紫苑 桌宠 · 天子互动版")

    def _sync_initial_position(self) -> None:
        if not self.link:
            return
        self.link.poll(self._make_snapshot(), force_beacon=True)
        peer = self.link.get_peer("tenshi")
        if peer is not None and not self._greeted_tenshi:
            self._greeted_tenshi = True
            target_x, face_right = self._pair_stand_pos(peer)
            self.pos_x = target_x
            self.pos_y = self._floor_pos_y(self.active_screen_idx)
            self.facing_right = face_right
            self.move(int(round(self.pos_x)), int(round(self.pos_y)))
            self._trigger_wave("哇！天子你也在这里呀~", duration=2.8)
            self.link.send_event("hello_arrival", "tenshi", {})

    def _make_snapshot(self) -> PeerSnapshot:
        return PeerSnapshot(
            pet_id="shion",
            display_name="依神紫苑",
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
            extra={"flight_enabled": self.flight_enabled, "wasd_control": self.wasd_control,
                   "ride_token": self.ride_token},
        )

    def _tenshi_peer(self) -> Optional[PeerSnapshot]:
        return self.link.get_peer("tenshi") if self.link else None

    def _pair_stand_pos(self, peer: PeerSnapshot):
        avail = self._screen_avail(self.active_screen_idx)
        my_cx = self.pos_x + self.win_w * 0.5
        sep = (self.sprite_size + peer.sprite_size) * 0.56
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
        self.facing_right = (self.pos_x + self.win_w * 0.5) < peer.center_x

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

    def launch_tenshi(self) -> None:
        if self._tenshi_peer() is not None:
            self.interact_with_tenshi("greet_pair")
            return
        if getattr(sys, "frozen", False):
            spawn_detached([sys.executable])
            self._trigger_wave("呼唤天子一起下凡来玩~", duration=2.6)
        elif TENSHI_SCRIPT.exists():
            spawn_detached([sys.executable, str(TENSHI_SCRIPT)], cwd=APP_DIR)
            self._trigger_wave("呼唤天子一起下凡来玩~", duration=2.6)

    def interact_with_tenshi(self, kind: str) -> None:
        peer = self._tenshi_peer()
        if peer is None:
            self.launch_tenshi()
            return
        self.idle_since_interact = 0.0
        self.next_auto_tenshi_interact = random.uniform(30.0, 52.0)

        def act() -> None:
            p_now = self._tenshi_peer()
            if p_now is None or not self.link:
                return
            self._face_peer(p_now)
            if kind == "greet_pair":
                self._set_state("wave", 2.8)
                self.say("天子~今天也谢谢你陪我玩！", duration=3.0)
                self.link.send_event("greet_pair", "tenshi", {})
            elif kind == "tea_party":
                self.do_tea("泡了热茶，天子也喝一杯暖暖吧~", duration=8.0)
                self.link.send_event("tea_party", "tenshi", {"duration": 8.0})
            elif kind == "headpat_peer":
                self._set_state("happy", 3.0)
                self._spawn_hearts(4)
                self.say("嘿嘿，天子也辛苦啦，摸摸头~", duration=3.0)
                self.link.send_event("headpat_peer", "tenshi", {})
            elif kind == "cheer_together":
                self.do_cheer("天子一起加油冲鸭！", duration=3.6)
                self.link.send_event("cheer_together", "tenshi", {})
            elif kind == "sleep_together":
                self._set_state("sleep", 0.0)
                self.say("靠着天子睡好暖和…晚安…", duration=3.4)
                self.link.send_event("sleep_together", "tenshi", {})

        self._walk_to_peer_then(peer, act)

    def _on_peer_event(self, kind: str, sender: str, payload: Dict[str, Any]) -> None:
        if sender == "panel":
            if kind == "panel_command":
                self._handle_panel_command(payload)
            return
        if sender != "tenshi":
            return
        if scene.receive(self, self._tenshi_peer(), kind, payload):
            return
        if self._ride_event(kind, payload):
            return
        self.idle_since_interact = 0.0
        peer = self._tenshi_peer()
        if peer:
            self._face_peer(peer)

        if kind == "greet_pair":
            self._set_state("happy", 2.8)
            self._spawn_hearts(4)
            self.say("天子！我一直在桌面等你呢~", duration=3.0)
        elif kind == "share_peach":
            self.hunger = min(100.0, self.hunger + 30.0)
            self.mood = min(100.0, self.mood + 12.0)
            self._save_config()
            self._set_state("eat", 3.6)
            self._spawn_hearts(5)
            line = random.choice(("呜哇好甜的大仙桃…！谢谢天子，太好吃啦！",
                                  "这么好的东西……真的可以给我吃吗？"))
            self.say(line, duration=3.4)
            self._peach_turn = turn = object()

            def finish_peach():
                if self._peach_turn is turn and self.state == "eat" and self.bubble_text == line:
                    self.say("唔姆唔姆，有天子真好！", duration=2.6)

            QTimer.singleShot(3300, finish_peach)
        elif kind == "give_coin":
            cursed = bool(payload.get("cursed", False))
            if cursed:
                self.raincloud_life = 3.4
                self.mood = max(10.0, self.mood - 2.0)
                self._set_state("cry", 3.0)
                self.say("呜哇…明明是天子给的还是从破碗漏掉了…", duration=3.4)
            else:
                self.coins += 1
                self.mood = min(100.0, self.mood + 12.0)
                self._set_state("happy", 3.0)
                self.v_squash = -4.5
                self._spawn_sparkles(8, (255, 220, 75))
                self._spawn_hearts(4)
                self.say("哇！！接住了！天子的好运气太厉害啦！", duration=3.4)
            self._save_config()
            if self.link:
                QTimer.singleShot(900, lambda: self.link and self.link.send_event("coin_result", "tenshi", {"cursed": cursed}))
        elif kind == "tea_party":
            self.do_tea("嗯~热茶配桃子好幸福！", duration=float(payload.get("duration", 8.0)))
        elif kind == "headpat_peer":
            self.do_headpat()
            self.say("呜…被天子摸头，感觉好运都传过来啦…", duration=3.3)
        elif kind == "cheer_together":
            self.do_cheer("加油啊……你要是也变穷了，我可就没地方蹭饭了。", duration=4.8)
        elif kind == "sleep_together":
            self._set_state("sleep", 0.0)
            self.say("抱着猫靠在天子旁边眯一会儿…", duration=3.2)
        elif kind == "comfort_cry":
            self.raincloud_life = 0.0
            self.mood = min(100.0, self.mood + 16.0)
            self._save_config()
            self._set_state("happy", 3.2)
            self._spawn_hearts(6)
            self._spawn_sparkles(8, (255, 215, 95))
            self.say("呜…天子好帅…谢谢你帮我出头！", duration=3.5)
        elif kind == "keystone_tease":
            self._set_state("dizzy", 2.8)
            self.dizzy_stars_life = 2.5
            self.say("呜哇要石太高啦，会头晕的——！", duration=3.3)
        elif kind == "walk_together":
            direction = float(payload.get("dir", 1.0))
            dur = float(payload.get("dur", 5.0))
            self.do_start_walk(direction)
            self.state_duration = dur
            self.say("等等我呀天子，一起散步~", duration=2.8)
        elif kind == "drag_near":
            self._set_state("happy", 2.6)
            self._spawn_hearts(4)
            self.say("啊！天子飞下来啦，欢迎~", duration=2.6)
        elif kind == "pomo_sync":
            mode = str(payload.get("mode", "focus"))
            secs = float(payload.get("seconds", 25 * 60))
            self.start_pomodoro(mode, secs, sync_peer=False)
            self.say("和天子一起陪你专注！", duration=2.8)
        elif kind == "pomo_stop":
            self.stop_pomodoro(sync_peer=False)
        elif kind == "say_reply":
            text = str(payload.get("text", ""))
            if text:
                self.say(text, duration=float(payload.get("duration", 3.2)))

    def _handle_panel_command(self, payload: Dict[str, Any]) -> None:
        op = str(payload.get("op", ""))
        if op == "set_option":
            attr = str(payload.get("attr", ""))
            value = bool(payload.get("value", False))
            if attr in {
                "wasd_control", "flight_enabled",
                "auto_walk",
                "auto_act",
                "show_bubbles",
                "on_top",
                "watch_mode",
                "follow_cursor",
                "work_glasses",
            }:
                self._toggle_opt(attr, value)
        elif op == "action":
            name = str(payload.get("name", ""))
            self.idle_since_interact = 0.0
            actions = {
                "fly": self.do_flight,
                "wave": self._trigger_wave,
                "headpat": self.do_headpat,
                "feed": self.do_feed,
                "tea": self.do_tea,
                "cheer": self.do_cheer,
                "watch": self.do_watch,
                "peek": self.do_peek,
                "fortune": self.do_fortune,
                "coin": self.do_coin_toss,
                "beg": self.do_beg,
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
            if kind in {
                "greet_pair",
                "tea_party",
                "headpat_peer",
                "cheer_together",
                "sleep_together",
            }:
                self.interact_with_tenshi(kind)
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

    def _tick(self, forced_dt: Optional[float] = None) -> None:
        t0 = time.perf_counter()
        if not hasattr(self, "_bridge_last_t"):
            self._bridge_last_t = t0
        real_dt = forced_dt if forced_dt is not None else max(0.001, min(0.05, t0 - self._bridge_last_t))
        self._bridge_last_t = t0

        super()._tick(forced_dt)

        # Handle targeted walk arrival toward Tenshi cleanly
        if self.walk_target_x is not None and not self.dragging:
            if self.state == "walk":
                remaining = self.walk_target_x - self.pos_x
                if abs(remaining) <= 14.0 or (remaining * self.walk_dir < 0):
                    self.pos_x = max(self._min_pos_x(), min(self._max_pos_x(), self.walk_target_x))
                    cb = self.walk_on_arrive
                    self.walk_target_x = None
                    self.walk_on_arrive = None
                    if cb is not None:
                        cb()
            elif self.state == "idle":
                # Walk timer ended just short of target — still complete interaction!
                cb = self.walk_on_arrive
                self.walk_target_x = None
                self.walk_on_arrive = None
                if cb is not None:
                    cb()
            else:
                # Interrupted by drag/click/sleep
                self.walk_target_x = None
                self.walk_on_arrive = None

        if self.link is not None:
            self.link.poll(self._make_snapshot())
            peer = self._tenshi_peer()
            scene.tick(self, peer)
            if peer is not None:
                self.tenshi_comfort_cooldown = max(0.0, self.tenshi_comfort_cooldown - real_dt)
                if (
                    peer.state == "cry"
                    and not self.wasd_control and not peer.extra.get("wasd_control")
                    and self.tenshi_comfort_cooldown <= 0
                    and self.state in ("idle", "watch", "tea")
                    and not self.dragging
                ):
                    self.tenshi_comfort_cooldown = 25.0
                    self.interact_with_tenshi("headpat_peer")

    def _render_onto(self, p):
        super()._render_onto(p)
        scene.paint(self, p)

    def mouseReleaseEvent(self, event) -> None:
        was_dragging = self.dragging
        super().mouseReleaseEvent(event)
        if was_dragging and self.link is not None:
            peer = self._tenshi_peer()
            if peer is not None and abs((self.pos_x + self.win_w * 0.5) - peer.center_x) <= self.sprite_size * 1.45:
                self._face_peer(peer)
                self._set_state("happy", 2.5)
                self._spawn_hearts(4)
                self.say("呼哇，降落在天子旁边啦！", duration=2.6)
                self.link.send_event("drag_near", "tenshi", {})

    def start_pomodoro(self, mode: str, seconds: float, sync_peer: bool = True) -> None:
        super().start_pomodoro(mode, seconds)
        if sync_peer and self.link is not None and self._tenshi_peer() is not None:
            self.link.send_event("pomo_sync", "tenshi", {"mode": mode, "seconds": seconds})

    def stop_pomodoro(self, sync_peer: bool = True) -> None:
        was_active = self.pomo_mode is not None
        super().stop_pomodoro()
        if sync_peer and was_active and self.link is not None and self._tenshi_peer() is not None:
            self.link.send_event("pomo_stop", "tenshi", {})

    def _show_context_menu(self, global_pos: QPoint) -> None:
        # Inject Tenshi interaction submenu seamlessly into Shion's right-click menu
        orig_exec = QMenu.exec_
        pet = self

        def patched_exec(menu_self, *args, **kwargs):
            peer = pet._tenshi_peer()
            first_sep = None
            acts = menu_self.actions()
            if len(acts) > 1:
                first_sep = acts[1]
            sub = QMenu("与比那名居天子互动 (凭依华)", menu_self)
            if peer is not None:
                info = sub.addAction(f"天子已连线  |  心情 {int(peer.mood)}  仙桃 {peer.extra.get('peaches', 0)}")
                info.setEnabled(False)
                sub.addSeparator()
                for label, kind in [
                    ("走过去打招呼", "greet_pair"),
                    ("一起喝热茶", "tea_party"),
                    ("摸摸天子的头", "headpat_peer"),
                    ("凭依华联合欢呼", "cheer_together"),
                    ("靠着天子睡觉", "sleep_together"),
                ]:
                    sub.addAction(label).triggered.connect(lambda _=False, k=kind: pet.interact_with_tenshi(k))
            else:
                sub.addAction("唤出天子一起玩").triggered.connect(pet.launch_tenshi)
            if first_sep is not None:
                menu_self.insertMenu(first_sep, sub)
            else:
                menu_self.addMenu(sub)
            return orig_exec(menu_self, *args, **kwargs)

        QMenu.exec_ = patched_exec
        try:
            super()._show_context_menu(global_pos)
        finally:
            QMenu.exec_ = orig_exec

    def _quit_app(self) -> None:
        self._leave_ride()
        if self.link is not None:
            self.link.close()
        super()._quit_app()


def main() -> int:
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    legacy = read_legacy_shion_status()
    if legacy is not None:
        print(f"[shion_bridge] Note: unmodified Shion Pet (PID {legacy['pid']}) is running separately.")

    SHION_DUO_LOCK.parent.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(SHION_DUO_LOCK))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        print("Interactive Shion bridge is already running.")
        return 0

    pet = LinkedShionPet(smoke_render=False)
    pet.show()
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
