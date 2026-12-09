"""Diagnóstico de memoria/CPU para el laboratorio de concurrencia r3.

Mide la atribución de coste por fase y proceso (padre/hijo) usando
/proc/<pid>/status y /proc/<pid>/smaps_rollup. No cambia el runtime,
ni los presupuestos r3 (+64 MiB RSS), ni toca la campaña de 24 h.
Solo ejecución en CI hospedada (ubuntu-24.04).
"""

import hashlib
import json
import os
import sys
import time
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from sanvic.detection import (
    MODEL_ID,
    MODEL_SHA256,
    MODEL_SIZE_BYTES,
    DetectionSettings,
    YoloXDetector,
    _verified_model_bytes,
)
from sanvic.synthetic import frames, stop_sign_frames, stop_sign_frame


# Constantes del pre-registro r3
NS = 1_000_000_000
CLK_TCK = os.sysconf(os.sysconf_names["SC_CLK_TCK"]) if "SC_CLK_TCK" in os.sysconf_names else 100
STOP_FRAME_SIZE = 640 * 640 * 3  # 1_228_800 B
RECT_FRAME_SIZE = 640 * 360 * 3  # 691_200 B
STOP_SLOTS_BYTES = 7_372_800  # 6 slots
RECT_SLOTS_BYTES = 4_147_200  # 6 slots
MAX_BGR_OWN_STOP = STOP_SLOTS_BYTES + 2 * STOP_FRAME_SIZE  # 9_830_400 B
MAX_BGR_OWN_RECT = RECT_SLOTS_BYTES + 2 * RECT_FRAME_SIZE  # 5_529_600 B
MODEL_PATH = Path("/tmp/r3-yolox.onnx")


@dataclass(frozen=True, slots=True)
class ProcMemSnapshot:
    """Instantánea de memoria de un proceso desde /proc."""
    pid: int
    vm_rss_kib: int
    vm_hwm_kib: int
    rss_kib: int | None = None
    pss_kib: int | None = None
    pss_anon_kib: int | None = None
    pss_file_kib: int | None = None
    pss_shmem_kib: int | None = None
    private_clean_kib: int | None = None
    private_dirty_kib: int | None = None
    shared_clean_kib: int | None = None
    shared_dirty_kib: int | None = None
    private_hugetlb_kib: int | None = None
    timestamp_ns: int = 0

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return {k: v for k, v in d.items() if v is not None}


@dataclass(frozen=True, slots=True)
class ProcCpuSnapshot:
    """Instantánea de CPU de un proceso desde /proc/stat."""
    pid: int
    utime: int
    stime: int
    cutime: int
    cstime: int
    timestamp_ns: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class PhaseMeasurement:
    """Medición completa de una fase (padre + hijo)."""
    phase: str
    parent_mem: ProcMemSnapshot | None = None
    child_mem: ProcMemSnapshot | None = None
    parent_cpu: ProcCpuSnapshot | None = None
    child_cpu: ProcCpuSnapshot | None = None
    ipc_bytes: int = 0
    forwards_completed: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "phase": self.phase,
            "parent_mem": self.parent_mem.to_dict() if self.parent_mem else None,
            "child_mem": self.child_mem.to_dict() if self.child_mem else None,
            "parent_cpu": self.parent_cpu.to_dict() if self.parent_cpu else None,
            "child_cpu": self.child_cpu.to_dict() if self.child_cpu else None,
            "ipc_bytes": self.ipc_bytes,
            "forwards_completed": self.forwards_completed,
        }


def read_proc_status(pid: int) -> dict[str, int]:
    """Lee VmRSS y VmHWM de /proc/<pid>/status en KiB."""
    try:
        with open(f"/proc/{pid}/status") as f:
            data = {}
            for line in f:
                if line.startswith("VmRSS:") or line.startswith("VmHWM:"):
                    parts = line.split()
                    if len(parts) >= 2:
                        data[parts[0][:-1].lower()] = int(parts[1])  # KiB
            return data
    except (OSError, ValueError):
        return {}


