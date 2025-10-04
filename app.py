from flask import Flask, jsonify, render_template, send_from_directory
import subprocess
import json
import time
import psutil

app = Flask(__name__)

# Try to import pynvml (preferred)
try:
    import pynvml
    pynvml.nvmlInit()
    NVML_AVAILABLE = True
except Exception:
    NVML_AVAILABLE = False

def get_gpu_info_nvml():
    """Return list of GPU dicts using pynvml."""
    gpus = []
    try:
        count = pynvml.nvmlDeviceGetCount()
        for i in range(count):
            handle = pynvml.nvmlDeviceGetHandleByIndex(i)
            mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
            util = pynvml.nvmlDeviceGetUtilizationRates(handle)
            temp = pynvml.nvmlDeviceGetTemperature(handle, pynvml.NVML_TEMPERATURE_GPU)
            name = pynvml.nvmlDeviceGetName(handle).decode('utf-8')
            power = None
            try:
                power = pynvml.nvmlDeviceGetPowerUsage(handle) / 1000.0  # mW -> W
            except Exception:
                power = None

            procs = []
            try:
                # NVML may support processes listing
                for p in pynvml.nvmlDeviceGetComputeRunningProcesses(handle):
                    procs.append({
                        "pid": p.pid,
                        "used_memory": getattr(p, "usedGpuMemory", None)
                    })
            except Exception:
                procs = []

            gpus.append({
                "index": i,
                "name": name,
                "memory_total": mem.total,
                "memory_used": mem.used,
                "memory_free": mem.free,
                "utilization_gpu": util.gpu,
                "utilization_mem": util.memory,
                "temperature": temp,
                "power_watt": power,
                "processes": procs,
                "timestamp": int(time.time()*1000)
            })
    except Exception as e:
        return {"error": f"NVML error: {str(e)}"}
    return gpus

def parse_nvidia_smi():
    """Fallback: parse nvidia-smi --query --format=csv,json output if NVML not available."""
    try:
        # Use nvidia-smi with query and json output if available
        cmd = [
            "nvidia-smi",
            "--query-gpu=index,name,temperature.gpu,utilization.gpu,utilization.memory,memory.total,memory.used,power.draw",
            "--format=csv,noheader,nounits"
        ]
        out = subprocess.check_output(cmd, universal_newlines=True)
        lines = [l.strip() for l in out.splitlines() if l.strip()]
        gpus = []
        for line in lines:
            # CSV: index, name, temp, util.gpu, util.memory, mem.total, mem.used, power.draw
            parts = [p.strip() for p in line.split(",")]
            if len(parts) < 8:
                continue
            idx = int(parts[0])
            name = parts[1]
            temp = float(parts[2]) if parts[2] else None
            util_gpu = float(parts[3]) if parts[3] else None
            util_mem = float(parts[4]) if parts[4] else None
            mem_total = int(float(parts[5]) * 1024 * 1024)  # MB -> bytes
            mem_used = int(float(parts[6]) * 1024 * 1024)
            power = float(parts[7]) if parts[7] else None
            gpus.append({
                "index": idx,
                "name": name,
                "memory_total": mem_total,
                "memory_used": mem_used,
                "memory_free": mem_total - mem_used if mem_total else None,
                "utilization_gpu": util_gpu,
                "utilization_mem": util_mem,
                "temperature": temp,
                "power_watt": power,
                "processes": [],  # optional: could parse processes via different command
                "timestamp": int(time.time()*1000)
            })
        return gpus
    except Exception as e:
        return {"error": f"nvidia-smi error: {str(e)}"}

@app.route("/api/gpu")
def api_gpu():
    """
    Returns JSON about all GPUs.
    Example structure: [{index:0, name:..., memory_total:..., memory_used:..., utilization_gpu:..., temperature:..., processes: [...]}, ...]
    """
    if NVML_AVAILABLE:
        data = get_gpu_info_nvml()
    else:
        data = parse_nvidia_smi()

    # Add system-level info as helpful context
    system = {
        "cpu_percent": psutil.cpu_percent(interval=None),
        "virtual_memory": psutil.virtual_memory()._asdict(),
        "timestamp": int(time.time()*1000)
    }
    return jsonify({"gpu": data, "system": system, "nvml": NVML_AVAILABLE})

@app.route("/")
def index():
    return render_template("index.html")

# Serve static files normally handled by Flask automatically; included for clarity
@app.route("/static/<path:filename>")
def static_files(filename):
    return send_from_directory("static", filename)

if __name__ == "__main__":
    # For development: use built-in server. For production, use gunicorn.
    app.run(host="0.0.0.0", port=5000, debug=True)
