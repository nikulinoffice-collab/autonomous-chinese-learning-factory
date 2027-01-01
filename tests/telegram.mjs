import assert from 'node:assert/strict';
import test from 'node:test';
const root='../supabase/functions/telegram-bot/';
globalThis.Deno={env:{get:k=>({SUPABASE_URL:'https://mock.invalid',SUPABASE_SERVICE_ROLE_KEY:'test',TELEGRAM_BOT_TOKEN:'dummy'})[k]}};
const {identify}=await import(root+'auth.js');
const {view,week,commands}=await import(root+'menu.js');
const {deliver,unpack,videoMetadata,deliveryKey}=await import(root+'media.js');
const {flush,handle}=await import(root+'bot.js');
const state={verified:1,preview_queue:[],aura_reserved_today:0,stage:'verified',hours:[10,14,18],updated:new Date().toISOString(),history:[{day:'2026-12-18',record:{introduced:[],review:[],active:[]},sha:'hash'}],recent_calls:[],quota:[],events:[],manual:0,files:{'hash:lesson.mp4:geometry-v2':'cached'}};
const u={update_id:99,message:{from:{id:5},chat:{id:5,type:'private'},text:'/start'}};
test('Private numeric owner only',async()=>{
 assert.equal(await identify({owner:5},u),5);
 assert.equal(await identify({owner:4},u),undefined);
 assert.equal(await identify({},u),undefined);
 for(const type of ['group','supergroup','channel'])assert.equal(await identify({owner:5},{...u,message:{...u.message,chat:{id:5,type}}}),undefined);
 assert.equal(await identify({owner:5},{update_id:10,callback_query:{from:{id:1},message:u.message}}),undefined);
});
test('Menu paths and callback limits',()=>{
 for(const route of [...Object.keys(commands),'control','lesson:1','scripts:0']){
 const v=view(state,route);
 assert.ok(v.text.length>0&&v.text.length<4096);
 assert.ok(!v.text.includes('undefined'));
 for(const b of v.reply_markup.inline_keyboard.flat())assert.ok(Buffer.byteLength(b.callback_data)<65);
 }
 assert.match(week(state),/не завершена/);
});
test('Existing file_id avoids a second storage fetch',async()=>{
 let count=0;
 globalThis.fetch=async(url,o)=>{count++;assert.ok(url.endsWith('/sendVideo'));assert.equal(JSON.parse(o.body).video,'cached');return Response.json({ok:true,result:true})};
 await deliver(5,state,1,'lesson.mp4',null,'test');assert.equal(count,1);
});
test('Bad archive rejected',()=>assert.throws(()=>unpack(new Uint8Array(2))));
test('Duplicate command cannot send twice',async()=>{
 let calls=0;
 globalThis.fetch=async(url,o)=>{calls++;assert.ok(url.endsWith('mm_console'));return Response.json({duplicate:true})};
 await handle(5,u);assert.equal(calls,1);
});
test('Unavailable Telegram requeues delivery',async()=>{
 const log=[];
 globalThis.fetch=async(url,o)=>{
 if(url.endsWith('/sendVideo'))return Response.json({ok:false,error_code:429});
 const {p}=JSON.parse(o.body);log.push(p);
 return Response.json(log.length===1?{...state,event:{kind:'video',n:1,reserved:'ticket'}}:{});
 };
 await flush(5);
 assert.equal(log[1].reservation,'ticket');assert.equal(log[1].failure,'sendVideo 429');
});
test('Denied action before confirmation',async()=>{
 const calls=[];
 globalThis.fetch=async(url,o)=>{
 calls.push(JSON.parse(o.body));
 return Response.json(url.endsWith('mm_console')?{confirmation:'nonce'}:{ok:true,result:true});
 };
 await handle(5,{...u,message:{...u.message,text:'/pause'}});
 assert.equal(calls[0].p.cmd,'pause');assert.equal(calls[1].reply_markup.inline_keyboard[0][0].callback_data,'confirm:nonce');
});
test('Cycle boundaries keep the next scheduled release visible',()=>{
 for (const verified of [30,60,99,100]){
  const s={...state,verified,history:Array(verified).fill(state.history[0])};
  const text=view(s,'start').text;
  assert.ok(text.includes('Следующий урок · '+(verified+1)));
  assert.ok(text.includes('Ближайшее окно'));
  assert.ok(view(s,'lesson:'+verified).text.includes('Урок '+verified));
 }
});
test('Curriculum panels separate legacy, reviews and evidence', async()=>{
 const {panels}=await import(root+'course.js');
 for(const name of Object.keys(panels)){
  assert.ok(commands[name]);
  for(const history of [[],state.history]){
   const res=view({...state,history},name);
   assert.ok(res.text.length<3800 && !res.text.includes('undefined'));
   assert.equal(res.reply_markup.inline_keyboard.at(-1)[0].callback_data,'start');
  }
 }
 const history=[{record:{introduced:[['X','x','X']],active:[]}}, {record:{introduced:[],active:['X']}}];
 assert.match(view({...state,history},'reviews').text,/долга · 0/);
 assert.match(view({...state,history},'vocabulary').text,/повторено · 1/);
});
test('Capacity wait and rolling provider limits',()=>{
 const s={...state,stage:'failed/script/wait_capacity/review capacity',resources:{openrouter:{cap:12}},quota:[{name:'openrouter',calls:7,enabled:true}]};
 assert.match(view(s,'limits').text,/7\/12/);
 assert.match(view(s,'status').text,/автоматически/);
});
test('STEP 15.2 menu uses sanitized state and distinguishes approval',async()=>{
 const {factoryMenus}=await import(root+'production.js');
 const s={...state,production:{step:'waiting',sections:['words','dialog1'],buffer:2,scheduled:1,active:false,recent:[{role:'dialogs',code:'fields',model:'test'}]},stage:'failed/script/wait_capacity/review capacity'};
 for(const cmd of Object.keys(factoryMenus)){
   assert.ok(commands[cmd]); const result=view(s,cmd);
   assert.ok(!/undefined|null/.test(result.text));
   assert.ok(result.text.length<3800);
 }
 assert.match(view(s,'production').text,/◐ Диалоги/);
 assert.match(view(s,'draft').text,/утверждён · нет/);
 assert.match(view(s,'buffer').text,/выключена/);
});