def read_smaps_rollup(pid: int) -> dict[str, int]:
    """Lee smaps_rollup de /proc/<pid>/smaps_rollup en KiB."""
    try:
        with open(f"/proc/{pid}/smaps_rollup") as f:
            data = {}
            for line in f:
                parts = line.split()
                if len(parts) >= 2:
                    key = parts[0].lower().rstrip(":")
                    if key in {
                        "rss", "pss", "pss_anon", "pss_file", "pss_shmem",
                        "private_clean", "private_dirty", "shared_clean",
                        "shared_dirty", "private_hugetlb"
                    }:
                        data[key] = int(parts[1])  # KiB
            return data
    except (OSError, ValueError):
        return {}


def read_proc_stat(pid: int) -> dict[str, int]:
    """Lee utime, stime, cutime, cstime de /proc/<pid>/stat en ticks."""
    try:
        with open(f"/proc/{pid}/stat") as f:
            line = f.read().strip()
        # Formato: pid (comm) state ppid ... utime stime cutime cstime ...
        # El comm puede tener espacios y paréntesis, así que parseamos desde el final
        parts = line.split()
        # utime=13, stime=14, cutime=15, cstime=16 (1-indexed)
        return {
            "utime": int(parts[13]),
            "stime": int(parts[14]),
            "cutime": int(parts[15]),
            "cstime": int(parts[16]),
        }
    except (OSError, ValueError, IndexError):
        return {}


def snapshot_mem(pid: int, phase: str) -> ProcMemSnapshot:
    """Toma instantánea completa de memoria de un proceso."""
    status = read_proc_status(pid)
    smaps = read_smaps_rollup(pid)
    return ProcMemSnapshot(
        pid=pid,
        vm_rss_kib=status.get("vmrss", 0),
        vm_hwm_kib=status.get("vmhwm", 0),
        rss_kib=smaps.get("rss"),
        pss_kib=smaps.get("pss"),
        pss_anon_kib=smaps.get("pss_anon"),
        pss_file_kib=smaps.get("pss_file"),
        pss_shmem_kib=smaps.get("pss_shmem"),
        private_clean_kib=smaps.get("private_clean"),
        private_dirty_kib=smaps.get("private_dirty"),
        shared_clean_kib=smaps.get("shared_clean"),
        shared_dirty_kib=smaps.get("shared_dirty"),
        private_hugetlb_kib=smaps.get("private_hugetlb"),
        timestamp_ns=time.monotonic_ns(),
    )


def snapshot_cpu(pid: int) -> ProcCpuSnapshot:
    """Toma instantánea de CPU de un proceso."""
    stat = read_proc_stat(pid)
    return ProcCpuSnapshot(
        pid=pid,
        utime=stat.get("utime", 0),
        stime=stat.get("stime", 0),
        cutime=stat.get("cutime", 0),
        cstime=stat.get("cstime", 0),
        timestamp_ns=time.monotonic_ns(),
    )


def cpu_seconds(utime: int, stime: int, cutime: int = 0, cstime: int = 0) -> float:
    """Convierte ticks a segundos."""
    return (utime + stime + cutime + cstime) / CLK_TCK


def verify_model() -> None:
    """Verifica y aprovisiona el modelo YOLOX-S exacto."""
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    if MODEL_PATH.exists():
        try:
            with open(MODEL_PATH, "rb") as f:
                data = f.read(MODEL_SIZE_BYTES + 1)
            if len(data) == MODEL_SIZE_BYTES and hashlib.sha256(data).hexdigest() == MODEL_SHA256:
                return
        except OSError:
            pass
    # Descargar desde GitHub (mirror oficial OpenCV Zoo)
    import urllib.request
    url = "https://github.com/opencv/opencv_zoo/raw/main/models/object_detection_yolox/yolox_s.onnx"
    urllib.request.urlretrieve(url, MODEL_PATH)
    # Verificar
    with open(MODEL_PATH, "rb") as f:
        data = f.read(MODEL_SIZE_BYTES + 1)
    if len(data) != MODEL_SIZE_BYTES or hashlib.sha256(data).hexdigest() != MODEL_SHA256:
        raise RuntimeError("Model size/SHA-256 mismatch")


def make_detector() -> YoloXDetector:
    """Crea detector con configuración r3."""
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    if cv2.getNumThreads() != 1 or cv2.ocl.useOpenCL():
        raise RuntimeError("Unexpected OpenCV execution settings")
    payload = _verified_model_bytes(MODEL_PATH, MODEL_SIZE_BYTES, MODEL_SHA256)
    net = cv2.dnn.readNetFromONNX(np.frombuffer(payload, dtype=np.uint8))
    net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
    net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
    return YoloXDetector(MODEL_PATH, DetectionSettings())


