import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,readFile,writeFile,mkdir,rm,access} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join,resolve} from 'node:path';
import {pathToFileURL} from 'node:url';
import {spawn} from 'node:child_process';
import {antigravityWork,auditedCall,withGeminiLock,writeAudit} from '../antigravity_mcp.mjs';

async function fixture(fn) {
  const dir=await mkdtemp(join(tmpdir(),'mcp-work-'));
  try {await fn(dir);} finally {await rm(dir,{recursive:true,force:true});}
}
test('work reads UTF-8 on disk, backs up, writes atomically, audits and returns <=10 lines with ID', async()=>fixture(async dir=>{
  const file=join(dir,'demo.py'); await writeFile(file,'print("antes ñ")\n');
  const backupRoot=join(dir,'logs','work_backups');
  let sent,timeout;
  const mock=async(path,body,ms)=>{
    sent=JSON.parse(body.prompt.slice(body.prompt.indexOf('\n')+1));timeout=ms;
    assert.equal(path,'/ask'); assert.equal(body.model,'mock-model');
    assert.equal(body.attempt_timeout_sec,90); assert.equal(body.total_timeout_sec,220);
    return {account_number:2,model:'mock-model',response:JSON.stringify({resumen:'Cambio mock',archivos:[{ruta:'demo.py',contenido:'print("después ñ")\n'}]})};
  };
  const audit=join(dir,'logs','mcp_calls.log');
  const result=await auditedCall('antigravity_work', id=>antigravityWork({tarea:'Actualizar',archivos:['demo.py'],directorio_base:dir,modelo:'mock-model'},id,{request:mock,backupRoot}),entry=>writeAudit(entry,audit));
  assert.equal(timeout,240000);
  assert.equal(sent.archivos[0].contenido,'print("antes ñ")\n');
  assert.equal(await readFile(file,'utf8'),'print("después ñ")\n');
  const lines=result.content.map(c=>c.text).join('\n').split('\n');
  assert.ok(lines.length<=10);assert.match(lines.at(-1),/^\[MCP_CALL_ID: AG-\d{6}-[A-F0-9]{4}\]$/);
  assert.ok(!result.content[0].text.includes('print('));
  const backup=lines.find(s=>s.startsWith('respaldo=')).slice(9);
  assert.equal(await readFile(join(backup,'00_demo.py'),'utf8'),'print("antes ñ")\n');
  assert.equal((await readFile(file)).subarray(0,3).equals(Buffer.from([239,187,191])),false);
  assert.match(await readFile(audit,'utf8'),/herramienta=antigravity_work .*estado=OK .*proyecto=.+ cuenta=2/);
}));
test('work preview leaves files unchanged',async()=>fixture(async dir=>{
  const file=join(dir,'a.txt');await writeFile(file,'old');
  const result=await antigravityWork({tarea:'mock',archivos:['a.txt'],directorio_base:dir,aplicar_cambios:false},'AG-000000-AAAA',{request:async()=>({response:JSON.stringify({resumen:'preview',archivos:[{ruta:'a.txt',contenido:'new'}]})})});
  assert.equal(await readFile(file,'utf8'),'old');assert.match(result.content[0].text,/estado=VISTA_PREVIA/);
}));
test('work rejects traversal, credentials, excessive files and malformed JSON',async()=>fixture(async dir=>{
  const noRequest=async()=>{throw new Error('MUST NOT SEND');};
  for (const name of ['../outside.txt','.env','auth.json','id_ed25519']) {
    await assert.rejects(antigravityWork({tarea:'mock',archivos:[name],directorio_base:dir},'AG-000000-AAAA',{request:noRequest}));
  }
  await assert.rejects(antigravityWork({tarea:'mock',archivos:Array(31).fill('a'),directorio_base:dir},'AG-000000-AAAA',{request:noRequest}),/30/);
  await assert.rejects(antigravityWork({tarea:'mock',archivos:[],directorio_base:dir},'AG-000000-AAAA',{request:async()=>({response:'```json\n{}\n```'})}),/JSON estricto/);
}));
test('work validates all output paths before any write',async()=>fixture(async dir=>{
  const file=join(dir,'a.txt');await writeFile(file,'old');
  await assert.rejects(antigravityWork({tarea:'mock',archivos:['a.txt'],directorio_base:dir},'AG-000000-AAAA',{request:async()=>({response:JSON.stringify({resumen:'mock',archivos:[{ruta:'a.txt',contenido:'new'},{ruta:'../outside.txt',contenido:'bad'}]})})}),/fuera/);
  assert.equal(await readFile(file,'utf8'),'old');
}));
test('work detects edits made while inference was running',async()=>fixture(async dir=>{
  const file=join(dir,'a.txt');await writeFile(file,'old');
  await assert.rejects(antigravityWork({tarea:'mock',archivos:['a.txt'],directorio_base:dir},'AG-000000-AAAA',{request:async()=>{await writeFile(file,'user edit');return {response:JSON.stringify({resumen:'mock',archivos:[{ruta:'a.txt',contenido:'new'}]})};}}),/cambió durante la inferencia/);
  assert.equal(await readFile(file,'utf8'),'user edit');
}));

