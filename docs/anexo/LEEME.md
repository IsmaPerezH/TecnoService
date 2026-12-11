# Anexo A. Evidencias de implementación y verificación

Este directorio contiene la fuente y los datos con los que se generó el
documento `ANEXO_A_EVIDENCIAS_TSEE.docx`, entregado junto al informe de
residencia en `C:\Users\Isma\Documents\`.

## Contenido

| Archivo | Descripción |
| --- | --- |
| `generar_anexo.py` | Script que construye el documento Word con python-docx. |
| `evidencias/endpoints.csv` | Inventario de los 147 endpoints extraídos de los decoradores `@router`. |
| `evidencias/pruebas.csv` | Las 43 funciones de prueba del corte y las 7 posteriores. |
| `evidencias/tablas.csv` | Conteo de columnas, índices, restricciones y disparadores por tabla. |
| `evidencias/metricas.json` | Cifras globales verificadas del repositorio. |
| `evidencias/pytest_salida.txt` | Salida real de pytest sobre los tres archivos citados en el informe. |

## Cómo regenerar el anexo

```powershell
# Desde la raíz del repositorio
python docs\anexo\generar_anexo.py
```

El script lee `db.sql`, `backend/app/routers`, `backend/tests` y los archivos de
`docs/anexo/evidencias`. Genera el `.docx` en `C:\Users\Isma\Documents\`.

Si cambian el esquema, los endpoints o las pruebas, primero hay que volver a
generar los CSV de `evidencias` con los conteos actualizados; el script no
recalcula esos archivos, solo los consume.

## Nota sobre las cifras

- El informe cita **43 pruebas** porque cuenta funciones.
- Al ejecutarlas, pytest reporta **65 casos** por la parametrización de algunas
  funciones. Ambas cifras son correctas; el anexo explica la diferencia.
- El repositorio tiene además `test_agente_flujo.py` con 7 funciones, agregado
  después del corte del informe. Sumadas darían 50 funciones y 72 casos.

## Pendientes antes de la entrega

- Insertar un recibo y un vale de ejemplo con datos ficticios (apartado A.10).
- Verificar las leyendas de las figuras 27 y 28 del informe; el texto las cita
  invertidas y solo existe una de las dos.
- Sustituir el placeholder de captura de pytest si se prefiere una imagen en
  lugar del texto de consola.