def run_detector_inference(detector: YoloXDetector, frame: np.ndarray) -> tuple:
    """Ejecuta una inferencia y mide tiempo de CPU del proceso actual."""
    cpu_before = snapshot_cpu(os.getpid())
    start_ns = time.monotonic_ns()
    detections = detector.detect(frame)
    end_ns = time.monotonic_ns()
    cpu_after = snapshot_cpu(os.getpid())
    cpu_used = cpu_seconds(
        cpu_after.utime - cpu_before.utime,
        cpu_after.stime - cpu_before.stime,
    )
    return detections, cpu_used, end_ns - start_ns


# --- Variantes de hijo para descomposición del coste fijo ---

def child_spawn_bare(pipe_out: int, shape: tuple[int, int, int]) -> None:
    """Hijo: solo spawn, sin imports pesados."""
    # Señalizar listo
    os.write(pipe_out, b"R")
    os._exit(0)


def child_imports_only(pipe_out: int, shape: tuple[int, int, int]) -> None:
    """Hijo: imports NumPy + OpenCV."""
    import cv2
    import numpy as np
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    _ = np.__version__  # uso para evitar warning de import no usado
    os.write(pipe_out, b"R")
    os._exit(0)


def child_imports_model(pipe_out: int, shape: tuple[int, int, int]) -> None:
    """Hijo: imports + carga modelo."""
    import cv2
    import numpy as np
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    payload = _verified_model_bytes(MODEL_PATH, MODEL_SIZE_BYTES, MODEL_SHA256)
    net = cv2.dnn.readNetFromONNX(np.frombuffer(payload, dtype=np.uint8))
    net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
    net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
    os.write(pipe_out, b"R")
    os._exit(0)


def child_full_candidate(pipe_out: int, shape: tuple[int, int, int], scene: str) -> None:
    """Hijo: candidato completo (slots + 100 frames + inferencias)."""
    import cv2
    import numpy as np
    from sanvic.detection import YoloXDetector, DetectionSettings, _verified_model_bytes

    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)

    # Crear slots de origen (6 frames)
    if scene == "stop":
        template = stop_sign_frame()
        slots = [template.copy() for _ in range(6)]
    else:
        template = np.zeros((360, 640, 3), dtype=np.uint8)
        cv2.rectangle(template, (20, 100), (100, 230), (210, 210, 210), -1)
        slots = [template.copy() for _ in range(6)]

    payload = _verified_model_bytes(MODEL_PATH, MODEL_SIZE_BYTES, MODEL_SHA256)
    net = cv2.dnn.readNetFromONNX(np.frombuffer(payload, dtype=np.uint8))
    net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
    net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
    detector = YoloXDetector(MODEL_PATH, DetectionSettings())

    os.write(pipe_out, b"R")

    # 100 frames
    if scene == "stop":
        gen = stop_sign_frames(4.0, 25)
    else:
        gen = frames(4.0, 25)

    for i, (ts, frame) in enumerate(gen):
        # Usar slot rotativo
        slot_idx = i % 6
        np.copyto(slots[slot_idx], frame)
        detector.detect(slots[slot_idx])

    os._exit(0)


def parent_with_model(shape: tuple[int, int, int]) -> YoloXDetector:
    """Padre: crea detector y carga modelo (para medir coste en padre)."""
    cv2.setNumThreads(1)
    cv2.ocl.setUseOpenCL(False)
    return make_detector()


