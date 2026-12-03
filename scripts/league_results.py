"""Resultados de todos los partidos de la liga (fase regular), para los desempates de la tabla acumulada.

El Apertura queda guardado en data/apertura_2026_results.json (ESPN lo reemplaza al cambiar de torneo);
el Clausura se baja de ESPN en cada publicación.
"""
from __future__ import annotations

import json
from pathlib import Path

ARCHIVE = Path(__file__).resolve().parent.parent / "data" / "apertura_2026_results.json"


def results_from_scoreboard(obj: dict) -> list[dict]:
    """Partidos terminados: {id, date, home, away, hg, ag} (home/away = id de equipo ESPN)."""
    out = []
    for ev in (obj or {}).get("events") or []:
        for comp in ev.get("competitions") or []:
            st = ((comp.get("status") or ev.get("status") or {}).get("type")) or {}
            if not (st.get("completed") or st.get("state") == "post"):
                continue
            sides = {}
            for c in comp.get("competitors") or []:
                try:
                    sides[c.get("homeAway")] = (str((c.get("team") or {}).get("id", "")), int(float(c.get("score"))))
                except (TypeError, ValueError):
                    pass
            if "home" in sides and "away" in sides and sides["home"][0] and sides["away"][0]:
                out.append({"id": str(ev.get("id", "")), "date": (ev.get("date") or "")[:10],
                            "home": sides["home"][0], "away": sides["away"][0],
                            "hg": sides["home"][1], "ag": sides["away"][1]})
    return out


def regular_only(matches: list[dict], rounds: int = 22) -> list[dict]:
    """Quita los partidos de liguilla: cada equipo solo tiene `rounds` partidos de fase regular."""
    count: dict[str, int] = {}
    kept = []
    for m in sorted(matches, key=lambda x: (x["date"], x["id"])):
        if count.get(m["home"], 0) >= rounds or count.get(m["away"], 0) >= rounds:
            continue
        count[m["home"]] = count.get(m["home"], 0) + 1
        count[m["away"]] = count.get(m["away"], 0) + 1
        kept.append(m)
    return kept


def load_archive(path: Path = ARCHIVE) -> list[dict]:
    try:
        obj = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return obj.get("matches") or []


def build(apertura: list[dict], clausura: list[dict]) -> dict:
    return {"matches": [{**m, "t": "apertura"} for m in apertura] + [{**m, "t": "clausura"} for m in clausura]}
