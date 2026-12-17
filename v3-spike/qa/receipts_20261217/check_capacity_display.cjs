// Exercise the exact GAMMA functions without network access or browser mocks.
const fs = require("node:fs");
const vm = require("node:vm");
const check = require("node:assert/strict");
const html = fs.readFileSync("../../vertical/operator.html", "utf8");
const ctx = {};
const start = html.indexOf("function capacityMicros(");
const end = html.indexOf("function renderCapacityTimeline(", start);
check.ok(start >= 0 && end > start);
vm.runInNewContext(html.slice(start, end), ctx, {timeout: 1000});
const seconds = ctx.capacitySeconds;
const t = "2026-12-17T00:00:00";
for (const [frac, expected] of [["004999","0,00"],["005000","0,01"],["995000","1,00"],["9","0,90"]])
    check.equal(seconds(t+"Z", t+"."+frac+"Z"), expected);
check.equal(seconds(t+"Z","2026-12-17T01:00:00.005+01:00"),"0,01");
for (const at of [t,t+".1234567Z",t+".000001Z","invalid"])
    check.throws(()=>seconds(t+".000002Z",at));
const results = JSON.parse(fs.readFileSync("kpi.json","utf8"));
for (const row of results.measurements)
    check.equal(seconds(row.fault,row.after),row.display);
console.log("GAMMA timing: 3 measured pairs, 5 boundaries, 4 refusals");
