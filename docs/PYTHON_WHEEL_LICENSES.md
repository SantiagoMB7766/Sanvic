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
| [packageurl-python 0.17.6](https://pypi.org/project/packageurl-python/0.17.6/) | MIT | No se encontró archivo separado en la rueda. El aviso exacto se recuperó del sdist y coincide con el tag upstream; incluirlo con el copyright de «the purl authors» si se empaqueta. |
| [pip-api 0.0.35](https://pypi.org/project/pip-api/0.0.35/) | Texto Apache-2.0 | `LICENSE`; conservar licencia y avisos aplicables e identificar cambios; cotejada. |
| [pip-audit 2.10.1](https://pypi.org/project/pip-audit/2.10.1/) | Clasificador Apache | `LICENSE` Apache-2.0; conservar texto/avisos e identificar cambios; cotejada. |
| [pip-requirements-parser 32.0.1](https://pypi.org/project/pip-requirements-parser/32.0.1/) | MIT | `mit.LICENSE`; conservar aviso de los autores de pip y los demás avisos existentes; cotejada. |
| [pluggy 1.7.0](https://pypi.org/project/pluggy/1.7.0/) | MIT | `LICENSE`; conservar texto y copyright; cotejada. |
| [py-serializable 2.2.0](https://pypi.org/project/py-serializable/2.2.0/) | Apache-2.0 | `LICENSE`; conservar texto/avisos e identificar cambios; cotejada. |
| [requests 2.34.2](https://pypi.org/project/requests/2.34.2/) | Apache-2.0 | `LICENSE`, `NOTICE`; conservar licencia y avisos e identificar cambios; cotejada. |
| [rich 15.0.0](https://pypi.org/project/rich/15.0.0/) | MIT | `LICENSE`; conservar texto y copyright; cotejada. |
| [sortedcontainers 2.4.0](https://pypi.org/project/sortedcontainers/2.4.0/) | Apache 2.0 | Rueda, sdist y tag incluyen aviso de Grant Jenks con URL; incluir además el texto Apache 2.0 completo si se empaqueta. |
| [tomli-w 1.2.0](https://pypi.org/project/tomli-w/1.2.0/) | Clasificador MIT | `LICENSE`; conservar texto y copyright; cotejada. |

`age`, Python, Node y Chromium no se redistribuyen en el ZIP; requieren revisión de runtime y avisos por plataforma. Los [avisos de YOLOX-S y NanoDet-m](../THIRD_PARTY_NOTICES.md) se conservan; pesos y datos externos siguen excluidos. Nada de lo anterior acredita titularidad del código propio o del corpus.

## Evidencia ampliada por artefacto

Se cotejaron ruedas y sdists de PyPI. Los SHA-256 de las cuatro ruedas puras están en `licenses/python-wheel-review.tsv`. Los textos upstream explican la licencia aplicable; la inspección no sustituye aprobación jurídica/comercial ni concede derechos sobre terceros.

- **packageurl-python:** sdist SHA-256 `1252ce3a102372ca6f86eb968e16f9014c4ba511c5c37d95a7f023e2ca6e5c25`. Su `mit.LICENSE` es idéntico al [tag v0.17.6](https://raw.githubusercontent.com/package-url/packageurl-python/v0.17.6/mit.LICENSE); SHA-256 del texto `8e442c79545ac0c0a1a2cf0cf213312a45826acd6cdc6af223447dd5f708ee5d`. Conservar el aviso y condiciones al copiar el software.
- **certifi:** sdist SHA-256 `af1cb240a8133f105aa52684a3a3258339d7f2fd0bd4e2812698ff5cf5588c4e`. `certifi/cacert.pem` coincide byte por byte entre sdist y rueda (`bb92c6ac31c92f4f553bffd6bf093db02c858c23e111b0b4df9bafa3fdbe00d1`). El `LICENSE` identifica el bundle derivado de Mozilla/NSS. Preservar el aviso y documentar cómo se entrega u obtiene la forma fuente cubierta por [MPL 2.0](https://www.mozilla.org/en-US/MPL/2.0/FAQ/), incluidas modificaciones a archivos cubiertos si las hay. El espejo oficial del sdist no vincula por sí mismo el bundle a una revisión exacta de NSS.
- **ScanCode:** la rueda `license-expression` incluye Apache-2.0 y `NOTICE` para código y `data/scancode-licensedb-index.json` con `data/cc-by-4.0.LICENSE` y `.ABOUT`. Hash del índice incluido: `d7594273825a68b2d5676d76d336c560210072f07a77edb193ad608694067596`. Atribuir a nexB Inc. y otros, conservar licencia/enlace y avisos e indicar modificaciones según [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/legalcode.en). `.ABOUT` declara SPDX 3.27, 22-07-2025 y [un enlace fijado](https://raw.githubusercontent.com/aboutcode-org/scancode-licensedb/1dfa89ae348338b23a359c4c6b23e19c128a41e5/docs/index.json) que devolvió HTTP 404; procedencia upstream byte por byte sin confirmar. Revisar también el `.ABOUT` y las atribuciones del módulo `_pyahocorasick` si se distribuye. Esto cubre el índice de la rueda, no toda la suite ScanCode.
- **sortedcontainers:** sdist SHA-256 `25caa5a06cc30b6b83d11423433f65d1f9d76c4c6a0c90e3379eaa43b9bfdb88`. El [aviso de v2.4.0](https://raw.githubusercontent.com/grantjenks/python-sortedcontainers/v2.4.0/LICENSE) referencia el [texto normativo completo de Apache-2.0](https://www.apache.org/licenses/LICENSE-2.0.txt). Conservar ambos, preservar atribuciones y avisos aplicables y señalar archivos modificados cuando corresponda.

### OpenCV 4.14.0.94: la licencia de un wheel depende del binario

La licencia MIT del empaquetado y la licencia Apache-2.0 de OpenCV no describen todas las bibliotecas acopladas. Se inspeccionaron `cv2/LICENSE*.txt`, el listado ZIP, cadenas de los binarios y, en ARM64 macOS, enlaces con `otool -L`. Las ruedas exactas (sufijos de `opencv_python-4.14.0.94-cp37-abi3-`) figuran en el [release de PyPI](https://pypi.org/project/opencv-python/4.14.0.94/#files) y en el lock:

| Wheel | SHA-256 | Evidencia nativa principal |
|---|---|---|
| `macosx_13_0_arm64.whl` | `04456937c8f12ca64ff94df8bfd813ca98f5c9767da792948969a759c716ebe2` | Cocoa; FFmpeg 7.1.1 (`avcodec` 61.19.101) enlazado a x264/x265. `--enable-gpl --enable-version3`; el binario declara **GPL 3 o posterior**. El aviso genérico LGPL no basta. |
| `manylinux_2_28_aarch64.whl` | `add600736d0d65a39e797a9ceeb494f3cdc5736d4bd96b4f89d65a8c92451528` | Qt 5.15.19/xcb y FFmpeg (`avcodec` 62.28.102, declara LGPL 2.1 o posterior). Incluye OpenSSL empaquetado con nombres `libssl`/`libcrypto` `1.1.1k`. |
| `manylinux_2_28_x86_64.whl` | `726a2b40c1120a0bbd0116394c6a5b2aa0a4dfa4e609a81ee10d12c6a34cd372` | Qt 5.15.19/xcb, FFmpeg declara LGPL 2.1 o posterior, `--enable-openssl` y bibliotecas OpenSSL con nombres `1.1.1k`. No confundir etiqueta de biblioteca con historial de parches. |
| `win_amd64.whl` | `ace53616cdffc9643e17e075397b493e607c427d388c7508798ef7ad2ed577cc` | `cv2.pyd` y `opencv_videoio_ffmpeg4140_64.dll`; el DLL contiene cadena LGPL 2.1 o posterior. Solo revisión estática, sin carga ni validación Windows. |

Antes de empaquetar: contrastar el inventario completo de enlaces, la configuración, fuentes correspondientes y parches de **cada** binario; incluir textos/avisos y resolver obligaciones de fuente, modificación o sustitución/re-enlace que correspondan a GPL/LGPL. Resolver términos de Qt, OpenSSL, códecs y patentes según destino y forma de entrega. Véanse las [condiciones de FFmpeg](https://www.ffmpeg.org/legal.html), [Qt LGPL](https://www.qt.io/licensing/open-source-lgpl-obligations) y [x264](https://www.videolan.org/developers/x264.html). No se ha revisado el resto de variantes (Intel macOS, manylinux 2.17 o win32); los metadatos de PyPI y `pip-audit` no resuelven licencias ni vulnerabilidades nativas. Mantener el ZIP interno sin dependencias binarias mientras se decide si la distribución se limita a instalación explícita o requiere otro build revisado.
