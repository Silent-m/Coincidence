"""Starts the Coincidence interface in the browser, without a console window.

Double-click this file (or a desktop shortcut to it). If the interface is
already running, only the browser page is opened again. Stop the interface
with the Exit button in its sidebar; closing the browser tab does not stop it.
To see error messages in a console, use start_coincidence.bat instead.
"""
import os
import subprocess
import sys
import time
import urllib.request
import webbrowser

PORT = 8510
URL = f"http://localhost:{PORT}"
HERE = os.path.dirname(os.path.abspath(__file__))
START_WAIT = 60          # seconds to wait for the interface to answer

# No proxy for localhost, whatever the system settings say
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def running():
    """True if the interface already answers on this computer."""
    try:
        with _opener.open(URL + "/_stcore/health", timeout=2) as r:
            return r.status == 200
    except OSError:
        return False


def python_exe():
    """python.exe next to pythonw.exe (Streamlit needs a console program);
    it is started without a window below."""
    folder, name = os.path.split(sys.executable)
    if name.lower() == "pythonw.exe":
        cand = os.path.join(folder, "python.exe")
        if os.path.exists(cand):
            return cand
    return sys.executable


def tell(text):
    """Message box on Windows (there is no console to print to)."""
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, "Coincidence", 0x10)
    except Exception:
        print(text)


def main():
    if running():
        webbrowser.open(URL)
        return
    # CREATE_NO_WINDOW: the program runs with no visible window; programs it
    # starts later (ssh for downloads) share that hidden console.
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.Popen(
        [python_exe(), "-m", "streamlit", "run", "gui.py",
         "--server.port", str(PORT), "--server.address", "localhost",
         "--browser.gatherUsageStats", "false"],
        cwd=HERE, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, creationflags=flags)
    end = time.time() + START_WAIT
    while time.time() < end:
        if running():
            return                      # Streamlit opens the browser itself
        if proc.poll() is not None:
            tell("The interface did not start.\n"
                 "Start start_coincidence.bat to see the error message.\n\n"
                 "Не удалось запустить программу.\n"
                 "Запустите start_coincidence.bat: в его окне будет видно "
                 "сообщение об ошибке.")
            return
        time.sleep(1)


if __name__ == "__main__":
    main()
