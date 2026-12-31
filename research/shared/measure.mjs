// Both modules see the same visible integer rows. The host applies source coverage.
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { strict as assert } from 'node:assert';
const dir = process.argv[2];
const now = process.hrtime.bigint;
const t0 = now();
const wasm = new WebAssembly.Module(readFileSync(dir + '/pair.wasm'));
assert.deepEqual(WebAssembly.Module.imports(wasm), []);
const moon = new WebAssembly.Instance(wasm).exports;
const t1 = now();
const bend = (await import(pathToFileURL(dir + '/pair.mjs'))).default;
const t2 = now();
const metrics = {init_ns: {moon: Number(t1-t0), bend: Number(t2-t1)}, jobs: []};

// Verify that another instance has its own buffers and that stale slots
// cannot become results after a shorter request. A trap is not a v1 error.
const isolated = new WebAssembly.Instance(wasm).exports;
moon.put(0, 1);
assert.equal(moon.walk(1,0,0,2,1,1), 0);
assert.equal(moon.read(0), 1);
assert.equal(isolated.walk(1,0,0,2,1,1), 0);
assert.equal(isolated.read(0), 0);
assert.throws(() => isolated.put(7168, 0), WebAssembly.RuntimeError);
assert.equal(isolated.walk(0,0,0,2,7,1), 0);
assert.equal(isolated.read(0), 7);
assert.equal(isolated.read(1), 0);
loadMoon([[0,1,0,0,5,0,5],[1,2,1,0,5,0,5]]);
assert.deepEqual(moonRun(2,2,2,2,5,1), [0,3,0,1]);
assert.deepEqual(moonRun(0,2,2,2,5,1), [0,5]);
assert.equal(moon.read(3), -1);
assert.equal(moon.read(-1), -1);
metrics.isolation = 'separate buffers, bound trap, empty reset, stale index rejected';

function loadMoon(rows) {
  for (let i=0; i<rows.length; i++)
    for (let j=0; j<7; j++) moon.put(7*i+j, rows[i][j]);
  return rows.length;
}
function loadBend(rows) {
  let tail = {$:'Nil'};
  for (let idx=rows.length-1; idx>=0; idx--) {
    const [src,dst,kind,vf,vt,kf,kt] = rows[idx];
    tail = {$:'Con', head:{$:'Edge',idx,src,dst,kind,vf,vt,kf,kt}, tail};
  }
  return tail;
}

function moonRun(n,v,k,depth,fuel,cap) {
  const code = moon.walk(n,v,k,depth,fuel,cap);
  const answer = [code, moon.read(0)];
  const len = 2*moon.read(1);
  assert(len >= 0 && len <= 2*cap);
  for (let i=0; i<len; i++) answer.push(moon.read(2+i));
  return answer;
}
function bendRun(rows,v,k,depth,fuel,cap) {
  const r = bend.walk(rows,v,k,depth,fuel,cap);
  const answer = [r.reason, r.fuel];
  let p = r.items;
  while (p.$ === 'Con') {
    answer.push(p.head.b, p.head.a);
    p = p.tail;
  }
  assert(p.$ === 'Nil' && answer.length === 2+2*(cap-r.slots));
  return [r.reason, r.fuel, ...answer.slice(2).reverse()];
}

function trial(job, load, run, result, batch, record) {
  const {rows, head:[n,,v,a,b,depth,fuel,cap]} = job;
  const replies = [];
  const t = now();
  const input = load(rows);
  const u = now();
  for (let i=0; i<batch; i++) {
    replies.push(run(input,v,a,depth,fuel,cap), run(input,v,b,depth,fuel,cap));
  }
  const w = now();
  for (let i=0; i<replies.length; i++) {
    const out = replies[i];
    assert(out[0] >= 0 && out[0] <= 3 && out[1] >= 0 && out[1] <= fuel && n === rows.length);
    assert.deepEqual(out, job.expected[i%2]);
  }
  if (record) {
    result.load.push(Number(u-t));
    result.walk.push(Number(w-u)/batch);
  }
}

for (const job of JSON.parse(readFileSync(0,'utf8'))) {
  const {name, head, rows} = job;
  const [n,, , , ,depth,fuel,cap] = head;
  // Private test format only, emitted by run.py after validation.
  assert(head.every(Number.isSafeInteger) && n===rows.length && n<=1024 &&
    rows.every(r=>r.length===7 && r.every(x=>Number.isSafeInteger(x) && x>=0 && x<=8192)) &&
    [1,2].includes(depth) && fuel>=1 && fuel<=1024 && cap>=1 && cap<=64);
  const batch = !name ? 1 : n<=8 ? 256 : name==='wide-max' ? 4 : n===1024 ? 16 : 32;
  const data = {name,batch,moon:{load:[],walk:[]},bend:{load:[],walk:[]}};
  const methods = [[loadMoon,moonRun,data.moon],[loadBend,bendRun,data.bend]];
  for (let i=0; i<(name ? 44 : 1); i++) {
    for (const [load,run,result] of methods) trial(job,load,run,result,batch,i>=12);
    methods.reverse();
  }
  if (name) metrics.jobs.push(data);
}
console.log(JSON.stringify(metrics));
