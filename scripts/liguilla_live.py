"""Liguilla en curso: series (ida y vuelta) leídas de ESPN y probabilidades por simulación.

Reglas (Emisoras Unidas, Apertura 2026):
  - Ronda previa: 3.º vs 6.º y 4.º vs 5.º. Semifinales: el 1.º contra el peor ubicado de los dos ganadores
    de la previa y el 2.º contra el mejor ubicado. Final entre los ganadores.
  - Cada serie es ida y vuelta; la vuelta es en casa del mejor ubicado en la fase regular.
  - Previa y semifinales: gana el mejor global (diferencia de goles de la serie). Si sigue empatada no hay
    tiempos extra: avanza el mejor ubicado en la tabla.
  - Final: gana el global; si sigue empatada hay tiempos extra y penales (se toma 50/50).
Lo que no publica la liga (quién cierra en casa la final) se supone igual que en las otras series.

Modelo (ver ratings() y Model): goles a favor y en contra de cada equipo de local y de visitante, con más peso a los partidos recientes y a los de liguilla, ajustados al promedio de la liga,
ventaja de local, goles Poisson). Los partidos jugados cuentan tal cual; uno en juego suma lo que falta.
"""
from __future__ import annotations

import hashlib
import math
import random
import re
from datetime import datetime, timezone

import odds

DEFAULT_SIMS = 20000
STAGES = ("previa", "semis", "final")
LABELS = {"previa": "Ronda previa", "semis": "Semifinales", "final": "Final"}


def stage_of(slug: str) -> str | None:
    s = (slug or "").lower()
    if "qualif" in s:
        return "previa"
    if "quarter" in s:
        return None
    if "semifinal" in s:
        return "semis"
    if "final" in s:
        return "final"
    return None


def _minute(status: dict) -> int | None:
    m = re.match(r"\s*(\d+)", str((status or {}).get("displayClock") or ""))
    return int(m.group(1)) if m else None


def series_from_scoreboard(obj: dict, tournament: str) -> list[dict]:
    """Series de la fase final de `tournament` ("apertura"/"clausura"), con sus partidos."""
    found: dict[tuple, dict] = {}
    for ev in (obj or {}).get("events") or []:
        slug = ((ev.get("season") or {}).get("slug")) or ""
        if not slug.lower().startswith(f"{tournament}---"):
            continue
        stage = stage_of(slug)
        if not stage:
            continue
        for comp in ev.get("competitions") or []:
            sides = {}
            for c in comp.get("competitors") or []:
                t = c.get("team") or {}
                if c.get("homeAway") in ("home", "away") and t.get("id"):
                    try:
                        score = int(float(c.get("score")))
                    except (TypeError, ValueError):
                        score = 0
                    sides[c["homeAway"]] = {"id": str(t["id"]), "name": t.get("displayName") or t.get("name") or "",
                                            "logo": t.get("logo") or "", "score": score}
            if len(sides) != 2:
                continue
            st = comp.get("status") or ev.get("status") or {}
            state = (st.get("type") or {}).get("state") or "pre"
            leg = ((comp.get("leg") or {}).get("value"))
            key = (stage, frozenset((sides["home"]["id"], sides["away"]["id"])))
            s = found.setdefault(key, {"stage": stage, "teams": {}, "legs": []})
            for side in sides.values():
                s["teams"][side["id"]] = {"name": side["name"], "logo": side["logo"]}
            s["legs"].append({"n": int(leg) if leg else None, "home": sides["home"]["id"], "away": sides["away"]["id"],
                              "hg": sides["home"]["score"], "ag": sides["away"]["score"], "state": state,
                              "minute": _minute(st) if state == "in" else None,
                              "date": ev.get("date") or comp.get("date") or "", "event_id": str(ev.get("id", ""))})
    out = []
    for s in found.values():
        s["legs"].sort(key=lambda l: (l["n"] or 9, l["date"]))
        for i, l in enumerate(s["legs"], 1):
            l["n"] = l["n"] or i
        s["ids"] = sorted(s["teams"])
        out.append(s)
    return out


# ---------------------------------------------------------------- simulación
HALF_LIFE = 10       # un partido pierde la mitad de su peso cada 10 partidos del equipo
PRIOR = 5            # partidos "de promedio de la liga" que se mezclan con lo real
VENUE_BLEND = 0.5    # peso del rendimiento de local / visitante frente al general
TILT = 0.10          # por gol de diferencia (máx. 2) en la vuelta: el que va abajo arriesga más, el que gana se cuida


