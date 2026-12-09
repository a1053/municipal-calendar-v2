/* Tablas por torneo: Apertura, Clausura y Acumulada (Apertura + Clausura de la misma temporada).
 * Funciones puras (sin DOM) probadas con Node: tests/tablas.test.js
 *
 * Reglamento (AGN, Fútbol Centroamérica): la acumulada suma los puntos de ambos torneos y los dos
 * equipos con menos puntos acumulados descienden. Desempate (dato de Jorge), en este orden:
 *  1) puntos en los enfrentamientos directos entre los empatados, 2) diferencia de goles,
 *  3) goles a favor, 4) goles de visitante.
 * Con los resultados de la liga (`results`) se aplican los cuatro; sin ellos solo 2 y 3 y las filas
 * empatadas en puntos quedan con `tied: true` para avisar que ese orden puede cambiar.
 * Los criterios 2 y 3 usan las tablas de ESPN (en el Apertura ESPN y el marcador de dos equipos no coinciden).
 */
(function (root) {
  "use strict";
  const DESEMPATE_CONFIRMADO = false;
  const RELEGATED = 2;
  const KEYS = ["pj", "g", "e", "p", "gf", "gc", "pts"];

  /** "apertura" | "clausura" | null según el nombre del grupo que da ESPN. */
  function kind(name) {
    const s = String(name || "").toLowerCase();
    return s.includes("clausura") ? "clausura" : s.includes("apertura") ? "apertura" : null;
  }

  /** Suma las dos tablas por equipo y ordena. Devuelve filas con pos y relegation. */
  function consolidate(apertura, clausura, relegated, results) {
    const n = relegated == null ? RELEGATED : relegated;
    const map = new Map();
    const add = (rows) => (rows || []).forEach((r) => {
      const id = r.team_id || r.name;
      const cur = map.get(id) || { team_id: r.team_id, name: r.name, logo: r.logo, is_municipal: !!r.is_municipal, pj: 0, g: 0, e: 0, p: 0, gf: 0, gc: 0, pts: 0 };
      KEYS.forEach((k) => { cur[k] += Number(r[k]) || 0; });
      if (r.is_municipal) cur.is_municipal = true;
      map.set(id, cur);
    });
    add(apertura); add(clausura);
    const rows = [...map.values()].map((r) => ({ ...r, dg: r.gf - r.gc }));
    const base = (a, b) => b.dg - a.dg || b.gf - a.gf;
    rows.sort((a, b) => b.pts - a.pts || base(a, b) || a.name.localeCompare(b.name));
    const full = Array.isArray(results) && results.length > 0;
    if (full) {
      const out = [];
      for (let i = 0; i < rows.length;) {
        let j = i + 1;
        while (j < rows.length && rows[j].pts === rows[i].pts) j++;
        out.push(...breakTies(rows.slice(i, j), results));
        i = j;
      }
      rows.splice(0, rows.length, ...out);
    }
    rows.forEach((r, i) => {
      r.pos = i + 1; r.relegation = i >= rows.length - n;
      r.tied = !full && ((i > 0 && rows[i - 1].pts === r.pts) || (i < rows.length - 1 && rows[i + 1].pts === r.pts));
    });
    return rows;
  }

  /** Ordena equipos con los mismos puntos: enfrentamientos directos, DG, GF, goles de visitante. */
  function breakTies(group, results) {
    if (group.length < 2) return group;
    const ids = new Set(group.map((r) => r.team_id));
    const h2h = new Map(group.map((r) => [r.team_id, 0]));
    const away = new Map(group.map((r) => [r.team_id, 0]));
    results.forEach((m) => {
      if (ids.has(m.away)) away.set(m.away, away.get(m.away) + (Number(m.ag) || 0));
      if (!ids.has(m.home) || !ids.has(m.away)) return;
      const hg = Number(m.hg) || 0, ag = Number(m.ag) || 0;
      h2h.set(m.home, h2h.get(m.home) + (hg > ag ? 3 : hg === ag ? 1 : 0));
      h2h.set(m.away, h2h.get(m.away) + (ag > hg ? 3 : hg === ag ? 1 : 0));
    });
    return group.slice().sort((a, b) => h2h.get(b.team_id) - h2h.get(a.team_id) || b.dg - a.dg || b.gf - a.gf
      || away.get(b.team_id) - away.get(a.team_id) || a.name.localeCompare(b.name));
  }

  /** Reordena una tabla de un torneo con el reglamento (ESPN desempata por diferencia de goles, sin mirar
   *  los enfrentamientos directos). `results` = partidos del torneo; sin ellos se deja el orden de ESPN. */
  function orderByRules(rows, results) {
    if (!rows || !rows.length || !Array.isArray(results) || !results.length) return rows;
    const sorted = rows.slice().sort((a, b) => b.pts - a.pts);   // estable: respeta el orden de ESPN dentro del empate
    const out = [];
    for (let i = 0; i < sorted.length;) {
      let j = i + 1;
      while (j < sorted.length && sorted[j].pts === sorted[i].pts) j++;
      out.push(...breakTies(sorted.slice(i, j), results));
      i = j;
    }
    return out.map((r, i) => ({ ...r, pos: i + 1 }));
  }

  /** Decide qué tablas hay: live = grupo principal de ESPN, archive = Apertura final guardada. */
  function resolve(liveGroup, archive, results) {
    const k = liveGroup ? kind(liveGroup.name) : null;
    const arch = archive && archive.rows && archive.rows.length ? archive.rows : null;
    const liveRows = liveGroup && liveGroup.rows && liveGroup.rows.length ? liveGroup.rows : null;
    let apertura = arch || (k !== "clausura" ? liveRows : null);
    const clausura = k === "clausura" && liveRows && liveRows.some((r) => (r.pj || 0) > 0) ? liveRows : null;
    if (k === "apertura" && liveRows && !arch) apertura = liveRows;
    const by = (t) => (Array.isArray(results) ? results.filter((m) => m.t === t) : []);
    apertura = orderByRules(apertura, by("apertura"));
    const clausuraOrd = orderByRules(clausura, by("clausura"));
    return { apertura, clausura: clausuraOrd, acumulada: apertura || clausura ? consolidate(apertura, clausuraOrd, null, results) : null, fullTiebreak: Array.isArray(results) && results.length > 0, clausuraStarted: !!clausuraOrd };
  }

  const api = { DESEMPATE_CONFIRMADO, RELEGATED, kind, consolidate, orderByRules, resolve };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.MuniTablas = api;
})(typeof window !== "undefined" ? window : globalThis);
