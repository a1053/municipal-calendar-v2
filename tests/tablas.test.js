const assert = require("assert");
const T = require("../site/tablas.js");
const mk = (id, name, pj, pts, gf, gc, m) => ({ team_id: id, name, pj, g: 0, e: 0, p: 0, gf, gc, dg: gf - gc, pts, is_municipal: !!m });
const ap = [mk("1", "A", 22, 40, 30, 10), mk("2", "Muni", 22, 38, 25, 15, true), mk("3", "C", 22, 10, 10, 30)];
const cl = [mk("1", "A", 2, 1, 1, 3), mk("2", "Muni", 2, 6, 4, 0, true), mk("3", "C", 2, 3, 3, 3)];
assert.strictEqual(T.kind("Torneo Clausura"), "clausura");
assert.strictEqual(T.kind("Torneo Apertura"), "apertura");
assert.strictEqual(T.kind(""), null);
let r = T.consolidate(ap, cl, 1);
assert.deepStrictEqual(r.map((x) => x.name), ["Muni", "A", "C"]);
assert.strictEqual(r[0].pts, 44); assert.strictEqual(r[0].pj, 24); assert.strictEqual(r[0].dg, 14);
assert.ok(r[0].is_municipal);
assert.deepStrictEqual(r.map((x) => x.relegation), [false, false, true]);
// desempate: puntos iguales -> DG
r = T.consolidate([mk("1", "A", 1, 5, 3, 3), mk("2", "B", 1, 5, 4, 1)], []);
assert.strictEqual(r[0].name, "B");
// resolve: ESPN todavía muestra el Apertura
let s = T.resolve({ name: "Torneo Apertura", rows: ap }, { rows: ap });
assert.ok(s.apertura && !s.clausura && !s.clausuraStarted && s.acumulada.length === 3);
// Clausura sin partidos jugados no cuenta
s = T.resolve({ name: "Torneo Clausura", rows: ap.map((x) => ({ ...x, pj: 0, pts: 0 })) }, { rows: ap });
assert.ok(!s.clausura && s.acumulada[0].pts === 40);
// Clausura con partidos
s = T.resolve({ name: "Torneo Clausura", rows: cl }, { rows: ap });
assert.ok(s.clausura && s.acumulada[0].name === "Muni");
// sin archivo, Apertura en vivo
s = T.resolve({ name: "Torneo Apertura", rows: ap }, null);
assert.strictEqual(s.apertura, ap);
s = T.resolve(null, null);
assert.ok(!s.apertura && !s.acumulada);
// desempate completo: A y B empatados; B le ganó a A (enfrentamiento directo) aunque A tiene mejor DG
const tA = { ...mk("1", "A", 2, 4, 9, 1), dg: 8 }, tB = mk("2", "B", 2, 4, 3, 2);
let fr = T.consolidate([tA, tB], [], 0, [{ home: "2", away: "1", hg: 1, ag: 0 }, { home: "1", away: "2", hg: 1, ag: 1 }]);
assert.deepStrictEqual(fr.map((x) => x.name), ["B", "A"]);
assert.ok(!fr[0].tied);
// sin resultados: DG decide y se marca tied
fr = T.consolidate([tA, tB], [], 0);
assert.deepStrictEqual(fr.map((x) => x.name), ["A", "B"]); assert.ok(fr[0].tied);
// empate en h2h, DG y GF: gana quien anotó más de visitante
const x1 = mk("1", "X", 2, 4, 5, 5), x2 = mk("2", "Y", 2, 4, 5, 5);
fr = T.consolidate([x1, x2], [], 0, [{ home: "1", away: "2", hg: 1, ag: 1 }, { home: "2", away: "1", hg: 0, ag: 0 }, { home: "3", away: "1", hg: 0, ag: 2 }]);
assert.deepStrictEqual(fr.map((x) => x.name), ["X", "Y"]);
// orderByRules: tres empatados en puntos; ESPN los ordena por DG, el reglamento por enfrentamientos directos
{
  const e = (id, name, dg, gf) => ({ team_id: id, name, pts: 29, dg, gf, gc: gf - dg, pj: 22 });
  const rows3 = [e("C", "Coban", -2, 29), e("M", "Comu", -3, 29), e("Q", "Marq", -8, 20)];
  const res3 = [
    { t: "apertura", home: "Q", away: "C", hg: 2, ag: 1 }, { t: "apertura", home: "M", away: "Q", hg: 0, ag: 2 },
    { t: "apertura", home: "C", away: "M", hg: 2, ag: 2 }, { t: "apertura", home: "C", away: "Q", hg: 3, ag: 1 },
    { t: "apertura", home: "Q", away: "M", hg: 0, ag: 2 }, { t: "apertura", home: "M", away: "C", hg: 2, ag: 0 }];
  const o = T.orderByRules(rows3, res3);
  assert.deepStrictEqual(o.map((x) => x.name), ["Comu", "Marq", "Coban"]);
  assert.deepStrictEqual(o.map((x) => x.pos), [1, 2, 3]);
  assert.strictEqual(T.orderByRules(rows3, []), rows3);          // sin resultados no cambia nada
  const sel = T.resolve({ name: "Torneo Apertura", rows: rows3 }, { rows: rows3 }, res3);
  assert.deepStrictEqual(sel.apertura.map((x) => x.name), ["Comu", "Marq", "Coban"]);
}
console.log("tablas.test.js: OK");
