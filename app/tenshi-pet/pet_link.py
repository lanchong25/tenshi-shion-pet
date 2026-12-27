#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Localhost UDP/JSON IPC bus for interactive Touhou desktop pets (Tenshi <-> Shion).

Everything stays strictly on 127.0.0.1 loopback and ~/.config/touhou_pets/.
No external network traffic, no code injection into unmodified processes.
"""

from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

CONFIG_ROOT = Path.home() / ".config" / "touhou_pets"
PEERS_DIR = CONFIG_ROOT / "peers"
SHION_LEGACY_LOCK = Path.home() / ".config" / "shion_pet" / "shion_pet.lock"
SHION_LEGACY_STATE = Path.home() / ".config" / "shion_pet" / "state.json"

HEARTBEAT_INTERVAL = 0.25
PEER_TTL_SECONDS = 3.2


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        # Windows 上的 os.kill(pid, 0) 会抛出 WinError 87，不能用来探测进程。
        import ctypes
        from ctypes import wintypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        STILL_ACTIVE = 259
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        handle = kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid)
        )
        if not handle:
            # 拒绝访问通常表示进程存在但受保护；其余错误按不存在处理。
            return ctypes.get_last_error() == 5
        try:
            exit_code = wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                return True
            return exit_code.value == STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def read_legacy_shion_status() -> Optional[Dict[str, Any]]:
    """Read-only check for an unmodified standalone Shion Pet instance."""
    if not SHION_LEGACY_LOCK.exists():
        return None
    try:
        lines = SHION_LEGACY_LOCK.read_text(encoding="utf-8", errors="ignore").splitlines()
        pid = int(lines[0].strip()) if lines else 0
    except Exception:
        return None
    if not _pid_alive(pid):
        return None
    state: Dict[str, Any] = {}
    try:
        if SHION_LEGACY_STATE.exists():
            state = json.loads(SHION_LEGACY_STATE.read_text(encoding="utf-8"))
    except Exception:
        state = {}
    return {
        "pid": pid,
        "name": lines[1].strip() if len(lines) > 1 else "依神紫苑",
        "mood": float(state.get("mood", 50.0)),
        "hunger": float(state.get("hunger", 50.0)),
        "coins": int(state.get("coins", 0)),
        "sprite_size": int(state.get("sprite_size", 220)),
    }


def stop_legacy_shion(timeout: float = 2.5) -> bool:
    """Politely ask an unmodified standalone Shion Pet process to close (SIGTERM)."""
    info = read_legacy_shion_status()
    if not info:
        return True
    pid = int(info["pid"])
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError:
        return True
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not _pid_alive(pid):
            return True
        time.sleep(0.08)
    return not _pid_alive(pid)


@dataclass
class PeerSnapshot:
    pet_id: str
    display_name: str
    pid: int
    port: int
    screen: int = 0
    x: float = 0.0
    y: float = 0.0
    w: float = 0.0
    h: float = 0.0
    center_x: float = 0.0
    floor_y: float = 0.0
    sprite_size: int = 220
    state: str = "idle"
    facing_right: bool = False
    mood: float = 80.0
    hunger: float = 80.0
    coins: int = 0
    pomo_mode: Optional[str] = None
    pomo_remaining: float = 0.0
    ts: float = 0.0
    extra: Dict[str, Any] = field(default_factory=dict)

    @property
    def center_y(self) -> float:
        return self.y + self.h * 0.58

    def to_dict(self) -> Dict[str, Any]:
        return {
            "pet_id": self.pet_id,
            "display_name": self.display_name,
            "pid": self.pid,
            "port": self.port,
            "screen": self.screen,
            "x": round(self.x, 1),
            "y": round(self.y, 1),
            "w": round(self.w, 1),
            "h": round(self.h, 1),
            "center_x": round(self.center_x, 1),
            "floor_y": round(self.floor_y, 1),
            "sprite_size": self.sprite_size,
            "state": self.state,
            "facing_right": self.facing_right,
            "mood": round(self.mood, 1),
            "hunger": round(self.hunger, 1),
            "coins": self.coins,
            "pomo_mode": self.pomo_mode,
            "pomo_remaining": round(self.pomo_remaining, 1),
            "ts": self.ts,
            "extra": self.extra,
        }

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> "PeerSnapshot":
        return cls(
            pet_id=str(d.get("pet_id", "")),
            display_name=str(d.get("display_name", "")),
            pid=int(d.get("pid", 0)),
            port=int(d.get("port", 0)),
            screen=int(d.get("screen", 0)),
            x=float(d.get("x", 0.0)),
            y=float(d.get("y", 0.0)),
            w=float(d.get("w", 0.0)),
            h=float(d.get("h", 0.0)),
            center_x=float(d.get("center_x", 0.0)),
            floor_y=float(d.get("floor_y", 0.0)),
            sprite_size=int(d.get("sprite_size", 220)),
            state=str(d.get("state", "idle")),
            facing_right=bool(d.get("facing_right", False)),
            mood=float(d.get("mood", 80.0)),
            hunger=float(d.get("hunger", 80.0)),
            coins=int(d.get("coins", 0)),
            pomo_mode=d.get("pomo_mode"),
            pomo_remaining=float(d.get("pomo_remaining", 0.0)),
            ts=float(d.get("ts", 0.0)),
            extra=dict(d.get("extra", {}) or {}),
        )


class PetLink:
    """Non-blocking loopback UDP peer-to-peer bus for Qt desktop pets."""

    def __init__(
        self,
        pet_id: str,
        display_name: str,
        on_event: Optional[Callable[[str, str, Dict[str, Any]], None]] = None,
    ) -> None:
        self.pet_id = pet_id
        self.display_name = display_name
        self.pid = os.getpid()
        self.on_event = on_event

        PEERS_DIR.mkdir(parents=True, exist_ok=True)
        self.peer_file = PEERS_DIR / f"{self.pet_id}.json"

        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.setblocking(False)
        self.port = self.sock.getsockname()[1]

        self.peers: Dict[str, PeerSnapshot] = {}
        self._last_registry_scan = 0.0
        self._last_beacon_sent = 0.0
        self._last_file_write = 0.0
        self._seq = 0
        self._closed = False

    def _write_peer_file(self, snap: PeerSnapshot) -> None:
        try:
            tmp = self.peer_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(snap.to_dict(), ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, self.peer_file)
        except Exception:
            pass

    def _scan_registry(self, now: float) -> None:
        if now - self._last_registry_scan < 0.8:
            return
        self._last_registry_scan = now
        if not PEERS_DIR.exists():
            return
        seen: set[str] = set()
        for f in PEERS_DIR.glob("*.json"):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                snap = PeerSnapshot.from_dict(data)
            except Exception:
                continue
            if not snap.pet_id or snap.pet_id == self.pet_id or snap.port <= 0:
                continue
            if (now - snap.ts > PEER_TTL_SECONDS) or (not _pid_alive(snap.pid)):
                try:
                    if not _pid_alive(snap.pid):
                        f.unlink(missing_ok=True)
                except Exception:
                    pass
                continue
            seen.add(snap.pet_id)
            prev = self.peers.get(snap.pet_id)
            # Keep fresher UDP snapshot if one arrived recently
            if prev is None or snap.ts >= prev.ts:
                self.peers[snap.pet_id] = snap
        # Drop expired peers
        for pid_key in list(self.peers.keys()):
            p = self.peers[pid_key]
            if (now - p.ts > PEER_TTL_SECONDS) or (not _pid_alive(p.pid)):
                self.peers.pop(pid_key, None)

    def _send_raw(self, port: int, payload: Dict[str, Any]) -> None:
        if self._closed or port <= 0:
            return
        try:
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            if len(raw) <= 60000:
                self.sock.sendto(raw, ("127.0.0.1", port))
        except Exception:
            pass

    def send_event(
        self,
        kind: str,
        to_id: Optional[str] = None,
        payload: Optional[Dict[str, Any]] = None,
    ) -> int:
        """Send an interaction event to a specific peer (or broadcast to all known peers)."""
        self._seq += 1
        msg = {
            "type": "event",
            "seq": self._seq,
            "from": self.pet_id,
            "to": to_id or "*",
            "kind": kind,
            "payload": payload or {},
            "ts": time.time(),
        }
        targets = (
            [self.peers[to_id]]
            if (to_id and to_id in self.peers)
            else list(self.peers.values())
        )
        sent = 0
        for peer in targets:
            self._send_raw(peer.port, msg)
            sent += 1
        return sent

    def poll(self, my_snapshot: PeerSnapshot, force_beacon: bool = False) -> None:
        """Receive pending UDP packets and refresh peer discovery & heartbeat."""
        if self._closed:
            return
        now = time.time()
        my_snapshot.pet_id = self.pet_id
        my_snapshot.display_name = self.display_name
        my_snapshot.pid = self.pid
        my_snapshot.port = self.port
        my_snapshot.ts = now

        # 1. Drain incoming packets
        for _ in range(64):
            try:
                raw, _addr = self.sock.recvfrom(65535)
            except BlockingIOError:
                break
            except Exception:
                break
            try:
                msg = json.loads(raw.decode("utf-8"))
            except Exception:
                continue
            mtype = msg.get("type")
            sender = str(msg.get("from", ""))
            if not sender or sender == self.pet_id:
                continue
            if mtype == "beacon":
                snap = PeerSnapshot.from_dict(msg.get("snapshot", {}))
                if snap.pet_id and snap.port > 0:
                    snap.ts = now
                    self.peers[snap.pet_id] = snap
            elif mtype == "bye":
                self.peers.pop(sender, None)
            elif mtype == "event":
                target = str(msg.get("to", "*"))
                if target not in ("*", self.pet_id):
                    continue
                if self.on_event is not None:
                    try:
                        self.on_event(
                            str(msg.get("kind", "")),
                            sender,
                            dict(msg.get("payload", {}) or {}),
                        )
                    except Exception as exc:
                        print(f"[PetLink:{self.pet_id}] event error: {exc}")

        # 2. Scan peer registry
        self._scan_registry(now)

        # 3. Write registry file periodically (keeps peers discovering each other)
        if force_beacon or (now - self._last_file_write >= 0.85):
            self._last_file_write = now
            self._write_peer_file(my_snapshot)

        # 4. Send direct UDP beacon to active peers
        if force_beacon or (now - self._last_beacon_sent >= HEARTBEAT_INTERVAL):
            self._last_beacon_sent = now
            packet = {
                "type": "beacon",
                "from": self.pet_id,
                "snapshot": my_snapshot.to_dict(),
                "ts": now,
            }
            for peer in list(self.peers.values()):
                self._send_raw(peer.port, packet)

    def get_peer(self, pet_id: str) -> Optional[PeerSnapshot]:
        snap = self.peers.get(pet_id)
        if snap is None:
            return None
        if time.time() - snap.ts > PEER_TTL_SECONDS or not _pid_alive(snap.pid):
            self.peers.pop(pet_id, None)
            return None
        return snap

    def all_peers(self) -> List[PeerSnapshot]:
        now = time.time()
        return [
            p
            for p in list(self.peers.values())
            if now - p.ts <= PEER_TTL_SECONDS and _pid_alive(p.pid)
        ]

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        msg = {"type": "bye", "from": self.pet_id, "ts": time.time()}
        for peer in list(self.peers.values()):
            try:
                raw = json.dumps(msg).encode("utf-8")
                self.sock.sendto(raw, ("127.0.0.1", peer.port))
            except Exception:
                pass
        try:
            self.peer_file.unlink(missing_ok=True)
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass


def spawn_detached(cmd: List[str], cwd: Optional[Path] = None) -> subprocess.Popen:
    """Launch a sibling pet process cleanly detached from stdout/stderr pipes."""
    return subprocess.Popen(
        cmd,
        cwd=str(cwd) if cwd else None,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
