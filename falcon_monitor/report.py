from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from math import isfinite
from urllib.parse import urlsplit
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


def article_url(value: str) -> bool:
    url = urlsplit(value)
    return url.scheme == "https" and bool(url.hostname) and url.path not in {"", "/"}


def estimate_cost(flight: dict) -> dict | None:
    rate = flight.get("estimated_cost_eur_per_hour")
    source = flight.get("cost_source_url") or ""
    if not article_url(source) or not isinstance(rate, (int, float)) or not isfinite(rate) or rate <= 0:
        return None
    cost = flight["duration_minutes"] / 60 * rate
    return {"low_eur": round(cost * .8), "central_eur": round(cost),
            "high_eur": round(cost * 1.2), "rate_eur_per_hour": rate,
            "source_url": source, "method": "Horas × tarifa. Sensibilidad ilustrativa de ±20 %."}


def build_report(flights: list[dict], *, now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    week_start = now - timedelta(days=7)
    groups = {"confirmed": [], "press_reported": []}
    rows = []
    seen = set()
    for flight in flights:
        validate_flight(flight)
        completed = datetime.fromisoformat(flight["completed_at"])
        if completed.utcoffset() is None:
            raise ValueError("La fecha debe incluir zona horaria")
        if completed > now:
            continue
        if flight["id"] in seen:
            raise ValueError("ID de vuelo duplicado")
        seen.add(flight["id"])
        row = {key: flight[key] for key in ("id", "aircraft", "completed_at", "origin",
                                           "destination", "duration_minutes", "official_source_url")}
        evidence = flight.get("passenger_attribution") or {}
        status = evidence.get("status")
        source_key = "official_source_url" if status == "confirmed" else "press_source_url"
        source = evidence.get(source_key) or ""
        row["estimated_cost"] = estimate_cost(flight)
        if status in groups and evidence.get("explicit_link_to_flight") is True and article_url(source):
            row["presidential_attribution"] = {"status": status, "source_url": source}
            if completed > week_start:
                groups[status].append(row)
        rows.append(row)
    weekly = {}
    for status, trips in groups.items():
        costs = [row["estimated_cost"] for row in trips if row["estimated_cost"]]
        weekly[status] = {"count": len(trips), "with_cost": len(costs), "trips": trips,
                          "estimated_cost_eur": {key: sum(cost[key] for cost in costs) if costs else None
                                                for key in ("low_eur", "central_eur", "high_eur")}}
    return {"generated_at": now.isoformat(), "weekly_period_start_exclusive": week_start.isoformat(),
            "flight_count": len(rows), "weekly": weekly, "flights": rows}


def render_weekly_image(report: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    groups = [report["weekly"][status] for status in ("confirmed", "press_reported")]
    values = [group["count"] for group in groups]
    labels = ["Confirmados", "Posibles según prensa"]
    colors = ["#56c596", "#62a8e8"]
    totals = [group["estimated_cost_eur"]["central_eur"] for group in groups]
    costs = [f"{total} € ({group['with_cost']}/{group['count']} con coste)" if total is not None
             else "sin estimaciones" for total, group in zip(totals, groups)]
    maximum = max(values) or 1
    bars = []
    for i, (label, value, color) in enumerate(zip(labels, values, colors)):
        height = round(220 * value / maximum)
        x = 130 + i * 240
        y = 300 - height
        bars.append(f'<rect x="{x}" y="{y}" width="120" height="{height}" rx="8" fill="{color}"/><text x="{x+60}" y="{y-12}" text-anchor="middle" fill="white" font-weight="bold">{value:g}</text><text x="{x+60}" y="335" text-anchor="middle" fill="white">{label}</text>')
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="900" height="430"><rect width="900" height="430" fill="#101820"/><text x="450" y="48" text-anchor="middle" fill="white" font-family="Arial" font-size="24" font-weight="bold">Falcon Monitor España · resumen semanal (prueba)</text><line x1="80" y1="300" x2="820" y2="300" stroke="#5d6b73"/>{"".join(bars)}<text x="450" y="390" text-anchor="middle" fill="#b9c5cc" font-family="Arial" font-size="15">Coste estimado · confirmados: {costs[0]} · posibles: {costs[1]}</text></svg>'''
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
        attribution = flight.get("presidential_attribution")
        if attribution:
            wording = ("Una fuente oficial confirma que el presidente viajó en este vuelo."
                       if attribution["status"] == "confirmed" else
                       "Según la prensa, el presidente habría viajado en este vuelo. Sin confirmación oficial.")
            drafts.append(f"Respuesta a {flight['id']}: {wording} {attribution['source_url']}")
    (args.output / "dry_run_post.txt").write_text("\n".join(drafts) + "\n", encoding="utf-8")
    render_weekly_image(report, args.output / "weekly_summary.png")
    print(json.dumps({"flights": report["flight_count"], "output": str(args.output)}, ensure_ascii=False))