def ratings(matches: list[dict]) -> dict | None:
    """Fuerza de cada equipo a partir de partidos {date, home, away, hg, ag, w}.

    Devuelve {"mu_h", "mu_a", "att_h", "def_h", "att_a", "def_a"} con razones respecto al promedio de la liga
    (att = qué tanto anota, def = qué tanto recibe; mayor = más goles). Los partidos recientes pesan más.
    """
    ms = [m for m in matches if m.get("home") and m.get("away")]
    if len(ms) < 20:
        return None
    mu_h = sum(m["hg"] for m in ms) / len(ms) or 1.0
    mu_a = sum(m["ag"] for m in ms) / len(ms) or 1.0
    mu = (mu_h + mu_a) / 2
    per: dict[str, list] = {}
    for m in sorted(ms, key=lambda x: (x["date"], x.get("id", "")), reverse=True):
        per.setdefault(m["home"], []).append((True, m["hg"], m["ag"], m.get("w", 1)))
        per.setdefault(m["away"], []).append((False, m["ag"], m["hg"], m.get("w", 1)))

    def shrink(total: float, w: float, avg: float) -> float:
        return (total + PRIOR * avg) / ((w + PRIOR) * avg)

    out = {"mu_h": mu_h, "mu_a": mu_a, "att_h": {}, "def_h": {}, "att_a": {}, "def_a": {}}
    for t, lst in per.items():
        acc = {k: [0.0, 0.0, 0.0] for k in ("all", "h", "a")}   # peso, goles a favor, goles en contra
        for age, (home, gf, gc, w) in enumerate(lst):
            f = w * 0.5 ** (age / HALF_LIFE)
            for k in ("all", "h" if home else "a"):
                acc[k][0] += f; acc[k][1] += f * gf; acc[k][2] += f * gc
        att_all, def_all = shrink(acc["all"][1], acc["all"][0], mu), shrink(acc["all"][2], acc["all"][0], mu)
        out["att_h"][t] = VENUE_BLEND * shrink(acc["h"][1], acc["h"][0], mu_h) + (1 - VENUE_BLEND) * att_all
        out["def_h"][t] = VENUE_BLEND * shrink(acc["h"][2], acc["h"][0], mu_a) + (1 - VENUE_BLEND) * def_all
        out["att_a"][t] = VENUE_BLEND * shrink(acc["a"][1], acc["a"][0], mu_a) + (1 - VENUE_BLEND) * att_all
        out["def_a"][t] = VENUE_BLEND * shrink(acc["a"][2], acc["a"][0], mu_h) + (1 - VENUE_BLEND) * def_all
    return out


class Model:
    def __init__(self, rows: list[dict], seed: int, final_pens: float = 0.5, rating: dict | None = None):
        self.rng = random.Random(seed)
        self.mu, self.st = odds.strengths(rows)
        self.rt = rating
        self.seed_of = {r["team_id"]: r["pos"] for r in rows if r.get("pos")}
        self.final_pens = final_pens

    def lam(self, home: str, away: str, dd: int = 0) -> tuple[float, float]:
        """Goles esperados (local, visita). `dd` = goles del local menos goles del visitante en la ida (solo vuelta)."""
        if self.rt and home in self.rt["att_h"] and away in self.rt["att_a"]:
            r = self.rt
            lh = r["mu_h"] * r["att_h"][home] * r["def_a"][away]
            lv = r["mu_a"] * r["att_a"][away] * r["def_h"][home]
        else:
            ah, dh = self.st[home]
            aa, da = self.st[away]
            lh, lv = self.mu * odds.HOME_BOOST * ah * da, self.mu / odds.HOME_BOOST * aa * dh
        t = min(abs(dd), 2)
        if dd < 0:      # el local va perdiendo la serie
            lh, lv = lh * (1 + TILT * t), lv * (1 - TILT * t / 2)
        elif dd > 0:    # el local va ganando la serie
            lh, lv = lh * (1 - TILT * t / 2), lv * (1 + TILT * t)
        return lh, lv

    def better(self, a: str, b: str) -> str:
        return a if self.seed_of.get(a, 99) <= self.seed_of.get(b, 99) else b

    def legs(self, a: str, b: str, known: list[dict]) -> list[tuple[str, str, dict | None]]:
        """Dos partidos (local, visitante, dato conocido): ida en casa del peor ubicado, vuelta en la del mejor."""
        best = self.better(a, b)
        worst = b if best == a else a
        std = [(worst, best), (best, worst)]
        by_n = {l["n"]: l for l in known}
        out = []
        for i, (h, v) in enumerate(std, 1):
            l = by_n.get(i)
            if l:
                h, v = l["home"], l["away"]
            out.append((h, v, l))
        return out

    def play(self, a: str, b: str, known: list[dict], final: bool = False) -> tuple[str, int, int]:
        ga = gb = 0
        for n, (h, v, l) in enumerate(self.legs(a, b, known)):
            dd = 0
            if n == 1:  # vuelta: depende de cómo terminó la ida
                dd = (ga - gb) if h == a else (gb - ga)
            lh, lv = self.lam(h, v, dd)
            if l and l["state"] == "post":
                gh, gv = l["hg"], l["ag"]
            elif l and l["state"] == "in":
                left = max(0.0, 1 - (l["minute"] if l["minute"] is not None else 45) / 90)
                gh, gv = l["hg"] + odds._poisson(self.rng, lh * left), l["ag"] + odds._poisson(self.rng, lv * left)
            else:
                gh, gv = odds._poisson(self.rng, lh), odds._poisson(self.rng, lv)
            if h == a:
                ga, gb = ga + gh, gb + gv
            else:
                ga, gb = ga + gv, gb + gh
        if ga != gb:
            return (a if ga > gb else b), ga, gb
        if final:
            return (a if self.rng.random() < self.final_pens else b), ga, gb
        return self.better(a, b), ga, gb