def run_variant(
    variant: str,
    scene: str,
    repetitions: int = 3,
) -> list[list[PhaseMeasurement]]:
    """Ejecuta una variante completa con 3 repeticiones."""
    all_reps = []

    for rep in range(repetitions):
        phases = []
        shape = (640, 640, 3) if scene == "stop" else (360, 640, 3)

        # --- Fase 0: antes de spawn ---
        parent_mem_0 = snapshot_mem(os.getpid(), "pre_spawn")
        parent_cpu_0 = snapshot_cpu(os.getpid())
        phases.append(PhaseMeasurement(
            phase="pre_spawn",
            parent_mem=parent_mem_0,
            parent_cpu=parent_cpu_0,
        ))

        if variant == "spawn_bare":
            # Crear pipe para sincronización
            r, w = os.pipe()
            pid = os.fork()
            if pid == 0:
                os.close(r)
                child_spawn_bare(w, shape)
            os.close(w)
            # Esperar señal
            os.read(r, 1)
            os.close(r)
            # Medir hijo
            child_mem = snapshot_mem(pid, "spawn_bare")
            child_cpu = snapshot_cpu(pid)
            phases.append(PhaseMeasurement(
                phase="spawn_bare",
                child_mem=child_mem,
                child_cpu=child_cpu,
            ))
            os.waitpid(pid, 0)

        elif variant == "imports_only":
            r, w = os.pipe()
            pid = os.fork()
            if pid == 0:
                os.close(r)
                child_imports_only(w, shape)
            os.close(w)
            os.read(r, 1)
            os.close(r)
            child_mem = snapshot_mem(pid, "imports_only")
            child_cpu = snapshot_cpu(pid)
            phases.append(PhaseMeasurement(
                phase="imports_only",
                child_mem=child_mem,
                child_cpu=child_cpu,
            ))
            os.waitpid(pid, 0)

        elif variant == "imports_model":
            r, w = os.pipe()
            pid = os.fork()
            if pid == 0:
                os.close(r)
                child_imports_model(w, shape)
            os.close(w)
            os.read(r, 1)
            os.close(r)
            child_mem = snapshot_mem(pid, "imports_model")
            child_cpu = snapshot_cpu(pid)
            phases.append(PhaseMeasurement(
                phase="imports_model",
                child_mem=child_mem,
                child_cpu=child_cpu,
            ))
            os.waitpid(pid, 0)

        elif variant == "full_candidate":
            r, w = os.pipe()
            pid = os.fork()
            if pid == 0:
                os.close(r)
                child_full_candidate(w, shape, scene)
            os.close(w)
            os.read(r, 1)
            os.close(r)

            # Medir tras spawn (hijo listo)
            child_mem_spawn = snapshot_mem(pid, "post_spawn")
            child_cpu_spawn = snapshot_cpu(pid)
            phases.append(PhaseMeasurement(
                phase="post_spawn",
                child_mem=child_mem_spawn,
                child_cpu=child_cpu_spawn,
            ))

            # Medir tras primera inferencia (simular)
            # En candidato real, el hijo hace 100 frames; aquí medimos en puntos
            checkpoints = [25, 50, 75, 100]
            for cp in checkpoints:
                # Esperar un poco para que el hijo avance
                time.sleep(0.01)
                child_mem = snapshot_mem(pid, f"frame_{cp}")
                child_cpu = snapshot_cpu(pid)
                phases.append(PhaseMeasurement(
                    phase=f"frame_{cp}",
                    child_mem=child_mem,
                    child_cpu=child_cpu,
                    forwards_completed=cp,
                ))

            # Drenaje y cierre
            child_mem_drain = snapshot_mem(pid, "drain")
            child_cpu_drain = snapshot_cpu(pid)
            phases.append(PhaseMeasurement(
                phase="drain",
                child_mem=child_mem_drain,
                child_cpu=child_cpu_drain,
            ))

            # Esperar cierre
            _, status = os.waitpid(pid, 0)
            child_mem_close = snapshot_mem(pid, "post_close")
            child_cpu_close = snapshot_cpu(pid)
            phases.append(PhaseMeasurement(
                phase="post_close",
                child_mem=child_mem_close,
                child_cpu=child_cpu_close,
            ))

        elif variant == "parent_with_model":
            # Solo padre con modelo
            snapshot_mem(os.getpid(), "pre_model_load")
            snapshot_cpu(os.getpid())
            parent_with_model(shape)
            parent_mem_after = snapshot_mem(os.getpid(), "post_model_load")
            parent_cpu_after = snapshot_cpu(os.getpid())
            phases.append(PhaseMeasurement(
                phase="model_load",
                parent_mem=parent_mem_after,
                parent_cpu=parent_cpu_after,
            ))

        # --- Fase final: post_all ---
        parent_mem_final = snapshot_mem(os.getpid(), "post_all")
        parent_cpu_final = snapshot_cpu(os.getpid())
        phases.append(PhaseMeasurement(
            phase="post_all",
            parent_mem=parent_mem_final,
            parent_cpu=parent_cpu_final,
        ))

        all_reps.append(phases)

    return all_reps


