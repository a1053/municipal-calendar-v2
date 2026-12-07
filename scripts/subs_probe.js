const base = process.argv[2];
(async () => {
  try {
    const l = await (await fetch(`${base}/data/liguilla.json`)).json();
    console.log("LIG:" + JSON.stringify({updated: l.updated, stale: l.stale, series: (l.series || []).map(s => [s.stage, s.a, s.b, s.agg, s.legs.map(x => [x.n, x.state, x.hg, x.ag])]), matchups: l.matchups}));
  } catch (e) { console.log("LIG ERR " + e); }
  try {
    const m = await (await fetch(`${base}/data/meta.json`)).json();
    console.log("META:" + JSON.stringify(m));
  } catch (e) { console.log("META ERR " + e); }
  try {
    const r = await fetch("https://site.api.espn.com/apis/site/v2/sports/soccer/gua.1/scoreboard?dates=2026&limit=500", {headers: {"User-Agent": "Mozilla/5.0"}});
    const o = await r.json();
    const cnt = {};
    o.events.forEach(e => { const k = (e.season || {}).slug; cnt[k] = (cnt[k] || 0) + 1; });
    console.log("SLUGS:" + JSON.stringify(cnt));
    o.events.filter(e => e.date >= "2026-12-01").forEach(e => { const c = e.competitions[0]; console.log("EVT " + e.date + " " + (e.season || {}).slug + " " + c.competitors.map(x => x.homeAway + ":" + x.team.displayName + "=" + x.score).join(" ") + " " + c.status.type.state + " " + JSON.stringify(c.notes) + " leg=" + JSON.stringify(c.leg)); });
  } catch (e) { console.log("ESPN ERR " + e); }
})();
