# R02 · Regresiones del equipo Windows

La suite general se ejecuta en PowerShell desde la raíz con Python 3.12 y las
dependencias de desarrollo instaladas según [la guía](WEBCAM_DEMO.md).

```powershell
.\.venv\Scripts\python.exe -m pytest -q -rs
```

El ensayo de distribución crea dos versiones locales con Git, comprueba los
archivos y el SBOM, detecta el cambio de almacenamiento, rechaza la versión
alterada, retira la copia dañada y vuelve a comprobar el original fijado.
No instala ni activa un backend. En Windows se usa lectura bloqueada sobre
NTFS local. Para probar la transferencia se calcula la huella de origen de
forma independiente antes de dividir. La prueba de medición simula un reloj
de supervisión sin avance durante una operación muy corta.

Las operaciones del supervisor que requieren UID, permisos Unix o entrega
de descriptores siguen probándose en Linux y macOS. El catálogo persistente
también requiere POSIX. Los bits Unix no certifican una ACL de Windows.
Los ensayos de sustitución cubren el cierre del descriptor en todos los
sistemas y la sustitución mientras está abierto en POSIX.

R02 sigue abierto. La regresión de archivos no demuestra la transición del
servicio en ejecución ni su retirada efectiva. Falta acreditar la matriz de
candidato final, autorización, host y degradación con la evidencia de retirada
de #412. No repetir por rutina las mediciones del Aorus ni abrir TEST.

## Ensayo local con YOLOX-S

Desde la raíz, con el modelo aprobado ya instalado, se puede comprobar el
ciclo completo de la demo sin abrir la cámara ni ejecutar toda la suite.

```powershell
.\.venv\Scripts\python.exe -m tools.r02_probe
```

En macOS o Linux usa el Python de tu entorno con `-m tools.r02_probe`.
El archivo por defecto es `models/public/yolox_s.onnx`. Para otra ubicación
local indica `--model`. No se descarga nada ni se cambia el archivo aprobado.

El ensayo exige ausencia de detecciones en negro y detección de STOP en el
dibujo de control. Retira el adaptador y comprueba su liberación en Python y
el bloqueo de nuevos envíos. Intenta cargar una copia temporal de ceros del
mismo tamaño, exige su rechazo y restaura el modelo aprobado. Vuelve a probar
ambos controles y compara las detecciones con las iniciales. Solo emite el
JSON de éxito si se cumplen todos los pasos. Un fallo sale con código distinto
de cero. No hay vídeo, rutas locales ni detecciones individuales en el JSON.

El informe es un diagnóstico local de esa ejecución. No acredita liberación
de toda la memoria nativa, retirada remota de un proceso, calidad con objetos
reales ni reversión de la base de datos. Para la retirada durante inferencia
hay pruebas con un detector bloqueado en `tests/test_visual_live.py`.
