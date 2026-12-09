"""Child process for DIAG-M-R3-MEM-20261209.

Only standard-library modules are imported at module scope so that the
``bare`` variant really starts without NumPy, OpenCV or the project package.
The heavier imports happen inside :func:`child_main`, after the first
snapshot, and are therefore attributed to a concrete phase.

This module has no product entry point. It is spawned by
``concurrency_r3_memory_diag.py`` on a hosted Linux runner.
"""

import json
import os
import time

MIB = 1024 * 1024
SMAPS_KEYS = {
    "Rss",
    "Pss",
    "Pss_Anon",
    "Pss_File",
    "Pss_Shmem",
    "Shared_Clean",
    "Shared_Dirty",
    "Private_Clean",
    "Private_Dirty",
    "Private_Hugetlb",
    "Shared_Hugetlb",
    "Anonymous",
    "AnonHugePages",
}
STATUS_KEYS = {"VmRSS", "VmHWM", "VmSize"}


def json_bytes(value):
    return json.dumps(value, separators=(",", ":"), allow_nan=False).encode("ascii")


def clock_ticks():
    return os.sysconf("SC_CLK_TCK")


def read_stat(pid):
    """Return cumulative ``utime+stime`` ticks and seconds for ``pid``."""

    with open(f"/proc/{pid}/stat", encoding="ascii") as handle:
        line = handle.read()
    fields = line.rsplit(")", 1)[1].split()
    ticks = int(fields[11]) + int(fields[12])
    return ticks, ticks / clock_ticks()


def _read_numeric(path, wanted):
    values = {}
    with open(path, encoding="ascii") as handle:
        for line in handle:
            name, separator, rest = line.partition(":")
            if not separator or name not in wanted:
                continue
            parts = rest.split()
            if not parts:
                continue
            try:
                values[name] = int(parts[0]) * 1024
            except ValueError:
                continue
    missing = sorted(wanted - values.keys())
    return values, missing


def snapshot(pid):
    """Read RSS/peak and the PSS/USS split; absent fields become ``null``."""

    status, status_missing = _read_numeric(f"/proc/{pid}/status", STATUS_KEYS)
    smaps, smaps_missing = _read_numeric(f"/proc/{pid}/smaps_rollup", SMAPS_KEYS)
    private = [smaps.get(name) for name in ("Private_Clean", "Private_Dirty", "Private_Hugetlb")]
    uss = None if any(value is None for value in private) else sum(private)
    return {
        "pid": pid,
        "rss_status": status.get("VmRSS"),
        "hwm_status": status.get("VmHWM"),
        "vmsize": status.get("VmSize"),
        "rss_smaps": smaps.get("Rss"),
        "pss": smaps.get("Pss"),
        "pss_anon": smaps.get("Pss_Anon"),
        "pss_file": smaps.get("Pss_File"),
        "pss_shmem": smaps.get("Pss_Shmem"),
        "uss": uss,
        "private_clean": smaps.get("Private_Clean"),
        "private_dirty": smaps.get("Private_Dirty"),
        "private_hugetlb": smaps.get("Private_Hugetlb"),
        "shared_clean": smaps.get("Shared_Clean"),
        "shared_dirty": smaps.get("Shared_Dirty"),
        "shared_hugetlb": smaps.get("Shared_Hugetlb"),
        "anonymous": smaps.get("Anonymous"),
        "anon_hugepages": smaps.get("AnonHugePages"),
        "missing_status": status_missing,
        "missing_smaps": smaps_missing,
    }


def _recv(conn):
    return conn.recv_bytes()


def _send(conn, value):
    conn.send_bytes(json_bytes(value))


def _measure(conn, phase, cpu_ticks, extra=None):
    started = time.monotonic_ns()
    snap = snapshot(os.getpid())
    sampled = time.monotonic_ns()
    snap.update(
        phase=phase,
        monotonic_ns=started,
        sampling_ns=sampled - started,
        cpu_ticks=cpu_ticks,
        clock_ticks_per_sec=clock_ticks(),
    )
    if extra:
        snap.update(extra)
    _send(conn, {"kind": "phase", "snapshot": snap})
    _recv(conn)  # barrier: the supervisor samples this PID before continuing