def _wdl(lh: float, lv: float, base: int = 0) -> list[float]:
    pois = lambda lam, k: math.exp(-lam) * lam ** k / math.factorial(k)  # noqa: E731
    ph = [pois(lh, k) for k in range(15)]
    pv = [pois(lv, k) for k in range(15)]
    w = d = a = 0.0
    for i, x in enumerate(ph):
        for j, y in enumerate(pv):
            diff = base + i - j
            if diff > 0:
                w += x * y
            elif diff == 0:
                d += x * y
            else:
                a += x * y
    tot = w + d + a
    return [100 * w / tot, 100 * d / tot, 100 * a / tot]


def leg_probs(m: Model, leg: dict, first: dict | None = None) -> list[float] | None:
    """[gana local, empate, gana visita] en % de un partido que falta (o en juego, con lo que ya se anotó).

    `first` = la ida de la misma serie si este es la vuelta: si ya se jugó, la vuelta se calcula sabiendo cómo
    terminó (el que va abajo arriesga más); si no, se promedia sobre los resultados posibles de la ida.
    """
    if leg["state"] == "post":
        return None
    h, v = leg["home"], leg["away"]
    left = 1.0
    base = 0
    if leg["state"] == "in":
        left = max(0.0, 1 - (leg["minute"] if leg["minute"] is not None else 45) / 90)
        base = leg["hg"] - leg["ag"]

    def probs(dd: int) -> list[float]:
        lh, lv = m.lam(h, v, dd)
        return _wdl(lh * left, lv * left, base)

    if not first:
        res = probs(0)
    elif first["state"] in ("post", "in"):
        dd = (first["hg"] - first["ag"]) if first["home"] == h else (first["ag"] - first["hg"])
        res = probs(dd)
    else:  # ida sin jugar: se promedia sobre sus resultados posibles
        fh, fv = m.lam(first["home"], first["away"])
        pois = lambda lam, k: math.exp(-lam) * lam ** k / math.factorial(k)  # noqa: E731
        mix = [0.0, 0.0, 0.0]
        weights = {}
        for i in range(12):
            for j in range(12):
                diff = (i - j) if first["home"] == h else (j - i)
                weights[max(-2, min(2, diff))] = weights.get(max(-2, min(2, diff)), 0.0) + pois(fh, i) * pois(fv, j)
        tw = sum(weights.values())
        for dd, w in weights.items():
            for k, x in enumerate(probs(dd)):
                mix[k] += w / tw * x
        res = mix
    return [round(x, 1) for x in res]


LIGUILLA_WEIGHT = 2   # un partido de liguilla cuenta como dos de la fase regular (forma reciente y más presión)


def with_liguilla_form(rows: list[dict], series: list[dict], weight: int = LIGUILLA_WEIGHT) -> list[dict]:
    """Copia de la tabla con los partidos de liguilla ya jugados sumados (para medir la fuerza de cada equipo)."""
    adj = {r["team_id"]: {**r} for r in rows}
    for s in series:
        for l in s["legs"]:
            if l["state"] != "post" or l["home"] not in adj or l["away"] not in adj:
                continue
            for t, gf, gc in ((l["home"], l["hg"], l["ag"]), (l["away"], l["ag"], l["hg"])):
                r = adj[t]
                r["pj"] = (r.get("pj") or 0) + weight
                r["gf"] = (r.get("gf") or 0) + weight * gf
                r["gc"] = (r.get("gc") or 0) + weight * gc
    return list(adj.values())


