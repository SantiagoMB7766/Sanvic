# Studio · #280 · borrador de integración local R3

Solo ejemplos generados. No habilita cámaras ni importación privada. Usa el
backend, permisos, SQLite y consola existentes. Desde la raíz en macOS, con
Python 3.12 y el entorno de [desarrollo](../SECURITY.md) y Node de `frontend/.nvmrc`:

```bash
npm --prefix frontend ci
npm --prefix frontend run build
.venv/bin/python -m tools.studio
```

Abre la URL impresa (127.0.0.1, puerto efímero), selecciona Revisión y pega
solo el valor `reviewer` del `access.json` temporal indicado. No publiques
ese archivo. `reader` es consulta; `audit`, auditoría. Cierra sesión y usa
Ctrl+C para parar. En cada arranque se renuevan credenciales; estado privado
POSIX `~/.sanvic-studio`, retención del backend. Windows no validado: el
lanzador exige comprobación POSIX; no omitirla. Las alertas del panel son
dos ejemplos independientes, nunca detecciones convertidas en alertas.

## Ensayo

1. Sin pesos, analiza **Señal · sin inferencia**. Pulsa en la imagen y usa
   espacio, flechas o Mayús+flechas. El ritmo del navegador es aproximado;
   los índices y PTS decimales pertenecen a los cuadros, no a `currentTime`.
   **Asociación** usa `OfflineTemplateAssociation` en el dibujo original
   con plantilla manual de las letras y parámetros de laboratorio; al perder
   apoyo termina la traza, no se recupera una identidad.
2. Con [PyAV 19.1.0](ACTION_ANNOTATION.md) opcional, añade `--example`.
   Se genera un `signal.mkv` FFV1 temporal de 50 cuadros con pasos 50/30 ms.
   Para cotejarlo arrástralo al selector desplegado. La selección comprueba
   la huella en el navegador; se procesa la copia local generada, también
   sin selección. Se verifica hash, reloj y agenda completa con
   `container_clock` y `PhysicalVideoSource`. El extremo del contenedor
   no acredita exposición. El archivo temporal desaparece al parar limpiamente.
3. Usa únicamente los ONNX fijados de [YOLOX-S](DETECTORES.md) y
   [NanoDet](NANODET.md) en `models/public/{yolox_s,nanodet_m}.onnx`.
   Ejecuta ambos y activa **Comparar**: exige mismo reloj, índices y vistas
   JPEG dentro de la misma sesión de la fuente fija. Las cajas conservan
   coordenadas del dibujo 640×640. Los scores no son probabilidades calibradas.
   Opcional: con el ONNX `mobilenetv3_small_100_Opset17.onnx` de
   `offline_object_recognition` en ese directorio, **+MobileNet** compara
   recortes exactos del generador y propuestas redondeadas hacia fuera.
   Prototipo en memoria de la misma señal, control de similitud 0,99 del
   test de reproducibilidad. Ni categoría operativa ni muestras independientes.
4. `--generated "$RUN"` admite el [ensayo generado canónico](ACTION_DINO.md)
   con `batch/clips.json`, BGR y `generated/{head,blind}.json` fijados.
   `c3.avi` y PyAV habilitan el directo simulado (1/2/4×, lectura de un
   cuadro por turno, sin descarte, retraso antes de JPEG). Reloj AVI desde
   cero; DINO usa índices desde 70 y origen 2⁵³+1 ns. **Replay** no infiere.
   Añade `--dino "$PYTHON_NEURONAL" "$SAFETENSORS"` exclusivamente con el
   entorno local de confianza de #288 y `generated/sha256.json` canónico.
   Se ejecutan extractor CPU, cabeza y productor en un proceso acotado a
   60 s; solo se muestran resultados si coinciden íntegramente con el sello.
   No se reutiliza el estado entre bloques. Los símbolos no son acciones
   humanas. El progreso de este perfil cuenta entrega tras verificación,
   no avance de la red. CPU excluye arranque del hijo y sondeo PyAV.
5. **Acciones observables** solo en composición local con [#285](https://github.com/SantiagoMB7766/Sanvic/pull/285)
   `a5215e9`, `--generated "$RUN" --actions`. En un checkout desechable del
   borrador aplicar `git diff 6d54d90...a5215e9 -- frontend sanvic tools tests | git apply --3way`,
   conservando en App.tsx ambas vistas, imports, menú y activaciones opt-in.
   Recompilar. El replay canónico alimenta la API al arrancar (base
   `actions.db`, separada de `studio.db`); no ingiere resultados del usuario.
   Comprobar dos cierres y dos abstenciones, revisar un cierre, reiniciar,
   verificar la misma revisión y consultar auditoría con el rol correspondiente.
   No usar `--actions` en una rama sin esos módulos.

## Límites y cotejo antes de integrar

`tools.studio` añade solo a su instancia `GET /studio/models`, `GET
/studio/{perfil}` (NDJSON: cabecera, cuadros y medición terminal o error)
y `POST /studio/cancel` con `X-Studio-Job` de la ejecución y mismo principal.
Sin parámetros de ruta de disco ni subida. Un trabajo por proceso; tras
cancelación reiniciar desde cero. En la pestaña se conservan hasta cinco
resultados completos. Revisiones y auditoría usan la persistencia existente;
no hay historial durable de vídeo ni reanudación. Validar R3 de integración,
autorización, cancelación, temporales, composición y retención antes de merge.
`VITE_STUDIO_PREVIEW=experimental` solo en una compilación aislada de prueba:
vista local `blob:` sin inferencia ni subida, dependiente de códecs, sin PTS
fiables. Desactivada en el build ordinario, pendiente de decisión de privacidad.

Para desarrollo autorizado únicamente, `python -m tools.studio_corpus
input.json --batch batch/clips.json` resume manifiestos exclusivos TRAIN/DEV
sin abrir vídeos. Reutiliza validación de origen, parentesco, mapas, grupos,
sesiones y hashes declarados de cuadros entre particiones. No acredita permiso,
integridad de bytes, independencia ni suficiencia estadística. Las ventanas
se solapan; presupuesto BGR antes de deduplicar, espacio del volumen de entrada.

Pruebas: `python -m pytest -q tests/test_studio*.py` y desde `frontend`
`npm run build && npm run test:e2e -- studio.spec.ts`. Sin descarga de pesos.
Siguiente puerta: cotejo independiente y admisión de entradas autorizadas antes
de conectar otros vídeos o nuevos modelos.