def _forward(detector, frame):
    ticks_before, _ = read_stat(os.getpid())
    begin = time.monotonic_ns()
    objects = detector.detect(frame)
    end = time.monotonic_ns()
    ticks_after, _ = read_stat(os.getpid())
    return {
        "begin_ns": begin,
        "end_ns": end,
        "wall_ns": end - begin,
        "cpu_ticks": ticks_after - ticks_before,
        "ticks_before": ticks_before,
        "ticks_after": ticks_after,
        "cpu_sec": (ticks_after - ticks_before) / clock_ticks(),
        "objects": len(objects),
    }


def child_main(connection, config_bytes, storage=None):
    config = json.loads(config_bytes)
    variant = config["variant"]
    scene = config["scene"]
    forwards = int(config["forwards"])
    model_path = config.get("model_path")
    report = {
        "variant": variant,
        "scene": scene,
        "pid": os.getpid(),
        "clock_ticks_per_sec": clock_ticks(),
        "cpu_quantum_ns": int(1_000_000_000 / clock_ticks()),
        "forwards": [],
        "shared_bgr_bytes": 0,
    }
    try:
        _measure(connection, "spawn", read_stat(os.getpid())[0])
        if variant != "bare":
            import numpy as np

            _measure(connection, "numpy", read_stat(os.getpid())[0])
            import cv2

            _measure(connection, "imports", read_stat(os.getpid())[0])
        if variant in ("bare", "imports"):
            _measure(connection, "end", read_stat(os.getpid())[0])
            _send(connection, {"kind": "end", "report": report})
            _recv(connection)
            return

        import sanvic.detection as detection
        from sanvic.synthetic import frames, stop_sign_frames

        cv2.setNumThreads(1)
        cv2.ocl.setUseOpenCL(False)
        if cv2.getNumThreads() != 1 or cv2.ocl.useOpenCL():
            raise RuntimeError("unexpected OpenCV execution settings")
        verify_model = detection._verified_model_bytes
        load_net = cv2.dnn.readNetFromONNX

        def verify(*args):
            payload = verify_model(*args)
            _measure(connection, "model_bytes", read_stat(os.getpid())[0])
            return payload

        def load(*args):
            net = load_net(*args)
            _measure(connection, "parsed_with_bytes", read_stat(os.getpid())[0])
            return net

        detection._verified_model_bytes = verify
        cv2.dnn.readNetFromONNX = load
        try:
            detector = detection.YoloXDetector(model_path)
        finally:
            detection._verified_model_bytes = verify_model
            cv2.dnn.readNetFromONNX = load_net
        _measure(connection, "model", read_stat(os.getpid())[0])
        if variant == "model":
            _measure(connection, "end", read_stat(os.getpid())[0])
            _send(connection, {"kind": "end", "report": report})
            _recv(connection)
            return

        generator = (stop_sign_frames if scene == "stop" else frames)(4)
        _, frame = next(generator)
        report.update(frame_shape=list(frame.shape), frame_nbytes=int(frame.nbytes),
                      strides=list(frame.strides), dtype=str(frame.dtype))
        slots = None
        if storage is not None:
            slots = np.frombuffer(storage, dtype=np.uint8).reshape((2, *frame.shape))
            for slot in slots:
                np.copyto(slot, frame)
            report["shared_bgr_bytes"] = int(slots.nbytes)
            _measure(connection, "slots", read_stat(os.getpid())[0])
        _measure(connection, "ready", read_stat(os.getpid())[0])
        for index in range(forwards):
            if _recv(connection) != b"F":
                raise RuntimeError("unexpected supervisor command")
            if index:
                _, frame = next(generator)
            source = frame
            if slots is not None:
                source = slots[index % 2]
                np.copyto(source, frame)
            result = _forward(detector, source)
            result.update(index=index, cold=index == 0)
            report["forwards"].append(result)
            started = time.monotonic_ns()
            snap = snapshot(os.getpid())
            snap.update(phase=f"forward_{index}", monotonic_ns=started,
                        sampling_ns=time.monotonic_ns() - started,
                        cpu_ticks=result["ticks_after"], forward_index=index)
            _send(connection, {"kind": "forward", "snapshot": snap, "forward": result})
            _recv(connection)

        _measure(connection, "drained", read_stat(os.getpid())[0])
        _send(connection, {"kind": "end", "report": report})
        _recv(connection)
    finally:
        connection.close()