def _known(series: list[dict], stage: str) -> dict:
    return {frozenset(s["ids"]): s["legs"] for s in series if s["stage"] == stage}


def simulate(rows: list[dict], series: list[dict], sims: int = DEFAULT_SIMS, seed: int = 1,
             qualify: int = 6, direct: int = 2, rating: dict | None = None) -> dict:
    """Cuenta cuántas veces cada equipo llega a semifinales, a la final y es campeón."""
    top = sorted((r for r in rows if r.get("pos") and r["pos"] <= qualify), key=lambda r: r["pos"])
    if len(top) < qualify:
        return {}
    m = Model(rows, seed, rating=rating)
    ids = [r["team_id"] for r in top]
    prev_known, semi_known, fin_known = _known(series, "previa"), _known(series, "semis"), _known(series, "final")
    real_semis = [s["ids"] for s in series if s["stage"] == "semis"]
    real_final = [s["ids"] for s in series if s["stage"] == "final"]
    # previa: 3.º-6.º y 4.º-5.º
    prev_pairs = [(ids[2], ids[5]), (ids[3], ids[4])] if qualify == 6 else []
    reach = {t: {"semis": 0, "final": 0, "champion": 0} for t in ids}
    prev_win = {t: 0 for t in ids}
    matchups: dict[str, dict] = {"semis": {}, "final": {}}
    for _ in range(sims):
        winners = []
        for a, b in prev_pairs:
            w, _, _ = m.play(a, b, prev_known.get(frozenset((a, b)), []))
            prev_win[w] += 1
            winners.append(w)
        direct_ids = ids[:direct]
        for t in direct_ids + winners:
            reach[t]["semis"] += 1
        if len(real_semis) >= 2:
            pairs = [tuple(p) for p in real_semis[:2]]
        else:
            ws = sorted(winners, key=lambda t: m.seed_of[t])
            pairs = [(direct_ids[0], ws[1]), (direct_ids[1], ws[0])]
        finalists = []
        for a, b in pairs:
            w, _, _ = m.play(a, b, semi_known.get(frozenset((a, b)), []))
            k = "|".join(sorted((a, b)))
            d = matchups["semis"].setdefault(k, {"a": a, "b": b, "n": 0, "wa": 0})
            d["n"] += 1
            d["wa"] += w == a
            finalists.append(w)
            reach[w]["final"] += 1
        a, b = tuple(real_final[0]) if real_final else (finalists[0], finalists[1])
        w, _, _ = m.play(a, b, fin_known.get(frozenset((a, b)), []), final=True)
        k = "|".join(sorted((a, b)))
        d = matchups["final"].setdefault(k, {"a": a, "b": b, "n": 0, "wa": 0})
        d["n"] += 1
        d["wa"] += w == a
        reach[w]["champion"] += 1
    pct = lambda c: round(100.0 * c / sims, 1)  # noqa: E731
    return {
        "sims": sims,
        "teams": {t: {"p_semis": pct(v["semis"]), "p_final": pct(v["final"]), "p_champion": pct(v["champion"]),
                      **({"p_previa": pct(prev_win[t])} if t in ids[2:] else {})} for t, v in reach.items()},
        "matchups": {st: sorted(({"a": d["a"], "b": d["b"], "p": pct(d["n"]), "p_a": round(100.0 * d["wa"] / d["n"], 1)}
                                 for d in mm.values()), key=lambda x: -x["p"]) for st, mm in matchups.items()},
    }


# ---------------------------------------------------------------- estadísticas
def team_stats(results: list[dict], tournament: str, ids: list[str]) -> dict:
    """Local/visita, racha y goles de cada equipo en la fase regular de `tournament`."""
    out = {}
    reg = sorted((r for r in results if r.get("t") == tournament), key=lambda r: (r["date"], r.get("id", "")))
    for t in ids:
        home = {"pj": 0, "pts": 0, "gf": 0, "gc": 0}
        away = {"pj": 0, "pts": 0, "gf": 0, "gc": 0}
        form = []
        for r in reg:
            if t not in (r["home"], r["away"]):
                continue
            is_home = r["home"] == t
            gf, gc = (r["hg"], r["ag"]) if is_home else (r["ag"], r["hg"])
            pts = 3 if gf > gc else 1 if gf == gc else 0
            d = home if is_home else away
            d["pj"] += 1; d["pts"] += pts; d["gf"] += gf; d["gc"] += gc
            form.append("G" if gf > gc else "E" if gf == gc else "P")
        out[t] = {"home": home, "away": away, "form": "".join(form[-5:])}
    return out


