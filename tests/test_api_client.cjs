/* Transport and stale-response safeguards; no GA simulation in these tests. */
const test = require('node:test');
const assert = require('node:assert/strict');
const {ApiError, createClient, createRequestGate} = require('../web/api.js');

const valid = () => ({status:'FEASIBLE', input:{seed:0}, profile:{activities:[]}, plan:{allocationHours:[],hafi:1,energy:0,cost:0}, provenance:{engineSha256:'abc'}, comparison:null});
const json = (body, status = 200) => new Response(JSON.stringify(body), {status, headers:{'Content-Type':'application/json'}});
const configuration = () => ({householdId:'H01',householdName:"Andre's household",budget:310.46,incurred:0,days:30,billingDays:30,rate:12,fixedEnergy:0.4,seed:0,activities:[{id:'cooling',name:'Cooling',device:'Fan',watts:50,minHours:4,targetHours:8,maxHours:12}]});
const savedHousehold = () => ({id:'home-1',name:"Andre's household",configuration:configuration(),version:1,createdAt:'2026-12-12T01:00:00Z',updatedAt:'2026-12-12T01:00:00Z'});
const householdSummary = () => ({id:'home-1',name:"Andre's household",version:1,createdAt:'2026-12-12T01:00:00Z',updatedAt:'2026-12-12T01:00:00Z',budget:310.46,rate:12,activityCount:1});
const recordMetadata = () => ({id:'record-1',kind:'plan',createdAt:'2026-12-12T01:00:00Z',savedHouseholdId:'home-1',householdName:"Andre's household",householdVersion:1,previousRecordId:null,resultSha256:'a'.repeat(64)});
const savedRecord = () => ({record:recordMetadata(),result:valid()});
const recordSummary = () => ({...recordMetadata(),status:'FEASIBLE',budget:310.46,cost:307.8,hafi:5/6,shortfall:0,incurred:0,days:30,rate:12,seed:0,activityCount:3});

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

test('household creation posts the entered name and configuration without changing them', async () => {
  const payload={name:"Andre's household",configuration:configuration()};
  const before=JSON.stringify(payload);
  const client=createClient({fetchImpl:async(url,options)=>{
    assert.equal(url,'/api/households');
    assert.equal(options.method,'POST');
    assert.equal(options.headers['Content-Type'],'application/json');
    assert.deepEqual(JSON.parse(options.body),payload);
    return json(savedHousehold(),201);
  }});
  const result=await client.saveHousehold(payload);
  assert.equal(result.version,1);
  assert.equal(result.configuration.budget,310.46);
  assert.equal(JSON.stringify(payload),before);
});

test('household loading is a GET and safely encodes an identifier as one path component', async () => {
  const client=createClient({fetchImpl:async(url,options)=>{
    assert.equal(url,'/api/households/home%2Fone%3Fx%3D1%26y%3D2');
    assert.equal(options.method,'GET');
    assert.equal(options.body,undefined);
    assert.equal(options.credentials,'same-origin');
    return json(savedHousehold());
  }});
  assert.equal((await client.getHousehold('home/one?x=1&y=2')).name,"Andre's household");
});

test('household update uses PUT and sends the version selected by the caller', async () => {
  const payload={name:'Updated home',configuration:configuration(),expectedVersion:1};
  const client=createClient({fetchImpl:async(url,options)=>{
    assert.equal(url,'/api/households/home-1');
    assert.equal(options.method,'PUT');
    assert.deepEqual(JSON.parse(options.body),payload);
    return json({...savedHousehold(),name:payload.name,version:2});
  }});
  assert.equal((await client.updateHousehold('home-1',payload)).version,2);
});

test('a stale household version remains an actionable 409 conflict', async () => {
  const client=createClient({fetchImpl:async()=>json({error:{code:'VERSION_CONFLICT',message:'Reopen the current saved household before updating.',fields:[]}},409)});
  await assert.rejects(client.updateHousehold('home-1',{expectedVersion:1}),error=>error instanceof ApiError&&error.status===409&&error.code==='VERSION_CONFLICT');
});