def compute_attribution(all_reps: list[list[PhaseMeasurement]]) -> dict[str, Any]:
    """Calcula atribución por fase comparando metodologías."""
    # Promediar las 3 repeticiones
    phases_by_name: dict[str, list[PhaseMeasurement]] = defaultdict(list)
    for rep in all_reps:
        for pm in rep:
            phases_by_name[pm.phase].append(pm)

    result = {}
    for phase, measurements in phases_by_name.items():
        # Métricas RSS suma de picos (actual)
        rss_sum_peaks = []
        rss_simultaneous = []
        pss_sum = []
        uss_sum = []

        for m in measurements:
            parent_rss = m.parent_mem.vm_rss_kib if m.parent_mem else 0
            parent_hwm = m.parent_mem.vm_hwm_kib if m.parent_mem else 0
            child_rss = m.child_mem.vm_rss_kib if m.child_mem else 0
            child_hwm = m.child_mem.vm_hwm_kib if m.child_mem else 0

            # Suma de picos (no simultánea)
            rss_sum_peaks.append(parent_hwm + child_hwm)

            # Simultánea (usando RSS actual)
            rss_simultaneous.append(parent_rss + child_rss)

            # PSS suma
            p_parent = m.parent_mem.pss_kib if m.parent_mem and m.parent_mem.pss_kib else 0
            p_child = m.child_mem.pss_kib if m.child_mem and m.child_mem.pss_kib else 0
            pss_sum.append(p_parent + p_child)

            # USS suma (Private_Clean + Private_Dirty + Private_Hugetlb)
            uss_parent = 0
            if m.parent_mem:
                uss_parent = (
                    (m.parent_mem.private_clean_kib or 0) +
                    (m.parent_mem.private_dirty_kib or 0) +
                    (m.parent_mem.private_hugetlb_kib or 0)
                )
            uss_child = 0
            if m.child_mem:
                uss_child = (
                    (m.child_mem.private_clean_kib or 0) +
                    (m.child_mem.private_dirty_kib or 0) +
                    (m.child_mem.private_hugetlb_kib or 0)
                )
            uss_sum.append(uss_parent + uss_child)

        result[phase] = {
            "rss_sum_peaks_kib": {
                "mean": sum(rss_sum_peaks) / len(rss_sum_peaks),
                "min": min(rss_sum_peaks),
                "max": max(rss_sum_peaks),
                "values": rss_sum_peaks,
            },
            "rss_simultaneous_kib": {
                "mean": sum(rss_simultaneous) / len(rss_simultaneous),
                "min": min(rss_simultaneous),
                "max": max(rss_simultaneous),
                "values": rss_simultaneous,
            },
            "pss_sum_kib": {
                "mean": sum(pss_sum) / len(pss_sum),
                "min": min(pss_sum),
                "max": max(pss_sum),
                "values": pss_sum,
            },
            "uss_sum_kib": {
                "mean": sum(uss_sum) / len(uss_sum),
                "min": min(uss_sum),
                "max": max(uss_sum),
                "values": uss_sum,
            },
            "repetitions": len(measurements),
        }

    return result


def main():
    verify_model()

    output_dir = Path("docs/experiments")
    output_dir.mkdir(parents=True, exist_ok=True)

    scenes = ["stop", "rectangle"]
    variants = [
        "spawn_bare",
        "imports_only",
        "imports_model",
        "full_candidate",
        "parent_with_model",
    ]

    all_results = {
        "metadata": {
            "model_id": MODEL_ID,
            "model_sha256": MODEL_SHA256,
            "model_size_bytes": MODEL_SIZE_BYTES,
            "clk_tck": CLK_TCK,
            "repetitions": 3,
            "scenes": scenes,
            "variants": variants,
            "timestamp_ns": time.monotonic_ns(),
        },
        "measurements": {},
    }

    for scene in scenes:
        all_results["measurements"][scene] = {}
        for variant in variants:
            print(f"Running {variant} on {scene}...", flush=True)
            reps = run_variant(variant, scene, repetitions=3)
            all_results["measurements"][scene][variant] = {
                "phases": [[p.to_dict() for p in rep] for rep in reps],
                "attribution": compute_attribution(reps),
            }

    # Guardar JSON
    output_file = output_dir / "concurrency_r3_memory_diag.json"
    with open(output_file, "w") as f:
        json.dump(all_results, f, indent=2)

    print(f"Results written to {output_file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())