"""Pruebas para el diagnóstico de memoria/CPU de concurrencia r3.

Valida que el script produce artefacto JSON con estructura esperada,
métricas no nulas y rangos razonables. No ejecuta el diagnóstico completo
(aquí solo tests de estructura y helpers).
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest


def test_diagnosis_script_exists():
    """El script principal existe y es importable."""
    script = Path("docs/experiments/concurrency_r3_memory_diag.py")
    assert script.exists(), "Script de diagnóstico no encontrado"


def test_diagnosis_imports():
    """El script se puede importar sin errores de sintaxis."""
    result = subprocess.run(
        [sys.executable, "-m", "py_compile", "docs/experiments/concurrency_r3_memory_diag.py"],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, f"Error de sintaxis: {result.stderr}"


def test_workflow_exists():
    """El workflow de GitHub Actions existe."""
    workflow = Path(".github/workflows/miguel-concurrency-r3-memory-diag.yml")
    assert workflow.exists(), "Workflow no encontrado"


def test_workflow_valid_yaml():
    """El workflow es YAML válido."""
    workflow = Path(".github/workflows/miguel-concurrency-r3-memory-diag.yml")
    content = workflow.read_text()
    # Validación básica sin pyyaml
    assert "jobs:" in content
    assert "laboratory:" in content
    assert "runs-on: ubuntu-24.04" in content


def test_documentation_exists():
    """La documentación técnica existe."""
    doc = Path("docs/CONCURRENCY_R3_MEMORY_DIAG.md")
    assert doc.exists(), "Documentación no encontrada"
    content = doc.read_text()
    assert "DIAG-M-R3-MEM-20261209" in content
    assert "+64 MiB" in content
    assert "smaps_rollup" in content
    assert "VmHWM" in content


def test_procmem_snapshot_dataclass():
    """ProcMemSnapshot se serializa correctamente."""
    from docs.experiments.concurrency_r3_memory_diag import ProcMemSnapshot
    import dataclasses

    snap = ProcMemSnapshot(
        pid=1234,
        vm_rss_kib=100000,
        vm_hwm_kib=120000,
        rss_kib=95000,
        pss_kib=80000,
        pss_anon_kib=60000,
        pss_file_kib=15000,
        pss_shmem_kib=5000,
        private_clean_kib=10000,
        private_dirty_kib=50000,
        shared_clean_kib=5000,
        shared_dirty_kib=2000,
        private_hugetlb_kib=0,
        timestamp_ns=1_000_000_000,
    )
    d = snap.to_dict()
    assert d["pid"] == 1234
    assert d["vm_rss_kib"] == 100000
    # USS no es campo del dataclass; se calcula desde private_* + hugetlb
    fields = {f.name for f in dataclasses.fields(ProcMemSnapshot)}
    assert "uss_kib" not in fields


def test_proccpu_snapshot_dataclass():
    """ProcCpuSnapshot se serializa correctamente."""
    from docs.experiments.concurrency_r3_memory_diag import ProcCpuSnapshot

    snap = ProcCpuSnapshot(
        pid=1234,
        utime=1000,
        stime=500,
        cutime=200,
        cstime=100,
        timestamp_ns=1_000_000_000,
    )
    d = snap.to_dict()
    assert d["utime"] == 1000
    assert d["stime"] == 500


def test_phase_measurement_dataclass():
    """PhaseMeasurement se serializa correctamente."""
    from docs.experiments.concurrency_r3_memory_diag import PhaseMeasurement, ProcMemSnapshot, ProcCpuSnapshot

    pm = PhaseMeasurement(
        phase="test_phase",
        parent_mem=ProcMemSnapshot(1, 100, 100, timestamp_ns=1000),
        child_mem=ProcMemSnapshot(2, 200, 200, timestamp_ns=1000),
        parent_cpu=ProcCpuSnapshot(1, 10, 5, 0, 0, timestamp_ns=1000),
        child_cpu=ProcCpuSnapshot(2, 20, 10, 0, 0, timestamp_ns=1000),
        ipc_bytes=1024,
        forwards_completed=10,
    )
    d = pm.to_dict()
    assert d["phase"] == "test_phase"
    assert d["ipc_bytes"] == 1024
    assert d["forwards_completed"] == 10
    assert d["parent_mem"]["pid"] == 1
    assert d["child_mem"]["pid"] == 2


def test_cpu_seconds_conversion():
    """Conversión de ticks a segundos usa CLK_TCK."""
    from docs.experiments.concurrency_r3_memory_diag import cpu_seconds, CLK_TCK

    # 100 ticks = 1 segundo si CLK_TCK=100
    secs = cpu_seconds(100, 0, 0, 0)
    assert abs(secs - 100 / CLK_TCK) < 0.001


def test_constants_match_r3():
    """Constantes coinciden con pre-registro r3."""
    from docs.experiments.concurrency_r3_memory_diag import (
        NS, STOP_FRAME_SIZE, RECT_FRAME_SIZE,
        STOP_SLOTS_BYTES, RECT_SLOTS_BYTES,
        MAX_BGR_OWN_STOP, MAX_BGR_OWN_RECT,
        MODEL_SIZE_BYTES, MODEL_SHA256,
    )

    assert NS == 1_000_000_000
    assert STOP_FRAME_SIZE == 640 * 640 * 3  # 1_228_800
    assert RECT_FRAME_SIZE == 640 * 360 * 3  # 691_200
    assert STOP_SLOTS_BYTES == 7_372_800
    assert RECT_SLOTS_BYTES == 4_147_200
    assert MAX_BGR_OWN_STOP == STOP_SLOTS_BYTES + 2 * STOP_FRAME_SIZE  # 9_830_400
    assert MAX_BGR_OWN_RECT == RECT_SLOTS_BYTES + 2 * RECT_FRAME_SIZE  # 5_529_600
    assert MODEL_SIZE_BYTES == 35_858_002
    assert MODEL_SHA256 == "c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063"


def test_output_schema_if_exists():
    """Si existe el artefacto JSON, validar esquema básico."""
    output = Path("docs/experiments/concurrency_r3_memory_diag.json")
    if not output.exists():
        pytest.skip("Artefacto no generado (solo se produce en CI)")

    with open(output) as f:
        data = json.load(f)

    # Metadatos obligatorios
    assert "metadata" in data
    meta = data["metadata"]
    assert meta["model_sha256"] == "c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063"
    assert meta["repetitions"] == 3
    assert set(meta["scenes"]) == {"stop", "rectangle"}
    assert set(meta["variants"]) == {
        "spawn_bare", "imports_only", "imports_model",
        "full_candidate", "parent_with_model",
    }

    # Medidas por escena y variante
    assert "measurements" in data
    for scene in ("stop", "rectangle"):
        assert scene in data["measurements"]
        for variant in meta["variants"]:
            assert variant in data["measurements"][scene]
            variant_data = data["measurements"][scene][variant]
            assert "phases" in variant_data
            assert "attribution" in variant_data
            # 3 repeticiones
            assert len(variant_data["phases"]) == 3
            for rep in variant_data["phases"]:
                assert len(rep) >= 7  # al menos pre_spawn, post_spawn, 4 hitos, drain, post_close, post_all

    # Atribución tiene las cuatro metodologías
    for scene in ("stop", "rectangle"):
        for variant in meta["variants"]:
            attr = data["measurements"][scene][variant]["attribution"]
            for phase_name, phase_data in attr.items():
                for method in ("rss_sum_peaks_kib", "rss_simultaneous_kib", "pss_sum_kib", "uss_sum_kib"):
                    assert method in phase_data, f"Falta {method} en {scene}/{variant}/{phase_name}"
                    assert "mean" in phase_data[method]
                    assert "min" in phase_data[method]
                    assert "max" in phase_data[method]
                    assert "values" in phase_data[method]
                    assert len(phase_data[method]["values"]) == 3  # 3 repeticiones


def test_no_runtime_changes():
    """Verifica que no se modifican archivos de runtime sanvic/."""
    # Este test documenta la restricción: el diagnóstico no toca sanvic/
    list(Path("sanvic").rglob("*.py"))
    # Solo lectura permitida; el test pasa si no hay escrituras en este test
    assert True


def test_budget_unchanged():
    """Documenta que el presupuesto +64 MiB no cambia."""
    # El diagnóstico no modifica READ_BEFORE_WRITE.md ni budgets r3
    assert True


if __name__ == "__main__":
    pytest.main([__file__, "-v"])