test('household listing preserves pagination information for additional pages', async () => {
  const client=createClient({fetchImpl:async(url,options)=>{
    assert.equal(url,'/api/households?limit=10&offset=20');
    assert.equal(options.method,'GET');
    return json({items:[householdSummary()],total:21,limit:10,offset:20});
  }});
  const result=await client.listHouseholds({limit:10,offset:20});
  assert.equal(result.total,21);
  assert.equal(result.offset,20);
  assert.equal(result.items[0].activityCount,1);
});

test('record filters cannot inject additional query parameters', async () => {
  const client=createClient({fetchImpl:async(url,options)=>{
    const parsed=new URL(url,'http://localhost:8000');
    assert.equal(parsed.pathname,'/api/records');
    assert.equal(parsed.searchParams.get('household_id'),'home & offset=999');
    assert.equal(parsed.searchParams.get('offset'),'0');
    assert.equal(parsed.searchParams.get('limit'),'50');
    assert.equal(options.method,'GET');
    return json({items:[recordSummary()],total:1,limit:50,offset:0});
  }});
  assert.equal((await client.listRecords({householdId:'home & offset=999'})).items[0].cost,307.8);
});

test('a stored record opens its snapshot and metadata without issuing a calculation request', async () => {
  let calls=0;
  const client=createClient({fetchImpl:async(url,options)=>{
    calls+=1;
    assert.equal(url,'/api/records/record-1');
    assert.equal(options.method,'GET');
    assert.equal(options.body,undefined);
    return json(savedRecord());
  }});
  const result=await client.getRecord('record-1');
  assert.equal(calls,1);
  assert.equal(result.record.householdVersion,1);
  assert.equal(result.result.plan.hafi,1);
});

test('saved analytical shortfalls remain valid history records', async () => {
  const record=savedRecord();
  record.result.status='ESSENTIAL_SHORTFALL';
  record.result.plan={allocationHours:null,hafi:null,energy:null,cost:null,shortfall:30.132};
  const client=createClient({fetchImpl:async()=>json(record)});
  assert.equal((await client.getRecord('record-1')).result.plan.shortfall,30.132);
});

test('incomplete household responses are rejected before a saved configuration opens', async () => {
  const malformed=[{id:'home-1'}, {...savedHousehold(),configuration:{budget:310.46}}, {...savedHousehold(),version:'1'}];
  for(const body of malformed){
    const client=createClient({fetchImpl:async()=>json(body)});
    await assert.rejects(client.getHousehold('home-1'),error=>error.code==='INVALID_RESPONSE');
  }
});

test('invalid list structure and incomplete records are rejected', async () => {
  const malformed=[{items:[{}],total:1,limit:50,offset:0},{items:[],total:'0',limit:50,offset:0},{items:[recordSummary()],total:1,limit:0,offset:0}];
  for(const body of malformed){
    const client=createClient({fetchImpl:async()=>json(body)});
    await assert.rejects(client.listRecords(),error=>error.code==='INVALID_RESPONSE');
  }
});

test('stored record validation rejects a missing fingerprint or an invalid calculation snapshot', async () => {
  const malformed=[{...savedRecord(),record:{...recordMetadata(),resultSha256:'invalid'}},{...savedRecord(),result:{status:'FEASIBLE'}},{...savedRecord(),result:{...valid(),plan:{allocationHours:[],hafi:'1',energy:0,cost:0}}}];
  for(const body of malformed){
    const client=createClient({fetchImpl:async()=>json(body)});
    await assert.rejects(client.getRecord('record-1'),error=>error.code==='INVALID_RESPONSE');
  }
});

test('record loading propagates cancellation when a newer view replaces the request', async () => {
  const controller=new AbortController();
  const client=createClient({fetchImpl:async(_url,{signal})=>new Promise((_resolve,reject)=>signal.addEventListener('abort',()=>reject(new Error('abort'))))});
  const pending=client.getRecord('record-1',{signal:controller.signal});
  controller.abort();
  await assert.rejects(pending,error=>error.code==='CANCELLED');
});

