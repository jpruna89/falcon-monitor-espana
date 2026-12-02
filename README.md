# Falcon Monitor España

MVP de transparencia retrospectiva sobre vuelos oficiales españoles ya finalizados.

## Límites deliberados

- Solo procesa vuelos históricos, nunca posiciones o movimientos en directo.
- No atribuye pasajeros por coincidencias geográficas, horarios o rumores.
- Una atribución solo se acepta con una fuente oficial explícita y enlazada.
- Genera informes e imágenes en modo prueba; no publica en X.
- Las cifras económicas son estimaciones con metodología y rango, no gasto oficial.

## Ejecutar

```powershell
python -m falcon_monitor --input data/flights.example.json --output output
```

El resultado incluye informe JSON, texto de prueba e imagen semanal SVG.
