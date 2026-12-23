"""Start and stop one llama-server on 127.0.0.1 for the multi-model replication.

    python local_server.py start --model qwen3-8b
    python local_server.py status
    python local_server.py stop

All layers go to the GPU. Each slot gets --ctx tokens (default CTX_PER_SLOT). The number of slots is lowered
until the estimate fits the free video memory. ``stop`` only kills the process that ``start``
recorded, and only if that pid still runs the same executable.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

LOCAL = Path(__file__).resolve().parent.parent / "local_models"
STATE = LOCAL / "server.json"
HOST, PORT, CTX_PER_SLOT = "127.0.0.1", 8077, 4096
# kv_bytes: f16 keys and values for all layers, per context token
MODELS = {
    "qwen3-8b": {"file": "Qwen3-8B-Q4_K_M.gguf", "quantization": "Q4_K_M", "kv_bytes": 147456,
                 "sha256": "d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785"},
    "mistral-nemo-12b": {"file": "Mistral-Nemo-Instruct-2407-Q4_K_M.gguf", "quantization": "Q4_K_M",
                         "kv_bytes": 204800,
                         "sha256": "7c1a10d202d8788dbe5628dc962254d10654c853cae6aaeca0618f05490d4a46"},
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 22), b""):
            digest.update(chunk)
    return digest.hexdigest()


def gpu_memory_mib() -> tuple[int, int]:
    """(total, used)."""
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.total,memory.used", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True, check=True).stdout.splitlines()[0]
    total, used = (int(x) for x in out.split(","))
    return total, used


def slots_that_fit(model_bytes: int, kv_bytes: int, free_mib: int, wanted: int,
                   ctx: int = CTX_PER_SLOT, reserve: int = 900) -> int:
    """Largest slot count <= wanted with weights + KV cache + reserve (MiB, for buffers) in free memory."""
    for slots in range(wanted, 0, -1):
        need = (model_bytes + slots * ctx * kv_bytes) / 2 ** 20 + reserve
        if need <= free_mib:
            return slots
    return 0


def server_exe() -> Path:
    found = sorted((LOCAL / "llama").rglob("llama-server.exe"))
    if len(found) != 1:
        raise SystemExit(f"expected one llama-server.exe under {LOCAL / 'llama'}, found {len(found)}")
    return found[0]


def process_image(pid: int) -> str | None:
    """Executable path of a live process, or None."""
    kernel = ctypes.windll.kernel32
    handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        code = ctypes.c_ulong()
        if not kernel.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value != 259:  # STILL_ACTIVE
            return None
        buffer, size = ctypes.create_unicode_buffer(32768), ctypes.c_ulong(32768)
        ok = kernel.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size))
        return buffer.value if ok else None
    finally:
        kernel.CloseHandle(handle)


def read_state() -> dict | None:
    return json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else None


def is_ours(state: dict | None) -> bool:
    if not state:
        return False
    image = process_image(state["pid"])
    return image is not None and Path(image).resolve() == Path(state["exe"]).resolve()


def http_json(path: str, port: int = PORT) -> dict:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(f"http://{HOST}:{port}{path}", timeout=10) as response:
        return json.loads(response.read().decode("utf-8"))


def stop() -> bool:
    state = read_state()
    if not is_ours(state):
        STATE.unlink(missing_ok=True)
        print("no server of ours is running")
        return False
    subprocess.run(["taskkill", "/PID", str(state["pid"]), "/F"], check=True, capture_output=True)
    for _ in range(100):
        if process_image(state["pid"]) is None:
            break
        time.sleep(0.2)
    STATE.unlink(missing_ok=True)
    print(f"stopped pid {state['pid']} ({state['model']})")
    return True


def start(model: str, wanted: int, port: int = PORT, ctx: int = CTX_PER_SLOT, reserve: int = 900) -> dict:
    if is_ours(read_state()):
        raise SystemExit(f"already running: {read_state()['model']} (use stop first)")
    with socket.socket() as probe:
        if probe.connect_ex((HOST, port)) == 0:
            raise SystemExit(f"port {port} is already in use by another program")
    spec = MODELS[model]
    path = LOCAL / "gguf" / spec["file"]
    digest = sha256_file(path)
    if digest != spec["sha256"]:
        raise SystemExit(f"sha256 of {path.name} is {digest}, expected {spec['sha256']}")
    total, used = gpu_memory_mib()
    slots = slots_that_fit(path.stat().st_size, spec["kv_bytes"], total - used, wanted, ctx, reserve)
    if not slots:
        raise SystemExit(f"{model} does not fit: {total - used} MiB free")
    exe = server_exe()
    log = LOCAL / "logs" / f"llama-server_{model}_{time.strftime('%Y%m%d-%H%M%S')}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    cmd = [str(exe), "-m", str(path), "--host", HOST, "--port", str(port), "-ngl", "999",
           "--parallel", str(slots), "-c", str(slots * ctx), "--jinja"]
    with log.open("wb") as out:
        process = subprocess.Popen(cmd, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                   cwd=exe.parent, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP
                                   | subprocess.CREATE_NO_WINDOW)
    state = {"pid": process.pid, "exe": str(exe), "model": model, "file": spec["file"], "sha256": digest,
             "quantization": spec["quantization"], "port": port, "slots": slots, "ctx_per_slot": ctx,
             "cmd": cmd, "log": str(log), "vram_total_mib": total, "vram_used_before_mib": used}
    STATE.write_text(json.dumps(state, indent=2), encoding="utf-8")
    for _ in range(600):
        if process.poll() is not None:
            STATE.unlink(missing_ok=True)
            tail = log.read_text(encoding="utf-8", errors="replace")[-3000:]
            raise SystemExit(f"llama-server exited with {process.returncode}\n{tail}")
        try:
            if http_json("/health", port).get("status") == "ok":
                break
        except (OSError, ValueError):
            pass
        time.sleep(1)
    else:
        stop()
        raise SystemExit("llama-server did not become ready in 10 minutes")
    props = http_json("/props", port)
    n_ctx = (props.get("default_generation_settings") or {}).get("n_ctx")
    state.update(build_info=props.get("build_info"), n_ctx_per_slot=n_ctx,
                 vram_used_loaded_mib=gpu_memory_mib()[1])
    STATE.write_text(json.dumps(state, indent=2), encoding="utf-8")
    if n_ctx is not None and n_ctx < ctx:
        stop()
        raise SystemExit(f"context per slot is {n_ctx}, need {ctx}")
    return state


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("start", "stop", "status"))
    ap.add_argument("--model", choices=sorted(MODELS))
    ap.add_argument("--parallel", type=int, default=4)
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--ctx", type=int, default=CTX_PER_SLOT, help="context tokens per slot")
    ap.add_argument("--reserve", type=int, default=900, help="MiB kept free for buffers in the memory check")
    args = ap.parse_args()
    if args.command == "start":
        if not args.model:
            sys.exit("start needs --model")
        print(json.dumps(start(args.model, args.parallel, args.port, args.ctx, args.reserve), indent=2))
    elif args.command == "stop":
        stop()
    else:
        state = read_state()
        print(json.dumps({"running": is_ours(state), "state": state}, indent=2))


if __name__ == "__main__":
    main()
