#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""一键启动「依神紫苑 × 比那名居天子」双人桌宠。

先用 Tenshi 的虚拟环境 Python 启动天子，等待她的 PetLink 信标出现，
再启动 shion_bridge.py（它会加载本机 shion-pet 的新版 shion_pet.py，
保留 WASD/M 手动控制）。如果检测到单人版紫苑，会先礼貌关闭再切换为
互动版；所有双人状态共用原来的存档。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional

APP_DIR = Path(__file__).resolve().parent
SHION_DIR = Path(
    os.environ.get("SHION_PET_DIR", str(APP_DIR.parent / "shion-pet"))
).expanduser().resolve()
TENSHI_SCRIPT = APP_DIR / "tenshi_pet.py"
SHION_BRIDGE_SCRIPT = APP_DIR / "shion_bridge.py"
PEERS_DIR = Path.home() / ".config" / "touhou_pets" / "peers"
TENSHI_LOCK_PATH = Path.home() / ".config" / "touhou_pets" / "tenshi_pet.lock"
SHION_DUO_LOCK_PATH = Path.home() / ".config" / "touhou_pets" / "shion_duo.lock"
PEER_TTL_SECONDS = 3.2

if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

from pet_link import _pid_alive, read_legacy_shion_status, stop_legacy_shion


def _pythonw() -> Path:
    candidate = APP_DIR / ".venv" / "Scripts" / "pythonw.exe"
    if candidate.exists():
        return candidate
    exe = Path(sys.executable)
    if os.name == "nt" and exe.name.lower() == "python.exe":
        alt = exe.with_name("pythonw.exe")
        if alt.exists():
            return alt
    return exe


def _lock_pid(path: Path) -> Optional[int]:
    try:
        lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
        return int(lines[0].strip()) if lines else None
    except Exception:
        return None


def _lock_held(path: Path) -> bool:
    pid = _lock_pid(path)
    return bool(pid and _pid_alive(pid))


def _peer_online(pet_id: str) -> bool:
    path = PEERS_DIR / f"{pet_id}.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return (
            time.time() - float(data.get("ts", 0.0)) <= PEER_TTL_SECONDS
            and _pid_alive(int(data.get("pid", 0)))
        )
    except Exception:
        return False


def _spawn(script: Path) -> bool:
    env = os.environ.copy()
    env["SHION_PET_DIR"] = str(SHION_DIR)
    kwargs = {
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
        subprocess.Popen([str(_pythonw()), str(script)], **kwargs)
        return True
    except OSError as exc:
        print(f"无法启动 {script.name}：{exc}", file=sys.stderr)
        return False


def _wait_for_peer(pet_id: str, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if _peer_online(pet_id):
            return True
        time.sleep(0.1)
    return _peer_online(pet_id)


def main() -> int:
    if not SHION_BRIDGE_SCRIPT.exists():
        print(f"找不到 {SHION_BRIDGE_SCRIPT}", file=sys.stderr)
        return 1
    if not (SHION_DIR / "shion_pet.py").exists():
        print(
            f"找不到 {SHION_DIR / 'shion_pet.py'}；请确认 shion-pet 与 tenshi-pet 位于桌面同级目录，"
            "或设置环境变量 SHION_PET_DIR。",
            file=sys.stderr,
        )
        return 1
    if not TENSHI_SCRIPT.exists():
        print(f"找不到 {TENSHI_SCRIPT}", file=sys.stderr)
        return 1

    legacy = read_legacy_shion_status()
    if legacy is not None:
        print("检测到单人版紫苑，正在切换到双人互动版…")
        if not stop_legacy_shion(timeout=2.5):
            print("未能关闭单人版紫苑；请先退出她，再重新运行本脚本。", file=sys.stderr)
            return 1

    # 先保证天子已启动，等她上线之后紫苑 bridge 会自动靠过去。
    if not _lock_held(TENSHI_LOCK_PATH):
        if not _spawn(TENSHI_SCRIPT):
            return 1
    if not _wait_for_peer("tenshi", 5.0):
        print("天子还没有上线，稍后仍会继续启动互动版紫苑。", file=sys.stderr)

    # 紫苑互动 bridge 自己用 shion_duo.lock 防重复。
    if not _lock_held(SHION_DUO_LOCK_PATH):
        if not _spawn(SHION_BRIDGE_SCRIPT):
            return 1
        if not _wait_for_peer("shion", 5.0):
            print("互动版紫苑还没有上线，请稍后用控制面板查看。", file=sys.stderr)
    elif not _peer_online("shion"):
        # bridge 进程还在启动中。
        _wait_for_peer("shion", 3.0)

    if _peer_online("tenshi") and _peer_online("shion"):
        print("双人桌宠已启动：依神紫苑 × 比那名居天子。")
        return 0
    print("启动完成，但还有桌宠尚未上线；可打开控制面板查看状态。", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