test('audit ERROR includes reason and redacts credentials and email',async()=>fixture(async dir=>{
  const file=join(dir,'audit.log');
  await auditedCall('antigravity_work',async()=>{throw new Error('HTTP 429 token=PRIVATE_VALUE user@example.org\nretry');},entry=>writeAudit(entry,file));
  const text=await readFile(file,'utf8');
  assert.match(text,/estado=ERROR .*proyecto=.+ cuenta=no_aplica error=HTTP 429/);
  assert.ok(!text.includes('PRIVATE_VALUE'));assert.ok(!text.includes('user@example.org'));
  assert.equal(text.trim().split('\n').length,1);
}));

const moduleURL=pathToFileURL(resolve('antigravity_mcp.mjs')).href;
function childLock(file,id,hold) {
  const code=`import {withGeminiLock} from ${JSON.stringify(moduleURL)}; await withGeminiLock(process.argv[2],async()=>{console.log('ENTER '+Date.now());await new Promise(r=>setTimeout(r,Number(process.argv[3])));console.log('EXIT '+Date.now());},{file:process.argv[1],pollMs:100});`;
  const child=spawn(process.execPath,['--input-type=module','-e',code,file,id,String(hold)],{windowsHide:true});
  let out='',err='';let enterResolve;
  const entered=new Promise(r=>{enterResolve=r;});
  child.stdout.on('data',data=>{out+=data; if(out.includes('ENTER '))enterResolve();});
  child.stderr.on('data',data=>{err+=data;});
  const finished=new Promise((res,rej)=>{child.on('error',rej);child.on('close',code=>code===0?res(out):rej(new Error(err||`exit ${code}`)));});
  return {entered,finished};
}
test('two actual Node processes serialize through wx lock, waiting more than 300 ms',async()=>fixture(async dir=>{
  const file=join(dir,'gemini_cdp.lock');
  const first=childLock(file,'GEM-000000-0001',1800);
  await Promise.race([first.entered,first.finished.then(()=>{throw new Error('missing ENTER');})]);
  const second=childLock(file,'GEM-000000-0002',50);
  const [a,b]=await Promise.all([first.finished,second.finished]);
  const start=Number(a.match(/ENTER (\d+)/)[1]);const end=Number(a.match(/EXIT (\d+)/)[1]);
  const next=Number(b.match(/ENTER (\d+)/)[1]);
  assert.ok(next>=end);assert.ok(next-start>=1800);
  await assert.rejects(access(file),{code:'ENOENT'});
}));
test('orphan and older-than-210s locks are recovered; finally releases after error',async()=>fixture(async dir=>{
  const file=join(dir,'gemini_cdp.lock');
  for(const previous of [{pid:2147483647,createdAt:new Date().toISOString()},{pid:process.pid,createdAt:new Date(Date.now()-211000).toISOString()}]) {
    await writeFile(file,JSON.stringify({...previous,callId:'old',proyecto:'mock'}));
    await assert.rejects(withGeminiLock('GEM-000000-AAAA',async()=>{throw new Error('mock failure');},{file,pollMs:10}),/mock failure/);
    await assert.rejects(access(file),{code:'ENOENT'});
  }
}));
test('live lock obeys bounded wait and does not delete current owner',async()=>fixture(async dir=>{
  const file=join(dir,'gemini_cdp.lock');
  const owner=JSON.stringify({pid:process.pid,createdAt:new Date().toISOString(),callId:'owner'});await writeFile(file,owner);
  await assert.rejects(withGeminiLock('other',async()=>{}, {file,waitMs:30,pollMs:5}),/Timeout/);
  assert.equal(await readFile(file,'utf8'),owner);
}));
