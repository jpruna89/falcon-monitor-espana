from __future__ import annotations

import argparse
import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from math import isfinite
from pathlib import Path
from urllib.parse import urlsplit



def load_flights(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("El fichero de vuelos debe contener una lista JSON")
    return data


def explicit_attribution(flight: dict) -> dict | None:
    evidence = flight.get("passenger_attribution") or {}
    status = evidence.get("status")
    if status not in {"confirmed", "press_reported"}:
        return None
    source_key = "official_source_url" if status == "confirmed" else "press_source_url"
    url = evidence.get(source_key, "")
    parsed = urlsplit(url)
    if (parsed.scheme != "https" or not parsed.hostname or parsed.path in {"", "/"}
            or evidence.get("explicit_link_to_flight") is not True):
        return None
    return {"status": status, "source_url": url}


def validate_flight(flight: dict) -> None:
    required = {"id", "completed_at", "aircraft", "origin", "destination", "duration_minutes", "official_source_url"}
    missing = required - flight.keys()
    if missing:
        raise ValueError(f"Vuelo {flight.get('id', '?')} sin campos: {sorted(missing)}")
    if not flight["official_source_url"].startswith("https://"):
        raise ValueError(f"Vuelo {flight['id']} debe tener una fuente HTTPS")


def estimate_cost(flight: dict) -> dict:
    """Calcula únicamente estimaciones con tarifa y referencia documentadas."""
    source = urlsplit(flight.get("cost_source_url") or "")
    rate = flight.get("estimated_cost_eur_per_hour")
    if source.scheme != "https" or not source.hostname or source.path in {"", "/"}:
        return {}
    if not isinstance(rate, (int, float)) or not isfinite(rate) or rate <= 0:
        return {}
    estimate = float(flight["duration_minutes"]) / 60 * rate
    return {"low_eur": round(estimate * 0.8), "central_eur": round(estimate),
            "high_eur": round(estimate * 1.2), "rate_eur_per_hour": rate,
            "source_url": source.geturl(),
            "method": "Horas × tarifa documentada. Sensibilidad ilustrativa de ±20 %."}


def build_report(flights: list[dict], *, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    eligible = []
    for flight in flights:
        validate_flight(flight)
        completed = datetime.fromisoformat(flight["completed_at"])
        if completed.utcoffset() is None:
            raise ValueError(f"El vuelo {flight['id']} necesita una fecha con zona horaria")
        if completed <= now:
            eligible.append(flight)
    flights = eligible
    costs = [estimate_cost(f) for f in flights]
    rows = []
    for flight, cost in zip(flights, costs):
        row = {key: flight[key] for key in (
            "id", "aircraft", "completed_at", "origin", "destination",
            "duration_minutes", "official_source_url",
        )}
        row["presidential_attribution"] = explicit_attribution(flight)
        row["estimated_cost"] = cost
        rows.append(row)
    week_start = now - timedelta(days=7)
    weekly_rows = [row for row in rows
                   if datetime.fromisoformat(row["completed_at"]) > week_start]
    confirmed = [row for row in weekly_rows
                 if (row["presidential_attribution"] or {}).get("status") == "confirmed"]
    possible = [row for row in weekly_rows
                if (row["presidential_attribution"] or {}).get("status") == "press_reported"]
    return {
        "generated_at": now.isoformat(timespec="seconds"),
        "weekly_period_start_exclusive": week_start.isoformat(timespec="seconds"),
        "scope": "completed historical flights only",
        "flight_count": len(flights),
        "total_duration_hours": round(sum(f["duration_minutes"] for f in flights) / 60, 2),
        "estimated_cost_eur": {key: sum(c[key] for c in costs if c) for key in ("low_eur", "central_eur", "high_eur")},
        "aircraft": dict(Counter(f["aircraft"] for f in flights)),
        "confirmed_presidential_count": len(confirmed),
        "confirmed_with_cost_count": sum(bool(row["estimated_cost"]) for row in confirmed),
        "confirmed_presidential_cost_eur": {
            key: sum(row["estimated_cost"][key] for row in confirmed if row["estimated_cost"])
            for key in ("low_eur", "central_eur", "high_eur")
        },
        "possible_presidential_count": len(possible),
        "possible_with_cost_count": sum(bool(row["estimated_cost"]) for row in possible),
        "possible_presidential_cost_eur": {
            key: sum(row["estimated_cost"][key] for row in possible if row["estimated_cost"])
            for key in ("low_eur", "central_eur", "high_eur")
        },
        "flights": rows,
    }


def render_weekly_image(report: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    values = [report["confirmed_presidential_count"], report["possible_presidential_count"]]
    labels = ["Confirmados", "Posibles según prensa"]
    colors = ["#56c596", "#62a8e8"]
    amounts = []
    for group in ("confirmed", "possible"):
        covered = report[f"{group}_with_cost_count"]
        total = report[f"{group}_presidential_count"]
        cost = report[f"{group}_presidential_cost_eur"]["central_eur"]
        amounts.append(f"{cost} € ({covered}/{total} con coste)" if covered else "sin estimaciones")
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
<text x="450" y="390" text-anchor="middle" fill="#b9c5cc" font-family="Arial" font-size="15">Coste estimado: confirmados {amounts[0]} · posibles {amounts[1]}</text>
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
    drafts = ["[MODO PRUEBA]"]
    for flight in report["flights"]:
        drafts.append(f"Vuelo finalizado ({flight['id']}). Fuente: {flight['official_source_url']}")
        evidence = flight["presidential_attribution"]
        if evidence:
            wording = ("Una fuente oficial confirma que el presidente viajó en este vuelo."
                       if evidence["status"] == "confirmed"
                       else "Según la información publicada, el presidente habría viajado en este vuelo. Sin confirmación oficial.")
            drafts.append(f"Respuesta a {flight['id']}: {wording} {evidence['source_url']}")
    (args.output / "dry_run_post.txt").write_text("\n".join(drafts) + "\n", encoding="utf-8")
    render_weekly_image(report, args.output / "weekly_summary.png")
    print(json.dumps({"flights": report["flight_count"], "output": str(args.output)}, ensure_ascii=False))
