"""Launch the isolated Java/H2, Paddle/Tesseract and llama.cpp demo on loopback."""
import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import time
from urllib.request import ProxyHandler, build_opener
import webbrowser

URL = "http://127.0.0.1:8913"
RELEASE = "local-qwen3-lora-cpu.v10.5.4"
REQUIRED = {"vietdoc.jar", "vietdoc.gguf", "jre/bin/java.exe", "llama/llama-server.exe",
            "python/python.exe", "scripts/offline_qwen_server.py", f"models/{RELEASE}/manifest.json"}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_bundle(root):
    pins = json.loads((root / "bundle.json").read_bytes())
    if not isinstance(pins, dict) or not REQUIRED.issubset(pins):
        raise ValueError("Missing required bundle checksums")
    for file, expected in pins.items():
        path = (root / file).resolve(strict=True)
        if not path.is_relative_to(root) or sha(path) != expected:
            raise ValueError(f"Unexpected file hash: {file}")
    return pins


def start(stack, work, name, command, env, url, expected):
    log = stack.enter_context((work / (name + ".log")).open("wb"))
    child = subprocess.Popen(command, cwd=work, env=env, stdin=subprocess.DEVNULL,
                             stdout=log, stderr=subprocess.STDOUT)
    stack.callback(child.wait, timeout=15)
    stack.callback(child.terminate)
    client = build_opener(ProxyHandler({}))
    # Cold DLL/model loading is outside the 180 s per-document compute budget.
    deadline = time.monotonic() + (480 if name == "ocr" else 180)
    while child.poll() is None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        try:
            with client.open(url, timeout=min(2, remaining)) as response:
                if json.load(response).get("status") == expected:
                    print(name, "ready", child.pid, flush=True)
                    return child
        except OSError:
            pass
        time.sleep(max(0, min(0.5, deadline - time.monotonic())))
    raise RuntimeError(f"{name} not ready, see {log.name}")


def model_command(root):
    # llama.cpp keeps a separate RAM cache for idle slots even with prompt reuse off.
    return [root / "llama/llama-server.exe", "--offline", "-m", root / "vietdoc.gguf",
            "--host", "127.0.0.1", "--port", "8915", "-c", "11264", "-np", "1",
            "-t", "6", "-ngl", "0", "--no-webui", "--no-context-shift",
            "--no-cache-prompt", "--cache-ram", "0", "--log-disable"]


def check_ports():
    for port in (8913, 8914, 8915):
        with socket.socket() as sock:
            try:
                sock.bind(("127.0.0.1", port))
            except OSError:
                raise SystemExit(f"Khong the mo cong {port}. Kiem tra phien VietDoc hoac luot cham dang chay.") from None


