from __future__ import annotations

import platform
import subprocess


def command_for_action(action: str) -> list[str] | None:
    action = str(action or '').lower().strip()
    system = platform.system().lower()

    if action == 'sleep':
        if system == 'windows':
            return ['rundll32.exe', 'powrprof.dll,SetSuspendState', '0,1,0']
        if system == 'darwin':
            return ['pmset', 'sleepnow']
        return ['systemctl', 'suspend']

    if action == 'shutdown':
        if system == 'windows':
            return ['shutdown', '/s', '/t', '30', '/c', 'Open Download Manager queue completed']
        if system == 'darwin':
            return ['osascript', '-e', 'tell app "System Events" to shut down']
        return ['systemctl', 'poweroff']

    return None


def perform_system_action(action: str) -> bool:
    command = command_for_action(action)
    if command is None:
        return False
    subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True
