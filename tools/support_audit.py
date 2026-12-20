"""Consultar el registro oficial y puntos de conexión, sin leer datos ni modelos."""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "docs/SANTIAGO_PROGRESS.json"


@dataclass(frozen=True)
class Route:
    dependency: str
    next_action: str
    validators: str
    prs: tuple[int, ...] = ()


# Navigation only: states, definitions, weights and evidence come from the register.
ROUTES = {
    "F01": Route("", "Cotejar export exacto", "sanvic/detection.py sanvic/nanodet.py"),
    "F02": Route("", "Comprobar JSONL completo", "sanvic/object_dataset.py sanvic/object_evaluation.py"),
    "F03": Route("", "Contrastar sesiones", "sanvic/compare_objects.py"),
    "F04": Route("", "Separar admisión y presencia", "sanvic/presence.py"),
    "F05": Route("", "Conservar límites del dibujo", "sanvic/model_comparison.py"),
    "C01": Route("", "Comprobar mínimos estructurales", "sanvic/corpus_preflight.py", (77,)),
    "C02": Route("", "Conservar expediente externo", "sanvic/corpus_media.py"),
    "C03": Route("datos", "Custodios: cotejar alineación y parentesco del corpus final autorizado",
                 "sanvic/corpus_audit.py sanvic/corpus_media.py", (298, 299, 323)),
    "C04": Route("referencias", "Revisores: adjudicar dudas y acreditar exhaustividad e independencia",
                 "sanvic/review_intake.py", (318, 323)),
    "C05": Route("datos", "Santiago: aplicar auditoría a referencias finales y comprobar soporte por grupo",
                 "sanvic/corpus_preflight.py sanvic/corpus_group_support.py", (318, 323)),
    "M01": Route("datos", "Tras C05, Miguel: cotejar ledger nativo y dos exports en validación",
                 "tools/support_objects.py sanvic/compare_grouped_objects.py", (193,)),
    "M02": Route("validación científica", "Santiago: predeclarar estratos y soporte de negativos revisados",
                 "tools/support_objects.py sanvic/group_comparison_math.py"),
    "M03": Route("TEST reservado", "Santiago: congelar candidato y punto antes de solicitar autorización",
                 "sanvic/compare_admissions.py"),
    "T01": Route("", "Preservar cruce Bottle39", "sanvic/offline_crossing_evaluation.py", (197,)),
    "T02": Route("validación científica", "Santiago: corroborar cota, contacto y continuidad de cruce",
                 "sanvic/offline_crossing_replay.py sanvic/offline_physical_decision.py", (197, 322)),
    "T03": Route("referencias", "Custodios: sellar referencias y exposición independientes antes de scores",
                 "tools/support_temporal.py sanvic/offline_crossing_uncertainty.py", (304, 323)),
    "T04": Route("validación científica", "Santiago: predeclarar y medir abstención con soporte real",
                 "sanvic/offline_action_comparison.py tools/support_temporal.py", (304,)),
    "O01": Route("", "Preservar la referencia Mac CPU de archivo con lector y entrega protegida",
                 "tools/archive_cost.py tools/visual_delivery.py tests/test_archive_cost.py docs/ARCHIVE_COST.md", (452,)),
    "O02": Route("", "Preservar la identidad de scores y decisiones del postproceso YOLOX-S",
                 "sanvic/detection.py tests/test_detection.py tools/archive_cost.py docs/DETECTORES.md"),
    "O03": Route("", "Preservar las campañas CPU y contrastar el archivo ante cambios de perfil",
                 "tools/o03_archive.py tools/o03_audit.py tests/test_o03_audit.py docs/O03.md",
                 (150, 455, 458)),
    "I01": Route("", "Preservar la traza real y comprobar compatibilidad de cada nuevo perfil",
                 "tools/visual_delivery.py tests/test_visual_delivery.py docs/decisions/VISUAL_DELIVERY.md",
                 (66, 431, 445, 446)),
    "I02": Route("referencias", "Ambos: vincular candidato, fuente y referencia antes del E2E real",
                 "tools/support_provenance.py tools/support_trace.py", (285, 320, 321)),
    "I03": Route("autorización", "Fundadores: definir piloto, permisos, retención y política de agregación",
                 "tools/support_temporal.py"),
    "R01": Route("datos", "Custodios: asociar fichas y evaluaciones finales a sellos verificados",
                 "tools/support_provenance.py"),
    "R02": Route("", "Preservar la retirada y la barrera de publicación del custodio local",
                 "sanvic/detector_lifecycle.py tools/r02_matrix.py tools/visual_delivery.py tests/test_visual_delivery.py",
                 (412, 416, 445, 448, 449, 450)),
}


def audit() -> list[dict]:
    register = json.loads(REGISTER.read_bytes())
    items = register["items"]
    if (register["plan_version"] != "santiago-mvp-v1" or register["schema_version"] != 1
            or len(items) != len(ROUTES) or {i["id"] for i in items} != ROUTES.keys()
            or any(i["weight"] != 4 or i["status"] not in ("integrated", "prepared", "pending")
                   for i in items)):
        raise ValueError("Revisar compatibilidad del registro oficial")
    result = []
    for item in items:
        route = ROUTES[item["id"]]
        evidence = item["evidence"]
        related = re.findall(r"\b(?:sanvic|tests|tools|docs)/[\w/-]+\.(?:py|md)\b", evidence)
        if item["status"] == "integrated":
            state = "integrado oficialmente"
        elif item["status"] == "prepared":
            state = "preparado para revisión"
        elif route.dependency:
            state = "pendiente de " + route.dependency
        else:
            state = "comprobar posible regresión"
        result.append(dict(**item, operational=state, next_action=route.next_action,
                           related=related, related_prs=route.prs,
                           validators={k: (ROOT/k).is_file() for k in route.validators.split()}))
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("criteria", nargs="*", metavar="ID")
    parser.add_argument("--json", action="store_true", help="Incluir evidencia literal y rutas")
    args = parser.parse_args()
    if set(args.criteria) - ROUTES.keys():
        parser.error("ID desconocido")
    rows = [r for r in audit() if not args.criteria or r["id"] in args.criteria]
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        for row in rows:
            print(f"{row['id']} [{row['status']}] {row['operational']} · {row['next_action']}")


if __name__ == "__main__":
    main()
