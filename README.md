# Falcon Monitor España

MVP de transparencia retrospectiva sobre vuelos oficiales españoles ya finalizados.

## Límites deliberados

- Solo procesa vuelos históricos, nunca posiciones o movimientos en directo.
- No atribuye pasajeros por coincidencias geográficas, horarios o rumores.
- Una atribución solo se acepta con una fuente oficial explícita y enlazada.
- Genera informes e imágenes en modo prueba; no publica en X.
- Las cifras económicas son estimaciones con metodología y rango, no gasto oficial.

## Ejecutar en local

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m falcon_monitor --input data/flights.example.json --output output
```

El resultado se escribe en `output/`: informe JSON, texto de publicación de prueba e imagen semanal.

## Datos de entrada

Cada vuelo debe incluir `completed_at`, ruta, aeronave, duración y una fuente oficial explícita. Para atribuciones, `passenger_attribution` debe contener `status=confirmed`, una descripción y `official_source_url`.

## GitHub Actions

`.github/workflows/dry-run.yml` ejecuta el informe semanal y conserva los artefactos. Está programado, pero no tiene ningún paso de publicación ni necesita secretos.

Antes de activar cualquier publicación real habría que revisar manualmente el criterio editorial, las fuentes y las credenciales de X mediante secretos de GitHub; nunca pegarlas en el chat.
