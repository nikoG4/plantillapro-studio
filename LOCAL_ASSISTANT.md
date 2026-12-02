# Trazalio — asistente IA local (experimental)

Esta prueba se integra en la interfaz QML moderna (no en --classic ni QML legacy).
No utiliza HTTP, API keys ni servicios externos. BitNet es un ejecutable hijo
que se inicia por solicitud y termina al concluir. No queda un modelo residente.
Windows: prioridad inferior a normal, sin consola. Dos hilos de inferencia y
prefill por defecto (configurable de uno a cuatro), contexto de 2048 tokens,
salida máxima 192 tokens, timeout 90 s y cancelación. El límite de hilos no es
un límite duro de porcentaje de CPU. No se han medido RAM ni latencia reales.

## Instalador completo beta.2

Motor y modelo incluidos en trazalio/engine y trazalio/models, se detectan automáticamente. Requiere CPU x64 AVX2. Para desarrollo desde fuentes, seguir la preparación manual inferior.

## Preparación manual (solo fuentes)

1. Compilar Microsoft BitNet siguiendo https://github.com/microsoft/BitNet .
   Usar el llama-completion de ese repositorio, no el de una distribución arbitraria.
2. Descargar el GGUF oficial de Microsoft BitNet-b1.58-2B-4T (i2_s) desde
   https://huggingface.co/microsoft/bitnet-b1.58-2B-4T-gguf .
   Mantener las DLL junto al ejecutable compilado.
3. Ejecutar python main.py. Abrir Trazalio y seleccionar Motor y Modelo.
   Alternativamente configurar PLANTILLAPRO_BITNET_EXE y PLANTILLAPRO_BITNET_MODEL.
   Las rutas se guardan en QSettings; el modelo y binarios no se incluyen en Git.
4. Abrir/crear un documento. Enviar una solicitud, revisar la acción exacta y
   pulsar Aplicar acción propuesta. Si cambió la selección o documento durante
   la inferencia, volver a solicitarla.

## Pruebas manuales

- Agrega un campo llamado Nombre del alumno.
- Agrega un texto fijo que diga Mi graduación 2026.
- Selecciona un campo manualmente y pide: cambia el tamaño de letra a 48.
- Centra el campo seleccionado en la página.
- Mostrame la vista previa (render real de un documento, primera fila).
- Abrí producción.
- ¿Qué me recomendás hacer ahora?
- Pedir eliminar todo: no hay acción autorizada de eliminación.
- Mientras responde, editar el documento: el resultado anterior queda invalidado.
- Cancelar y comprobar en el administrador de tareas que termina llama-completion.
- Repetir con 1, 2 y 4 hilos y medir tiempo, CPU, RAM y respuesta de la interfaz.

La IA devuelve una sola acción JSON validada contra una lista cerrada. No ejecuta
código, comandos, rutas, impresión ni exportaciones. Las recomendaciones y ayuda
no modifican el documento. El usuario debe confirmar toda acción propuesta.
El contexto incluye nombres de campos/columnas, selección, dimensiones y cantidad
de filas, no valores de las filas. La vista previa se renderiza en la interfaz
y se limita a 15 megapíxeles; no es vista de imposición ni impresión.
El formato del prompt es específico para el modelo oficial BitNet 2B-4T.
No se presupone que cualquier modelo GGUF o versión del CLI sea compatible.

Pruebas automatizadas: python -m pytest app/tests/test_local_assistant.py
La integración con el modelo real y el rendimiento en Windows deben verificarse
en la PC del usuario antes de distribuir el asistente.

## Identidad experimental

Trazalio es el nombre de interfaz del asistente de PlantillaPro Studio, no del motor de inferencia. Combina trazo y una terminación distintiva. Se descartaron Plenia y Trazuno por usos comerciales existentes; una búsqueda web preliminar de Trazalio no mostró una coincidencia relevante de software. Esto no constituye una búsqueda registral ni autorización legal de marca. El nombre es provisional hasta esa revisión.

Cambiar de modo (Diseño/Producción) invalida una propuesta pendiente, igual que cambiar la selección. Si falla la preparación del contexto o el inicio del hilo de inferencia, el panel vuelve al estado disponible sin aplicar cambios.
