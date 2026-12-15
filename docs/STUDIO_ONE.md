# Studio · del AVI generado a la revisión persistente

Usa el paquete local canónico de [#288](https://github.com/SantiagoMB7766/Sanvic/pull/288)
ya generado. `RUN` es el directorio absoluto que contiene `c3.avi`, `batch/`
y `generated/`. Con el [entorno de Studio](STUDIO.md), PyAV, Node según
`frontend/.nvmrc` y Chromium de Playwright en POSIX:

```sh
npm --prefix frontend run build
SANVIC_STUDIO_ONE="$RUN" SANVIC_GENERATED_280="$RUN/generated" \
  npm --prefix frontend run test:e2e -- studio-one.spec.ts action.spec.ts
```

`studio-one` decodifica el AVI FFV1 de 8 s (40 cuadros) por separado. Studio
usa los cuadros del lote y las predicciones DINOv2 selladas del mismo ejemplo.
El productor temporal y `deliver` vuelven a generar los cierres y enviarlos
a `/api/v1/action-events` por ASGI en cada arranque. No hay inferencia nueva.

1. En un HOME temporal, entrar con el acceso de revisión de ese arranque.
   Abrir **Acciones observables → Levantar → Ver acontecimiento**.
   El visor debe abrir en el cuadro 75, PTS `9007200254740993` ns del replay
   (origen `9007199254740993` ns). Se coteja el JPEG del visor con el obtenido
   al decodificar el AVI a `1000000000` ns, antes de mover el cursor.
2. Playwright simula **Preparar decisión → Enviar decisión** una sola vez.
   Abrir **Metadatos técnicos** y comprobar revisión 1 e ID contra SQLite.
3. Detener el proceso, reiniciar con la misma base y el nuevo acceso, y volver
   a abrir la evidencia. La consulta de solo lectura debe encontrar una única
   acción `lift`, con los mismos IDs, admisión, revisión y tiempos. `place`
   es otra acción. El ensayo complementario `action.spec.ts` comprueba
   HTTP 201 → 200, las dos abstenciones y una entrada de auditoría.

La prueba elimina el estado temporal. No constituye una anotación humana.
Para repetir con DEV falta una salida admisible de un clip autorizado para
este uso: vínculo clip/contexto, modelo y perfil, observaciones y cobertura
con PTS de confirmación y cierre verificables contra el medio, y permiso
vigente para mostrar esa evidencia. El cierre de anotación no concede ese uso.
El adaptador `tools.action_dino_demo.generated` solo admite el ejemplo
sellado; no sustituir su contenido ni ampliar su lista de confianza.
