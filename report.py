from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime
from pathlib import Path



def load_flights(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("El fichero de vuelos debe contener una lista JSON")
    return data


def validate_flight(flight: dict) -> None:
    required = {"id", "completed_at", "aircraft", "origin", "destination", "duration_minutes", "official_source_url"}
    missing = required - flight.keys()
    if missing:
        raise ValueError(f"Vuelo {flight.get('id', '?')} sin campos: {sorted(missing)}")
    if not flight["official_source_url"].startswith("https://"):
        raise ValueError(f"Vuelo {flight['id']} debe tener una fuente HTTPS")
    attribution = flight.get("passenger_attribution")
    if attribution and attribution.get("status") == "confirmed" and not attribution.get("official_source_url"):
        raise ValueError(f"La atribución confirmada de {flight['id']} necesita fuente oficial explícita")


def estimate_cost(flight: dict) -> dict:
    """Estimación transparente: tarifa configurable por hora y rango ±20 %."""
    rate = float(flight.get("estimated_cost_eur_per_hour", 6000))
    estimate = round(float(flight["duration_minutes"]) / 60 * rate)
    return {"low_eur": round(estimate * 0.8), "central_eur": estimate, "high_eur": round(estimate * 1.2), "method": "duration_hours * rate_eur_per_hour; range ±20%"}


def build_report(flights: list[dict]) -> dict:
    for flight in flights:
        validate_flight(flight)
    costs = [estimate_cost(f) for f in flights]
    return {
        "generated_at": datetime.utcnow().isoformat(timespec="seconds") + "Z",
        "scope": "completed historical flights only",
        "flight_count": len(flights),
        "total_duration_hours": round(sum(f["duration_minutes"] for f in flights) / 60, 2),
        "estimated_cost_eur": {key: sum(c[key] for c in costs) for key in ("low_eur", "central_eur", "high_eur")},
        "aircraft": dict(Counter(f["aircraft"] for f in flights)),
        "flights": [{**f, "estimated_cost": c} for f, c in zip(flights, costs)],
    }


def render_weekly_image(report: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    values = [report["flight_count"], report["total_duration_hours"], report["estimated_cost_eur"]["central_eur"] / 1000]
    labels = ["Vuelos", "Horas", "Coste central (k€)"]
    colors = ["#56c596", "#62a8e8", "#f4b942"]
    max_value = max(values) or 1
    bars = []
    for i, (label, value, color) in enumerate(zip(labels, values, colors)):
        height = round(220 * value / max_value)
        x = 130 + i * 240
        y = 300 - height
        bars.append(f'<rect x="{x}" y="{y}" width="120" height="{height}" rx="8" fill="{color}"/><text x="{x + 60}" y="{y - 12}" text-anchor="middle" fill="white" font-weight="bold">{value:g}</text><text x="{x + 60}" y="335" text-anchor="middle" fill="white">{label}</text>')
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="900" height="430" viewBox="0 0 900 430">
<rect width="900" height="430" fill="#101820"/>
<text x="450" y="48" text-anchor="middle" fill="white" font-family="Arial" font-size="24" font-weight="bold">Falcon Monitor España · resumen semanal (prueba)</text>
<line x1="80" y1="300" x2="820" y2="300" stroke="#5d6b73"/>
{''.join(bars)}
<text x="450" y="390" text-anchor="middle" fill="#b9c5cc" font-family="Arial" font-size="15">Solo datos históricos · sin publicación · costes estimados</text>
</svg>'''
    path.with_suffix(".svg").write_text(svg, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("output"))
    args = parser.parse_args()
    report = build_report(load_flights(args.input))
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (args.output / "dry_run_post.txt").write_text("[DRY RUN] Informe generado; no se publica en X.\n", encoding="utf-8")
    render_weekly_image(report, args.output / "weekly_summary.png")
    print(json.dumps({"flights": report["flight_count"], "output": str(args.output)}, ensure_ascii=False))
