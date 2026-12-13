// Run the actual embedded script against a minimal in-memory DOM. No npm install.
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const page = fs.readFileSync(path.join(__dirname,"../docs/demo_interactive.html"), "utf8");
const nodes = new Map();
function parse(html) {
  for (const tag of html.matchAll(/<[^>]+\bid="([^"]+)"[^>]*>/g)) {
    const id = tag[1];
    assert.ok(!nodes.has(id), "duplicate id "+id);
    nodes.set(id, {
      value:tag[0].match(/value="([^"]+)"/)?.[1], checked:false,
      addEventListener(event,handler){this[event] = handler;},
      set innerHTML(value){this.html=value; parse(value);}
    });
  }
}
parse(page.split("<script>")[0]);
function el(id) { assert.ok(nodes.has(id), id); return nodes.get(id); }
const context = vm.createContext({document:{getElementById:el}});
vm.runInContext(page.split("<script>")[1].split("</script>")[0],context);
const read = code => vm.runInContext(code,context);
const inputs = read("inputs");
const paper = JSON.parse(fs.readFileSync(path.join(__dirname,
    "../examples/literature_cases/chavanne.json"), "utf8")).eq2;
assert.equal(inputs.length,6);
assert.equal(el("lifetime").textContent, "455.30");
assert.equal(el("power").textContent,"1.0067");
assert.equal(el("score").textContent,"0 / 9");
assert.equal(el("bars").html.match(/role="listitem"/g).length,6);
assert.ok(el("bars").html.indexOf("电池能量") < el("bars").html.indexOf("每小时采样"));
assert.ok(el("bars").html.includes("−91.06") && el("bars").html.includes("+92.07"));
for (const [key,,,base,min,max] of inputs) {
  assert.equal(base, paper[key]);
  for (const limit of [min,max]) {
    el(key).value = limit;
    el("sliders").input();
    const p = {...paper,[key]:limit};
    const power = p.sleep_mw + p.self_mw +
      (p.measure_mj+p.tx_mw*p.tx_s+p.rx_mj+p.run_mj)/(3600/p.points_h);
    assert.equal(el("lifetime").textContent,(p.energy_wh*1000/24/power).toFixed(2));
    assert.ok(!/NaN|Infinity/.test(el("bars").html));
    assert.ok(el("scenario").textContent.includes("自定义"));
    el("reset").click();
    assert.equal(el("lifetime").textContent,"455.30");
  }
}
el("points_h").value = 30;
el("sliders").input();
assert.ok(el("insight").textContent.includes("每小时采样"));
for (let i=1;i<=9;i++) {
  el("C"+i).checked = true;
  el("checks").change();
  assert.equal(el("score").textContent,i+" / 9");
}
assert.ok(el("review").textContent.includes("audit-batch"));
el("clear").click();
assert.equal(el("progress").value,0);
assert.ok(el("review").textContent.includes("C9"));
assert.equal(el("points_h").value,30);
console.log("OK: paper baseline, 12 slider limits, live ranking, reset, 9 checks and clear");
