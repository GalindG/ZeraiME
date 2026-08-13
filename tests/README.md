# Tests de ZeraiME

La suite usa únicamente `unittest`, que viene con Python. No necesita `pytest`.

## Ejecutar

Desde la raíz:

```bat
python run_tests.py
```

Con el entorno virtual del proyecto:

```bat
.venv\Scripts\python.exe run_tests.py
```

## Qué muestra

Cada prueba aparece individualmente:

```text
[PASS] tests.test_code.CodeEditorTests.test_generar_diff...
[FAIL] tests.test_piston.PistonTests.test_piston_ya_listo...
[SKIP] tests.test_ai_agent...
```

Los fallos incluyen el traceback de Python y el resumen final indica PASS,
FAIL, ERROR y SKIP por separado.

## Piston

Las pruebas no buscan `piston_packages` dentro del repositorio.

Comprueban la ruta real:

```text
%APPDATA%\ZeraiME\piston_packages
%APPDATA%\ZeraiME\piston_packages\python
```

y, si Piston está corriendo en `http://localhost:2000`, consultan su API real
para comprobar los paquetes instalados y las versiones exactas definidas en
`services/piston_launcher.py`.

Si Piston/Docker no está levantado, las pruebas que necesitan el servicio se
marcan como `SKIP` con el motivo. No se presenta un SKIP como PASS.

## AppData

Las pruebas de configuración, memoria y tareas usan carpetas temporales para
no modificar los datos reales del usuario.

La prueba específica de Piston sí comprueba la ubicación real de AppData.

## Dependencias opcionales

Si un módulo no puede importarse porque falta una dependencia externa, la prueba
se marca como SKIP indicando qué dependencia falta.

Si el problema es un error del propio código del proyecto, no se oculta como
SKIP: se muestra como FAIL/ERROR.
