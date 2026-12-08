# Revisión de 20 ruedas Python (#58)

Se inspeccionaron `METADATA`, licencias y avisos en ruedas instalables en Python 3.12/macOS ARM64, descargadas desde el lock con hashes; no se ejecutó el contenido para revisar licencias. No tener `License-Expression` útil no significa carecer de licencia. «Cotejada» significa que se encontró evidencia en esa rueda, no permiso general de redistribución.

| Distribución y release oficial | Declaración | Evidencia incluida y revisión |
|---|---|---|
| [boolean-py 5.0](https://pypi.org/project/boolean-py/5.0/) | BSD-2-Clause | `LICENSE.txt`, BSD-2-Clause. Conservar condiciones, copyright y exención; cotejada. |
| [certifi 2026.11.20](https://pypi.org/project/certifi/2026.11.20/) | MPL-2.0 | `LICENSE` del bundle derivado de Mozilla. Conservar avisos; examinar fuente cubierta y modificaciones antes de empaquetar. |
| [charset-normalizer 3.5.3](https://pypi.org/project/charset-normalizer/3.5.3/) | MIT | `LICENSE`, conservar texto y copyright; cotejada para macOS universal2. |
| [cyclonedx-python-lib 11.14.0](https://pypi.org/project/cyclonedx-python-lib/11.14.0/) | Apache-2.0 | `LICENSE`, `NOTICE`. Conservar avisos y licencia, identificar cambios y no asumir derechos de marca; cotejada. |
| [defusedxml 0.7.1](https://pypi.org/project/defusedxml/0.7.1/) | PSFL | `LICENSE`, PSF v2. Conservar avisos, describir cambios cuando corresponda; cotejada. |
| [h11 0.16.0](https://pypi.org/project/h11/0.16.0/) | MIT | `LICENSE.txt`. Conservar texto y copyright; cotejada. |
| [license-expression 30.4.4](https://pypi.org/project/license-expression/30.4.4/) | Apache-2.0 | `apache-2.0.LICENSE`, `NOTICE`; índice ScanCode con `.ABOUT` y `cc-by-4.0.LICENSE`. Conservar avisos e identificar cambios; si se distribuye el índice, atribución, vínculo e indicación de cambios según CC BY 4.0. |
| [markdown-it-py 4.3.0](https://pypi.org/project/markdown-it-py/4.3.0/) | Clasificador MIT | `LICENSE` y `LICENSE.markdown-it`; conservar ambas atribuciones; cotejada. |
| [mdurl 0.1.2](https://pypi.org/project/mdurl/0.1.2/) | Clasificador MIT | `LICENSE`; conservar texto y copyrights upstream; cotejada. |
| [opencv-python 4.14.0.94](https://pypi.org/project/opencv-python/4.14.0.94/) | Apache 2.0 en metadatos | `LICENSE.txt` MIT del empaquetado y `LICENSE-3RD-PARTY.txt`. Mantener avisos; revisar biblioteca OpenCV y dependencias nativas/códecs por plataforma. Pendiente para distribución. |
| [packageurl-python 0.17.6](https://pypi.org/project/packageurl-python/0.17.6/) | MIT | No se encontró archivo separado en la rueda. Contrastar el texto upstream del release e incluir el aviso antes de empaquetar; pendiente. |
| [pip-api 0.0.35](https://pypi.org/project/pip-api/0.0.35/) | Texto Apache-2.0 | `LICENSE`; conservar licencia y avisos aplicables e identificar cambios; cotejada. |
| [pip-audit 2.10.1](https://pypi.org/project/pip-audit/2.10.1/) | Clasificador Apache | `LICENSE` Apache-2.0; conservar texto/avisos e identificar cambios; cotejada. |
| [pip-requirements-parser 32.0.1](https://pypi.org/project/pip-requirements-parser/32.0.1/) | MIT | `mit.LICENSE`; conservar aviso de los autores de pip y los demás avisos existentes; cotejada. |
| [pluggy 1.7.0](https://pypi.org/project/pluggy/1.7.0/) | MIT | `LICENSE`; conservar texto y copyright; cotejada. |
| [py-serializable 2.2.0](https://pypi.org/project/py-serializable/2.2.0/) | Apache-2.0 | `LICENSE`; conservar texto/avisos e identificar cambios; cotejada. |
| [requests 2.34.2](https://pypi.org/project/requests/2.34.2/) | Apache-2.0 | `LICENSE`, `NOTICE`; conservar licencia y avisos e identificar cambios; cotejada. |
| [rich 15.0.0](https://pypi.org/project/rich/15.0.0/) | MIT | `LICENSE`; conservar texto y copyright; cotejada. |
| [sortedcontainers 2.4.0](https://pypi.org/project/sortedcontainers/2.4.0/) | Apache 2.0 | `LICENSE` con aviso de Grant Jenks y declaración Apache 2.0. Conservar aviso; contrastar texto completo al empaquetar. |
| [tomli-w 1.2.0](https://pypi.org/project/tomli-w/1.2.0/) | Clasificador MIT | `LICENSE`; conservar texto y copyright; cotejada. |

`age`, Python, Node y Chromium no se redistribuyen en el ZIP; requieren revisión de runtime y avisos por plataforma. Los [avisos de YOLOX-S y NanoDet-m](../THIRD_PARTY_NOTICES.md) se conservan; pesos y datos externos siguen excluidos. Nada de lo anterior acredita titularidad del código propio o del corpus.
