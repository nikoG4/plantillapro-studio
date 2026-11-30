# Actualizaciones automáticas de PlantillaPro Studio (experimental)

En Windows empaquetado, al iniciar se consulta el último release estable del repositorio oficial, antes de abrir el editor. Si la versión es más nueva que la instalada, se descarga el ZIP Windows x64, se comprueba SHA-256 con SHA256SUMS.txt y se valida la estructura del archivo. No se aceptan versiones anteriores, drafts ni prereleases.

El ejecutable original permanece como lanzador y respaldo. Las versiones nuevas se extraen en una carpeta aislada bajo %LOCALAPPDATA%/PlantillaPro/ota, sin modificar proyectos, QSettings ni la carpeta original trazalio. El lanzador abre automáticamente el editor nuevo y espera una señal de inicio; ante un fallo prueba una versión anterior disponible o abre el editor original. Una versión marcada como fallida no vuelve a intentarse automáticamente. No hace falta reinstalar ni pulsar Actualizar. Sin conexión o con descarga inválida se abre una versión local. Para omitir la comprobación en una apertura, usar PlantillaProStudio.exe --no-update. La primera instalación que contenga OTA deberá descargarse manualmente.

## Preparación del próximo release

- Actualizar VERSION en app/core/ota.py al tag real antes de compilar.
- Publicar un release estable vX.Y.Z con PlantillaProStudio-vX.Y.Z-windows-x64.zip y SHA256SUMS.txt (el mismo formato de v1.0.0).
- El ZIP debe tener PlantillaProStudio.exe y _internal/ directamente en su raíz, generado con PyInstaller reciente (6.9+).
- No incluir modelo ni motor en las actualizaciones rutinarias; se conservan por separado.
- Probar primero en una máquina Windows con una versión anterior que tenga OTA, con conexión y sin conexión, con checksum incorrecto y con fallo de arranque.

La autenticidad depende de HTTPS y del repositorio oficial; SHA-256 comprueba integridad, no constituye firma digital independiente. No se ha configurado firma de código ni claves de firma de manifiestos. No publicar un release de producción hasta validar el flujo completo. El código fuente ejecutado con Python no activa OTA.