# A local control belongs to this launcher only. No browser shutdown endpoint.
STOP_CONFIRMED = 42
STOP_WINDOW = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()
$form = New-Object Windows.Forms.Form
$form.Text = 'VietDoc | Điều khiển'
$form.StartPosition = 'CenterScreen'
$form.FormBorderStyle = 'FixedDialog'
$form.MaximizeBox = $false
$form.ClientSize = New-Object Drawing.Size(372, 134)
$form.Font = New-Object Drawing.Font('Segoe UI', 10)
$label = New-Object Windows.Forms.Label
$label.SetBounds(15,12,344,48)
$label.Text = "VietDoc đang chạy trên máy này.`nHãy lưu bản sửa trước khi dừng."
$open = New-Object Windows.Forms.Button
$open.Text = 'Mở VietDoc'
$open.SetBounds(16,77,158,38)
$open.Add_Click({ Start-Process 'http://127.0.0.1:8913/' })
$stop = New-Object Windows.Forms.Button
$stop.Text = 'Dừng VietDoc'
$stop.SetBounds(188,77,168,38)
$stop.BackColor = [Drawing.Color]::FromArgb(15,112,91)
$stop.ForeColor = [Drawing.Color]::White
$stop.Add_Click({ $form.Close() })
$form.Controls.AddRange(@($label,$open,$stop))
$form.Add_FormClosing({
    param($sender,$eventArgs)
    $choice = [Windows.Forms.MessageBox]::Show($form,
        'Dừng ứng dụng, OCR và Qwen? Tác vụ đang chạy sẽ bị ngắt. Dữ liệu đã lưu vẫn được giữ.',
        'Dừng VietDoc', 'YesNo', 'Question', 'Button2')
    if ($choice -ne 'Yes') { $eventArgs.Cancel = $true } else { $form.Tag = 'stop' }
})
[Windows.Forms.Application]::Run($form)
if ($form.Tag -eq 'stop') { exit 42 }
"""


def start_stop_window(stack, *, headless):
    if headless or os.name != "nt":
        return None
    exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        control = subprocess.Popen(
            [str(exe), "-NoProfile", "-STA", "-Command", STOP_WINDOW],
            stdin=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except OSError:
        print("Khong mo duoc cua so dieu khien. Nhan Ctrl+C de dung.", flush=True)
        return None
    stack.callback(control.wait, timeout=10)
    stack.callback(control.terminate)
    return control


def stop_requested(exit_code):
    return exit_code == STOP_CONFIRMED


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    root = args.bundle.resolve()
    check_ports()
    print("Dang kiem tra VietDoc va mo hinh tren may...", flush=True)
    pins = verify_bundle(root)
    check_ports()
    work = root / "runtime"
    (work / "attempts").mkdir(parents=True, exist_ok=True)
    tmp = work / "temp"
    tmp.mkdir(exist_ok=True)
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "SYSTEMROOT", "WINDIR", "USERPROFILE", "HOMEDRIVE", "HOMEPATH",
        "LOCALAPPDATA", "APPDATA", "PROGRAMFILES", "PROGRAMDATA", "PATH", "COMSPEC",
        "PATHEXT", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE"}}
    env.update(TEMP=str(tmp), TMP=str(tmp), TMPDIR=str(tmp))
    compute_key, model_key = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    with ExitStack() as stack:
        model = start(stack, work, "qwen", model_command(root),
            dict(env, LLAMA_API_KEY=model_key), "http://127.0.0.1:8915/health", "ok")
        worker = start(stack, work, "ocr", [root / "python/python.exe", "-B", root / "scripts/offline_qwen_server.py"],
            dict(env, PYTHONPATH=os.pathsep.join(map(str, [root / "libs", root / "extras", root / "torchlibs", root / "src"])),
                 PYTHONUTF8="1", PYTHONNOUSERSITE="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                 # VietOCR decodes small line crops serially. Keep BLAS pools
                 # independent of the detector's four threads and llama.cpp.
                 PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="true", OMP_NUM_THREADS="1",
                 MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
                 VIETDOC_MODELS_DIR=str(root / "models"), VIETDOC_ATTEMPTS_DIR=str(work / "attempts"),
                 VIETDOC_CONTRACTS_DIR=str(root / "specs/contracts"), VIETDOC_PIPELINE_MANIFEST_ID=RELEASE,
                 VIETDOC_SERVICE_TOKEN=compute_key, LLAMA_API_KEY=model_key,
                 VIETDOC_GGUF_SHA256=pins["vietdoc.gguf"]), "http://127.0.0.1:8914/health/ready", "READY")
        java = start(stack, work, "java", [root / "jre/bin/java.exe", "-Xmx512m", f"-Djava.io.tmpdir={tmp}", "-jar",
            root / "vietdoc.jar", "--server.address=127.0.0.1", "--spring.config.location=classpath:/"],
            dict(env, SERVER_PORT="8913", AI_WORKER_URL="http://127.0.0.1:8914/internal/v1/compute",
                 AI_WORKER_TOKEN=compute_key, AI_MODE="http", AI_ATTEMPTS_ROOT=str(work / "attempts"),
                 PIPELINE_MANIFEST=RELEASE, STORAGE_ROOT="./storage",
                 DATABASE_URL="jdbc:h2:file:./vietdoc;MODE=PostgreSQL;DATABASE_TO_LOWER=TRUE;DEFAULT_NULL_ORDERING=HIGH"),
            URL + "/health/ready", "UP")
        print("VietDoc CPU ready", URL, flush=True)
        if not args.no_browser:
            webbrowser.open(URL)
        control = start_stop_window(stack, headless=args.no_browser)
        while all(p.poll() is None for p in (java, worker, model)):
            code = control.poll() if control is not None else None
            if stop_requested(code):
                print("Dang dung VietDoc...", flush=True)
                return
            if code is not None:
                print("Khong mo duoc cua so dieu khien. Nhan Ctrl+C de dung.", flush=True)
                control = None
            time.sleep(0.5)
        raise RuntimeError("A service stopped unexpectedly")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
