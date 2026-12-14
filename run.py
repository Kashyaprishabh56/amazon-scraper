#!/usr/bin/env python
"""
Single command launcher for Amazon Scraper
Starts both Flask backend API and frontend HTTP server
"""

import subprocess
import sys
import os
import time
import signal
import threading
from pathlib import Path

PROJECT_DIR = Path(__file__).parent.absolute()
VENV_PYTHON = PROJECT_DIR / ".venv" / "Scripts" / "python.exe"

def check_venv():
    """Check if virtual environment exists"""
    if not VENV_PYTHON.exists():
        print("[ERROR] Virtual environment not found at .venv")
        print("   Create it with: python -m venv .venv")
        return False
    return True

def install_deps():
    """Install all dependencies in virtual environment"""
    print("[INFO] Installing dependencies...")
    deps = [
        "flask", "flask-cors", "playwright", "pandas", 
        "gspread", "oauth2client", "streamlit"
    ]
    for dep in deps:
        subprocess.run([str(VENV_PYTHON), "-m", "pip", "install", dep], 
                      capture_output=True)
    
    # Install playwright browsers
    print("[INFO] Installing Playwright Chromium...")
    subprocess.run([str(VENV_PYTHON), "-m", "playwright", "install", "chromium"], 
                  capture_output=True)
    print("[INFO] Dependencies installed")

def start_backend():
    """Start Flask backend API"""
    backend_script = PROJECT_DIR / "backend.py"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(PROJECT_DIR)
    
    proc = subprocess.Popen(
        [str(VENV_PYTHON), str(backend_script)],
        cwd=PROJECT_DIR,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1
    )
    return proc

def start_frontend():
    """Start HTTP server for frontend"""
    proc = subprocess.Popen(
        [str(VENV_PYTHON), "-m", "http.server", "8080"],
        cwd=PROJECT_DIR,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1
    )
    return proc

def stream_output(proc, prefix):
    """Stream process output with prefix"""
    for line in iter(proc.stdout.readline, ''):
        if line:
            print(f"[{prefix}] {line.rstrip()}")

def wait_for_backend():
    """Wait for backend to be ready"""
    import urllib.request
    for _ in range(30):
        try:
            urllib.request.urlopen("http://localhost:5000/api/health", timeout=2)
            return True
        except:
            time.sleep(0.5)
    return False

def main():
    print("=" * 50)
    print("Amazon Scraper - Single Command Launcher")
    print("=" * 50)
    
    # Check virtual environment
    if not check_venv():
        sys.exit(1)
    
    # Install dependencies if needed
    if not (PROJECT_DIR / ".venv" / "Lib" / "site-packages" / "flask").exists():
        install_deps()
    
    print("\nStarting services...")
    
    # Start backend
    print("   Starting Flask backend on http://localhost:5000...")
    backend_proc = start_backend()
    
    # Start frontend
    print("   Starting frontend on http://localhost:8080...")
    frontend_proc = start_frontend()
    
    # Stream output in background threads
    threading.Thread(target=stream_output, args=(backend_proc, "BACKEND"), daemon=True).start()
    threading.Thread(target=stream_output, args=(frontend_proc, "FRONTEND"), daemon=True).start()
    
    # Wait for backend to be ready
    print("   Waiting for backend to be ready...")
    if wait_for_backend():
        print("\nBackend is ready!")
    else:
        print("\nBackend may still be starting...")
    
    print("\n" + "=" * 50)
    print("Amazon Scraper is running!")
    print("=" * 50)
    print("Frontend:  http://localhost:8080/index.html")
    print("Backend:   http://localhost:5000/api/health")
    print("=" * 50)
    print("\nPress Ctrl+C to stop both services\n")
    
    # Handle shutdown
    def signal_handler(sig, frame):
        print("\n\n🛑 Shutting down...")
        backend_proc.terminate()
        frontend_proc.terminate()
        backend_proc.wait(timeout=5)
        frontend_proc.wait(timeout=5)
        print("✅ Stopped")
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Keep running
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        signal_handler(None, None)

if __name__ == "__main__":
    main()