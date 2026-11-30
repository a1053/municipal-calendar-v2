const base = process.argv[2];
(async () => {
  const s = await (await fetch(`${base}/data/standings.json`)).json();
  console.log("stale", s.stale, "grupos", s.groups.length);
  s.groups[0].rows.slice(0, 10).forEach((r) => console.log(r.pos, r.name, "pj", r.pj, "pts", r.pts, "dg", r.dg));
  const o = await (await fetch(`${base}/data/odds.json`)).json().catch(() => null);
  console.log("odds", o ? Object.keys(o).join(",") : "no");
})();
