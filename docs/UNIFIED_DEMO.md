# Demostración local unificada

Usa Python 3.12 y Node.js 26.14.0 con npm en `PATH`, desde el checkout de esta rama. La instalación lee los locks y requiere acceso a los registros de paquetes o cachés adecuados. La operación usa dos puertos libres en `127.0.0.1`. Los ocho registros iniciales son ejemplos sintéticos para ensayar el flujo de revisión: no proceden de una cámara, de un incidente real ni de un modelo validado.

```bash
demo="$HOME/.local/share/sanvic-unified-2026-12-08"
mkdir -p "$HOME/.local/share"
python3.12 -m tools.unified_demo --state-dir "$demo"
ops() { python3.12 -m sanvic.local_ops --state-dir "$demo" "$@"; }
ops status
```

El lanzador exige un directorio nuevo. Abre la URL que imprime. Para retomar una instalación ya preparada, `ops start`; para añadir ejemplos, `ops seed --count 3`. Si otro proceso toma un puerto entre la asignación y el arranque, el gestor lo rechaza sin detener nada ajeno.

Para preparar la consola y una SQLite vacía para una demostración que necesita partir de cero, usa un directorio nuevo y añade `--empty`:

```bash
demo="$HOME/.local/share/sanvic-demo-vacia"
python3.12 -m tools.unified_demo --state-dir "$demo" --empty
```

Consulta y detén la instancia con `ops status` y `ops stop`, usando ese mismo `demo`. El modo vacío solo omite la carga de ejemplos; no recibe vídeo ni activa un productor.

## Consulta, revisión y auditoría

En macOS, usa `set +x` y `ops token reader | pbcopy` para pegar la credencial en **Solo consulta** y explorar la cola. Cierra sesión, selecciona **Revisión** y repite con `ops token reviewer | pbcopy`; abre una alerta pendiente y confirma o descarta la muestra. Para **Auditoría**, usa `ops token audit | pbcopy`, y comprueba la revisión registrada. Limpia el portapapeles al terminar (`printf '' | pbcopy`). En otros sistemas, usa el portapapeles local equivalente o muestra el token solo en una terminal privada sin captura. No habilites trazas ni redirijas los tokens a archivos. El token de ingesta solo lo necesita `seed`. Para renovar credenciales de 24 horas: `ops stop`, `ops renew`, `ops start`.

## Diagnóstico, copia y restauración

```bash
ops diagnose
diagnostic=$(mktemp -d)
python3.12 -m sanvic.local_ops.diagnostic --state-dir "$demo" --output "$diagnostic/health.json"
copy=$(ops backup --label demo-unificada | python3.12 -c 'import json,sys; print(json.load(sys.stdin)["name"])')
ops backups
ops backup-verify "$copy"
ops stop
restore_dir=$(mktemp -d)
ops restore "$copy" --to "$restore_dir/restored.sqlite3"
ops start
```

La restauración se verifica en un directorio independiente. Observa disponibilidad y estado del watchdog en `ops status`; ante un fallo técnico agotado el presupuesto, `ops diagnose` identifica el estado y `ops restart` permite reintentar tras corregirlo. `ops stop` cierra la instancia y conserva SQLite.

## Ensayo reproducible

```bash
python3.12 -m tools.unified_demo --verify
```

Instala en un directorio temporal nuevo, usa el backend y frontend reales por HTTP y contrasta autenticación, permisos, consulta, revisión y auditoría. Verifica una copia y la restaura en una segunda SQLite de la instancia desechable, sin sobrescribir la original. Tras reiniciar con la original, activa un build estático compatible, escribe una alerta adicional y hace rollback del frontend, comprobando que quedan las nueve alertas. Retira temporalmente solo el `index.html` de la instancia desechable y lo repone cuando el watchdog inicia la recuperación; comprueba el código técnico, la recuperación HTTP y que alertas y auditoría no cambian.

Al final arranca el servicio con la SQLite restaurada y coteja por HTTP las ocho alertas, el detalle revisado y la auditoría del momento de la copia. La novena alerta, posterior a la copia, solo estaba en la original. El comando comprueba la parada y liberación de puertos y elimina el estado temporal. Los tests Playwright existentes cubren la interacción en navegador.

## Salud técnica y contrato

La consola ya tiene **Estado y ajustes**: disponibilidad HTTP, API v1, SQLite local y hora de la última respuesta válida. La versión instalada, salud de ambos servicios, resultado SQLite, estado técnico de copias y errores permitidos están en el diagnóstico local. `metadata_only` indica inventario de metadatos; usa `backup-verify` para comprobar una copia.

La consola no recibe el diagnóstico ampliado. Para visualizarlo en navegador se propone acordar primero en #48 un contrato de lectura versionado y un permiso técnico explícito, o mantenerlo como herramienta operativa local. El alcance propuesto incluye resultado y momento de la última comprobación, versiones instaladas, estado SQLite y copias, y códigos acotados de fallos. Excluye credenciales, rutas, PIDs, contenido, nombres de copias y datos personales. Acordar con Santiago frescura, separación de alcance, respuesta ante backend caído, permisos y pruebas de no exposición antes de cambiar el frontend o el proxy. No hay endpoint nuevo; la PR #79 conserva su alcance.
