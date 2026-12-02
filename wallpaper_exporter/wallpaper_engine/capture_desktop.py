"""Run Wallpaper Engine commands on a private, non-interactive Windows desktop."""

from __future__ import annotations

import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from threading import Event


@contextmanager
def private_render_window(
    exe: Path, name: str, open_command: list[str], close_command: list[str],
    timeout: float, cancel_event: Event | None,
):
    import pywintypes
    import win32con
    import win32event
    import win32gui
    import win32job
    import win32process
    import win32service

    # The engine may spawn a separate UI process on cold start. Scope the
    # entire private process tree to this capture, including cancellation.
    job = win32job.CreateJobObject(None, f"{name}-processes")
    limits = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)
    limits["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    win32job.SetInformationJobObject(job, win32job.JobObjectExtendedLimitInformation, limits)
    desktop = win32service.CreateDesktop(name, 0, win32con.GENERIC_ALL, None)

    def launch(command):
        startup = win32process.STARTUPINFO()
        startup.lpDesktop = name
        process, thread, _, _ = win32process.CreateProcess(
            str(exe), subprocess.list2cmdline(command), None, None, False,
            win32con.CREATE_SUSPENDED, None, None, startup,
        )
        try:
            win32job.AssignProcessToJobObject(job, process)
            win32process.ResumeThread(thread)
        except Exception:
            win32process.TerminateProcess(process, 1)
            process.Close()
            raise
        finally:
            thread.Close()
        return process

    def finish_process(handle, timeout_ms):
        try:
            if win32event.WaitForSingleObject(handle, timeout_ms) == win32event.WAIT_TIMEOUT:
                win32process.TerminateProcess(handle, 0)
                win32event.WaitForSingleObject(handle, 1500)
        finally:
            handle.Close()

    process = None
    try:
        process = launch(open_command)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError("已取消抓图")
            try:
                windows = desktop.EnumDesktopWindows()
            except pywintypes.error as exc:
                if exc.winerror != 0:  # Empty desks may report FALSE with ERROR_SUCCESS.
                    raise
                windows = []
            for hwnd in windows:
                if win32gui.GetWindowText(hwnd) == name and win32gui.IsWindowVisible(hwnd):
                    yield int(hwnd)
                    return
            time.sleep(0.05)
        raise TimeoutError("等待 Wallpaper Engine 后台渲染窗口超时")
    finally:
        try:
            if process is not None:
                try:
                    finish_process(launch(close_command), 3000)
                finally:
                    finish_process(process, 1500)
        finally:
            job.Close()
            desktop.CloseDesktop()
