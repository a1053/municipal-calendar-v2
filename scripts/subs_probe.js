const base = process.argv[2];
(async () => {
  const s = await (await fetch(`${base}/data/standings.json`)).json();
  console.log("JSON:" + JSON.stringify(s));
  const m = await (await fetch(`${base}/data/meta.json`)).json();
  console.log("META:" + JSON.stringify(m));
})();
