/* Tablas por torneo: Apertura, Clausura y Acumulada (Apertura + Clausura de la misma temporada).
 * Funciones puras (sin DOM) probadas con Node: tests/tablas.test.js
 *
 * Reglamento (AGN, Fútbol Centroamérica): la acumulada suma los puntos de ambos torneos y los dos
 * equipos con menos puntos acumulados descienden. Desempate (dato de Jorge), en este orden:
 *  1) puntos en los enfrentamientos directos entre los empatados, 2) diferencia de goles,
 *  3) goles a favor, 4) goles de visitante.
 * Los criterios 1 y 4 necesitan los resultados de todos los partidos de la liga, que el sitio no
 * tiene (solo los de Municipal). Se aplican 2 y 3 y las filas empatadas en puntos quedan con
 * `tied: true` para avisar que el orden entre ellas puede cambiar (DESEMPATE_COMPLETO = false).
 */
(function (root) {
  "use strict";
  const DESEMPATE_COMPLETO = false;
  const RELEGATED = 2;
  const KEYS = ["pj", "g", "e", "p", "gf", "gc", "pts"];

  /** "apertura" | "clausura" | null según el nombre del grupo que da ESPN. */
  function kind(name) {
    const s = String(name || "").toLowerCase();
    return s.includes("clausura") ? "clausura" : s.includes("apertura") ? "apertura" : null;
  }

  /** Suma las dos tablas por equipo y ordena. Devuelve filas con pos y relegation. */
  function consolidate(apertura, clausura, relegated) {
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
    rows.sort((a, b) => b.pts - a.pts || b.dg - a.dg || b.gf - a.gf || a.name.localeCompare(b.name));
    rows.forEach((r, i) => {
      r.pos = i + 1; r.relegation = i >= rows.length - n;
      r.tied = (i > 0 && rows[i - 1].pts === r.pts) || (i < rows.length - 1 && rows[i + 1].pts === r.pts);
    });
    return rows;
  }

  /** Decide qué tablas hay: live = grupo principal de ESPN, archive = Apertura final guardada. */
  function resolve(liveGroup, archive) {
    const k = liveGroup ? kind(liveGroup.name) : null;
    const arch = archive && archive.rows && archive.rows.length ? archive.rows : null;
    const liveRows = liveGroup && liveGroup.rows && liveGroup.rows.length ? liveGroup.rows : null;
    let apertura = arch || (k !== "clausura" ? liveRows : null);
    const clausura = k === "clausura" && liveRows && liveRows.some((r) => (r.pj || 0) > 0) ? liveRows : null;
    if (k === "apertura" && liveRows && !arch) apertura = liveRows;
    return { apertura, clausura, acumulada: apertura || clausura ? consolidate(apertura, clausura) : null, clausuraStarted: !!clausura };
  }

  const api = { DESEMPATE_COMPLETO, RELEGATED, kind, consolidate, resolve };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.MuniTablas = api;
})(typeof window !== "undefined" ? window : globalThis);