def head_to_head(results: list[dict], tournament: str, a: str, b: str) -> list[dict]:
    return [{"date": r["date"], "home": r["home"], "away": r["away"], "hg": r["hg"], "ag": r["ag"]}
            for r in sorted(results, key=lambda r: r["date"])
            if r.get("t") == tournament and {r["home"], r["away"]} == {a, b}]


def build(rows: list[dict], scoreboard: dict | None, results: list[dict], tournament: str,
          label: str, stamp: str, sims: int = DEFAULT_SIMS) -> dict | None:
    """Arma liguilla.json. None si no hay tabla de seis equipos o ESPN todavía no publica la fase final."""
    series = series_from_scoreboard(scoreboard or {}, tournament)
    rows = [r for r in rows if r.get("pos")]
    if not series or len(rows) < 6:
        return None
    key = "|".join(f"{s['stage']}:{','.join(s['ids'])}:" + ",".join(f"{l['hg']}-{l['ag']}{l['state']}" for l in s["legs"]) for s in series)
    seed = int(hashlib.sha256(key.encode()).hexdigest()[:12], 16)
    model_rows = with_liguilla_form(rows, series)
    played = [{"date": l["date"][:10], "id": l["event_id"], "home": l["home"], "away": l["away"], "hg": l["hg"], "ag": l["ag"], "w": LIGUILLA_WEIGHT}
              for s in series for l in s["legs"] if l["state"] == "post"]
    rating = ratings([{**r, "w": 1} for r in results if r.get("t") == tournament] + played)
    sim = simulate(model_rows, series, sims, seed, rating=rating)
    if not sim:
        return None
    info = {r["team_id"]: r for r in rows}
    tops = [r["team_id"] for r in sorted(rows, key=lambda r: r["pos"])[:6]]
    stats = team_stats(results, tournament, tops)
    teams = {}
    for t in tops:
        r = info[t]
        teams[t] = {"team_id": t, "name": r["name"], "logo": r.get("logo"), "seed": r["pos"], "pts": r.get("pts"), "pj": r.get("pj"),
                    "g": r.get("g"), "e": r.get("e"), "p": r.get("p"), "gf": r.get("gf"), "gc": r.get("gc"),
                    "is_municipal": bool(r.get("is_municipal")), **stats.get(t, {}), **sim["teams"].get(t, {})}
    pm = Model(model_rows, seed, rating=rating)
    for s in series:
        for l in s["legs"]:
            l["p"] = leg_probs(pm, l, next((x for x in s["legs"] if x["n"] == 1), None) if l["n"] == 2 else None)
    out_series = []
    for s in sorted(series, key=lambda s: (STAGES.index(s["stage"]), min(info.get(i, {}).get("pos", 99) for i in s["ids"]))):
        a, b = sorted(s["ids"], key=lambda i: info.get(i, {}).get("pos", 99))
        agg = {a: 0, b: 0}
        played = 0
        for l in s["legs"]:
            if l["state"] in ("post", "in"):
                agg[l["home"]] += l["hg"]; agg[l["away"]] += l["ag"]
                played += l["state"] == "post"
        out_series.append({"stage": s["stage"], "a": a, "b": b, "agg": [agg[a], agg[b]], "legs": s["legs"],
                           "played": played, "total": max(2, len(s["legs"])), "h2h": head_to_head(results, tournament, a, b)})
    # equipos que ESPN trae y no están en el top 6 (no debería pasar)
    for s in series:
        for i, tm in s["teams"].items():
            teams.setdefault(i, {"team_id": i, "name": tm["name"], "logo": tm["logo"], "seed": None})
    for st, lst in sim["matchups"].items():
        for mu in lst:
            mu["h2h"] = head_to_head(results, tournament, mu["a"], mu["b"])
            # cruce todavía sin fecha: ida en casa del peor ubicado, vuelta en casa del mejor
            pre = [{"n": i, "home": h, "away": v, "state": "pre"} for i, (h, v, _) in enumerate(pm.legs(mu["a"], mu["b"], []), 1)]
            mu["legs"] = [{**l, "p": leg_probs(pm, l, pre[0] if l["n"] == 2 else None)} for l in pre]
    return {"updated": stamp, "tournament": label, "sims": sim["sims"], "teams": teams, "series": out_series,
            "matchups": sim["matchups"]}