test('record export returns the original server text without changing floats, Unicode, or formatting', async () => {
  const original=`{\n  "status": "FEASIBLE", "input": {"rate": 12.0, "householdName": "Bahay ni André — ₱", "escaped": "\\u00f1"},\n  "profile": {"activities": []}, "plan": {"allocationHours": [], "hafi": 1.0, "energy": 0.0, "cost": 0.0},\n  "provenance": {"engineSha256": "abc"}, "comparison": null, "record": ${JSON.stringify(recordMetadata())}\n}\n`;
  let calls=0;
  const client=createClient({fetchImpl:async(url,options)=>{
    calls+=1;
    assert.equal(url,'/api/records/record%2Fone%3Fx%3D1%26y%3D2/export');
    assert.equal(options.method,'GET');
    assert.equal(options.body,undefined);
    assert.equal(options.headers.Accept,'application/json');
    assert.equal(options.credentials,'same-origin');
    return new Response(original,{status:200,headers:{'Content-Type':'application/json'}});
  }});
  const downloaded=await client.exportRecord('record/one?x=1&y=2');
  assert.equal(calls,1);
  assert.equal(typeof downloaded,'string');
  assert.equal(downloaded,original);
  assert.deepEqual(Buffer.from(downloaded,'utf8'),Buffer.from(original,'utf8'));
  assert.notEqual(JSON.stringify(JSON.parse(downloaded)),original);
});

test('record export rejects missing metadata and incomplete calculation snapshots', async () => {
  const malformed=[valid(),{...valid(),record:{...recordMetadata(),resultSha256:'invalid'}},{status:'FEASIBLE',record:recordMetadata()},savedRecord()];
  for(const body of malformed){
    const client=createClient({fetchImpl:async()=>json(body)});
    await assert.rejects(client.exportRecord('record-1'),error=>error.code==='INVALID_RESPONSE');
  }
});

test('record export rejects HTML instead of downloading a static-server error', async () => {
  const client=createClient({fetchImpl:async()=>new Response('<html>Not found</html>',{status:404})});
  await assert.rejects(client.exportRecord('record-1'),error=>error.code==='INVALID_RESPONSE'&&error.status===404);
});

test('record export preserves a structured missing-record error', async () => {
  const fields=[{field:'recordId',message:'This calculation record was not found.'}];
  const client=createClient({fetchImpl:async()=>json({error:{code:'NOT_FOUND',message:'This calculation record was not found.',fields}},404)});
  await assert.rejects(client.exportRecord('missing'),error=>error instanceof ApiError&&error.status===404&&error.code==='NOT_FOUND'&&error.fields[0].field==='recordId');
});

test('record export reports an HTTP failure without structured error details', async () => {
  const client=createClient({fetchImpl:async()=>json({},500)});
  await assert.rejects(client.exportRecord('record-1'),error=>error.code==='HTTP_ERROR'&&error.status===500);
});

test('record export honors the shared timeout', async () => {
  const client=createClient({timeoutMs:5,fetchImpl:async(_url,{signal})=>new Promise((_resolve,reject)=>signal.addEventListener('abort',()=>reject(new Error('abort'))))});
  await assert.rejects(client.exportRecord('record-1'),error=>error.code==='TIMEOUT');
});

test('record export propagates cancellation, including while reading its response body', async () => {
  for(const readingBody of [false,true]){
    const controller=new AbortController();
    const client=createClient({fetchImpl:async(_url,{signal})=>{
      if(!readingBody)return new Promise((_resolve,reject)=>signal.addEventListener('abort',()=>reject(new Error('abort'))));
      return new Response(new ReadableStream({start(stream){
        stream.enqueue(new TextEncoder().encode('{"status":'));
        signal.addEventListener('abort',()=>stream.error(new Error('abort')),{once:true});
      }}),{status:200,headers:{'Content-Type':'application/json'}});
    }});
    const pending=client.exportRecord('record-1',{signal:controller.signal});
    controller.abort();
    await assert.rejects(pending,error=>error.code==='CANCELLED');
  }
});
