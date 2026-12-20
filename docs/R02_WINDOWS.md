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
