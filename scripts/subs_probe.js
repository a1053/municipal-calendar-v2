const base = process.argv[2];
(async () => {
  const r = await fetch(`${base}/data/matches.json`); console.log("cache-control", r.headers.get("cache-control"), "last-modified", r.headers.get("last-modified"));
  const j = await r.json(); console.log("generado", j.updated || j.generated || Object.keys(j).join());
  for (const m of j.matches.filter((x) => x.start >= "2026-11-10")) {
    let has = "no"; try { const d = await fetch(`${base}/data/match/${m.id}.json`); has = d.ok ? "sí" : d.status; } catch (e) { has = "err"; }
    console.log(m.start, m.home.name, m.home.score, "-", m.away.score, m.away.name, "state", m.state, "detail", m.detail, "json", has, "id", m.id);
  }
})();