test('HTTP 400 diagnostics show only classified causes',async()=>{
 const {productionReport}=await import(root+'production.js');
 const production={recent:[{role:'dialogs',model:'mock',code:'400_format',raw:'SECRET'},{role:'review',model:'mock',code:'400_bad_request'}]};
 const report=productionReport({...state,production},'repairs');
 assert.match(report,/Диалоги · mock · HTTP 400 · формат ответа JSON/);
 assert.match(report,/причина не распознана/);
 assert.doesNotMatch(report,/SECRET/);
});

test('Adaptive limits show increases and preserve legacy events',async()=>{
 const {productionReport}=await import(root+'production.js');
 const production={recent:[{role:'dialogs',code:'length',output_limit:1500,next_limit:2000},{role:'words',code:'valid'}]};
 for(const page of ['repairs','production','recovery']){
  const report=productionReport({...state,production},page);
  assert.match(report,/Ответ оборвался по длине · лимит 1500 → 2000 токенов/);
  assert.doesNotMatch(report,/undefined/);
 }
});
test('Step 16 shows gate, clips expired timestamps and protects token report',()=>{
 const s={...state,stage:'failed/script/wait_capacity/review capacity',production:{gate:{reason:'reserve_review',resume:'2000-01-01',cost:{dialog1:{calls:1,tokens:300,unknown:0}}},recent:[{role:'dialog1',reasoning_tokens:70,raw:'SECRET'}]}};
 for (const cmd of ['production','recovery','status']) {
    assert.match(view(s,cmd).text,/Резерв запросов/);
    assert.doesNotMatch(view(s,cmd).text,/2000|не ранее/);
 }
 assert.match(view(s,'tokens').text,/рассуждение 70/);
 assert.doesNotMatch(view(s,'tokens').text,/SECRET/);
});
test('16.1 separates release, full budget, check, rows and HTTP',()=>{
 const gate={policy:161,reason:'reserve_review',minimum:2,remaining:1,required:3,first_release:'2099-01-01T10:23:15Z',full_at:'2099-01-01T11:00:00Z',tick:'2099-01-01T10:25:00Z',
 rows:{dialog2:['LOCAL_VALID','NEEDS_REPAIR','EMPTY','LOCAL_VALID']},task_stats:[{task:'dialog2',model:'m',accepted:1,sent:2,limited:1,truncated:0,tokens:111,unknown:1}]};
 const s={...state,stage:'script/wait_capacity',production:{gate,recent:[{role:'dialog2',model:'m',http_status:429,code:'quota',preserved_rows:2}]}};
 const p=view(s,'production').text;
 for(const t of ['13:23:15','14:00:00','13:25:00','🟡 🔧 ▫️ 🟡','HTTP 429','сохранено 2/4'])assert.ok(p.includes(t),t);
 assert.match(view(s,'models').text,/принято 1\/2/);
});
test('16.2 separates OpenRouter free counter and 429 cause',()=>{
 const s={...state,production:{recent:[{role:'dialog2',model:'m',code:'quota',provider:'openrouter',http_status:429,limit_source:'upstream_provider_shared_pool',preflight_remaining:44,preflight_limit:50}]}};
 assert.match(view(s,'budget').text,/44\/50 у провайдера/);
 assert.match(view(s,'repairs').text,/общий пул поставщика/);
});
test('STEP 16.3 reports only measured performance and retained units',()=>{
 const s={...state,production:{gate:{units:{examples:[true,false],homework:true},local_fixes:['homework'],task_stats:[{provider:'groq',task:'grammar',measured:2,gained:2,useful:1,measured_tokens:300,gaps:0,model:'marker'}]}}};
 assert.match(view(s,'progress').text,/🟡 ▫️/);
 assert.match(view(s,'efficiency').text,/150 ток/);
 assert.match(view(s,'repairs').text,/Исправлено при переносе/);
 s.production.gate.task_stats[0].gaps=1;
 assert.doesNotMatch(view(s,'efficiency').text,/150 ток/);
});
test('OpenRouter resets at UTC midnight in both views, independent of rolling attempts',()=>{
 const s={...state,resources:{openrouter:{enabled:true,ready:true,used:7,cap:45,attempts:18,attempt_cap:60,available:38,reset_at:'2026-12-22T00:00:00Z'}},quota:[{name:'openrouter',calls:40,enabled:true}]};
 for(const cmd of ['limits','budget']){
  const text=view(s,cmd).text;
  assert.match(text,/03:00 МСК/);
  assert.match(text,/7\/45 учтено, остаток 38/);
  assert.doesNotMatch(text,/40\/45/);
 }
});
test('STEP 18 compact menu, details and usage coverage',async()=>{
 const {publicCommands}=await import(root+'menu.js');
 assert.deepEqual(Object.keys(publicCommands),'start status latest videos course budget youtube errors report settings shorts latest_short'.split(' '));
 const main=s=>view(s,'start').reply_markup.inline_keyboard.flat().map(b=>b.callback_data);
 assert.equal(main(state).length,8);
 assert.ok(main({...state,stage:'failed/render'}).includes('errors'));
 assert.equal(view(state,'course').text,view(state,'curriculum').text);
 assert.match(view({...state,usage18:{lesson:2,sent:4,measured:2,tokens:300,cut:150}},'budget').text,/2\/4 с данными · 300 ток/);
});
test('Timing, total and chapter changes in tenths of a second',()=>{
 const s={...state,timing18:{lesson:1,total:6000,lengths:[150,256,306,1135,707,607,706,607,607,507,256,156],delta:[0,6,6,-65,7,7,6,7,7,7,6,6]}};
 assert.match(view(s,'status').text,/10:00 · перераспределено 6.5 с/);
 assert.match(view(s,'production').text,/Словарь · 113.5 с \(-6.5\)/);
 const longer={lesson:1,total:6240,lengths:[101,164,233,1515,753,640,582,630,679,516,293,134],delta:[-49,-86,-67,315,53,40,-118,30,79,16,43,-16]};
 assert.match(view({...state,timing18:longer},'status').text,/Урок № 1 · 10:24(?! ·)/);
 assert.match(view({...state,timing18:longer},'production').text,/Раздел 4 · 151.5 с(?! \()/);
 assert.match(view({...state,timing18:{lesson:1,section:3,delta:65}},'recovery').text,/не хватает 6.5 с/);
});

function box(type,...payload){
 const body=Buffer.concat(payload), head=Buffer.alloc(8);
 head.writeUInt32BE(body.length+8);head.write(type,4,'ascii');return Buffer.concat([head,body]);
}
function mp4(width,height,version=0){
 const mvhd=Buffer.alloc(version===1?112:100);mvhd[0]=version;
 if(version===1){mvhd.writeUInt32BE(1000,20);mvhd.writeBigUInt64BE(781500n,24);}
 else{mvhd.writeUInt32BE(1000,12);mvhd.writeUInt32BE(781500,16);}
 const track=type=>{
   const tkhd=Buffer.alloc(84),hdlr=Buffer.alloc(24);
   hdlr.write(type,8,'ascii');if(type==='vide'){tkhd.writeUInt32BE(width*65536,76);tkhd.writeUInt32BE(height*65536,80);}
   return box('trak',box('tkhd',tkhd),box('mdia',box('hdlr',hdlr)));
 };
 return Buffer.concat([box('ftyp',Buffer.alloc(8)),box('moov',box('mvhd',mvhd),track('soun'),track('vide')),box('mdat',Buffer.alloc(16))]);
}
function storedZip(bytes){
 const name=Buffer.from('lesson.mp4'),head=Buffer.alloc(30),end=Buffer.alloc(4);
 head.writeUInt32LE(0x04034b50);head.writeUInt32LE(bytes.length,18);head.writeUInt16LE(name.length,26);
 end.writeUInt32LE(0x02014b50);return Buffer.concat([head,name,bytes,end]);
}
test('MP4 geometry comes from video track not audio or thumbnail; duration v0 and v1',()=>{
 assert.deepEqual(videoMetadata(mp4(1280,720)),{width:1280,height:720,duration:782});
 assert.deepEqual(videoMetadata(mp4(1920,1080,1)),{width:1920,height:1080,duration:782});
 assert.throws(()=>videoMetadata(new Uint8Array(8)));
 assert.throws(()=>videoMetadata(mp4(0,720)));
 assert.equal(deliveryKey({sha:'x'},'cover.png'),'x:cover.png');
});
test('Legacy square file_id is bypassed; upload carries geometry; only good response is cached',async()=>{
 const {createHash}=await import('node:crypto');
 const raw=storedZip(mp4(1280,720)),sha=createHash('sha256').update(raw).digest('hex');
 const s={history:[{sha,edition:'step20'}],files:{[sha+':lesson.mp4']:'old-square'}};
 for(const width of [720,1280]){
  const saved=[];let uploads=0;
  globalThis.fetch=async(url,o)=>{
   if(url.includes('/storage/v1/'))return new Response(raw);
   assert.ok(url.endsWith('/sendVideo'));uploads++;
   assert.ok(o.body instanceof FormData);assert.equal(o.body.get('width'),'1280');assert.equal(o.body.get('height'),'720');
   assert.equal(o.body.get('duration'),'782');assert.equal(o.body.get('supports_streaming'),'true');
   assert.equal(o.body.get('video').size,mp4(1280,720).length);
   return Response.json({ok:true,result:{video:{file_id:'new',width,height:720}}});
  };
  await deliver(5,s,1,'lesson.mp4',async(...args)=>saved.push(args),'test');
  assert.equal(uploads,1);
  assert.deepEqual(saved,width===1280?[['file',{key:sha+':lesson.mp4:geometry-v2',file:'new'}]]:[]);
 }
});

test('Growth report exposes observed data and tolerates missing analytics',async()=>{
 const {growthDigest,panel}=await import(root+'bot.js');
 const p={mode:'scheduled',count:1,queue:1,report:{stats:{viewCount:'0',subscriberCount:'0'}},growth22:{enabled:true,reach_status:'waiting',samples:[{n:1,milestone:24,payload:{counts:{viewCount:0},diagnosis:'reach_unavailable'}}],reach:[]}};
 assert.match(growthDigest(p),/просмотры 0/);
 assert.match(growthDigest(p),/reach_unavailable/);
 assert.match(panel(p,'analytics',state),/это не ноль/);
 assert.match(panel(p,'retention',state),/Нет данных ≠ ноль/);
});

test('Shorts panel shows actual state and no invented views',async()=>{
 const {panel}=await import(root+'bot.js');
 const p={mode:'scheduled',count:1,queue:1,short22:{enabled:true,published:0,items:[{n:1,state:'scheduled',format:'dialogue',duration:25}],metrics:[]}};
 const result=panel(p,'shorts',state);
 assert.match(result,/Урок № 1 · scheduled · dialogue · 25 с/);
 assert.match(result,/0 дополнительных запросов/);
});
