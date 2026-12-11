/* Transport and stale-response safeguards; no GA simulation in these tests. */
const test = require('node:test');
const assert = require('node:assert/strict');
const {ApiError, createClient, createRequestGate} = require('../web/api.js');

const valid = () => ({status:'FEASIBLE', input:{seed:0}, profile:{activities:[]}, plan:{allocationHours:[],hafi:1,energy:0,cost:0}, provenance:{engineSha256:'abc'}, comparison:null});
const json = (body, status = 200) => new Response(JSON.stringify(body), {status, headers:{'Content-Type':'application/json'}});

test('plan POST sends JSON to the same-origin endpoint and returns computed data', async () => {
  const client = createClient({fetchImpl:async (url, options) => {
    assert.equal(url, '/api/plan');
    assert.equal(options.method, 'POST');
    assert.equal(options.headers['Content-Type'], 'application/json');
    assert.deepEqual(JSON.parse(options.body), {budget:310.46,seed:0});
    return json(valid());
  }});
  assert.equal((await client.plan({budget:310.46,seed:0})).status,'FEASIBLE');
});

test('recalculation uses its own endpoint without changing incurred cost', async () => {
  const payload={incurred:402.44,rate:14.4,previousAllocationHours:[4.5,6,5,3]};
  const client=createClient({fetchImpl:async(url,options)=>{assert.equal(url,'/api/recalculate');assert.deepEqual(JSON.parse(options.body),payload);return json(valid());}});
  await client.recalculate(payload);
});

test('structured server field errors are preserved', async () => {
  const fields=[{field:'rate',message:'Must be greater than zero.'}];
  const client=createClient({fetchImpl:async()=>json({error:{code:'INVALID_INPUT',message:'Please correct the inputs.',fields}},422)});
  await assert.rejects(client.plan({rate:0}),e=>e instanceof ApiError&&e.status===422&&e.fields[0].field==='rate');
});

test('an analytical shortfall is a successful model response, not a network failure', async () => {
  const result=valid();result.status='ESSENTIAL_SHORTFALL';result.plan={allocationHours:null,hafi:null,energy:null,cost:null,shortfall:30.132};
  const client=createClient({fetchImpl:async()=>json(result)});
  assert.equal((await client.plan({})).plan.shortfall,30.132);
});

test('HTML from a static server cannot masquerade as a live plan', async () => {
  const client=createClient({fetchImpl:async()=>new Response('<html>Not found</html>',{status:404})});
  await assert.rejects(client.plan({}),e=>e.code==='INVALID_RESPONSE');
});

test('an incomplete success response is rejected before rendering', async () => {
  const client=createClient({fetchImpl:async()=>json({status:'FEASIBLE'})});
  await assert.rejects(client.plan({}),e=>e.code==='INVALID_RESPONSE');
});

test('a network failure reports a recoverable connection problem', async () => {
  const client=createClient({fetchImpl:async()=>{throw new TypeError('network disconnected');}});
  await assert.rejects(client.plan({}),e=>e.code==='NETWORK_ERROR');
});

test('timeouts end loading requests', async () => {
  const client=createClient({timeoutMs:5,fetchImpl:async(_url,{signal})=>new Promise((_resolve,reject)=>signal.addEventListener('abort',()=>reject(new Error('abort'))))});
  await assert.rejects(client.plan({}),e=>e.code==='TIMEOUT');
});

test('new requests and input changes invalidate older results even if a server finishes late', () => {
  const gate=createRequestGate();const first=gate.begin();const second=gate.begin();
  assert.equal(first.isCurrent(),false);assert.equal(first.signal.aborted,true);assert.equal(second.isCurrent(),true);
  gate.invalidate();assert.equal(second.isCurrent(),false);assert.equal(second.signal.aborted,true);
});

test('health rejects an unrelated server', async () => {
  const client=createClient({fetchImpl:async()=>json({status:'ok'})});
  await assert.rejects(client.health(),e=>e.code==='INVALID_RESPONSE');
});
