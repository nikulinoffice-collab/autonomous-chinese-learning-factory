import test from 'node:test';
import assert from 'node:assert/strict';
import {diagnostics} from '../supabase/functions/telegram-bot/production.js';
test('heartbeat, counters and expired retry',()=>{
 const now=Date.now(),w={done:4,total:18,mib:130,peak:301,pulse:new Date(now-100000).toISOString(),retry:new Date(now-10).toISOString()};
 const lines=diagnostics({worker17:w,busy:true,stage:'yunxi'},now).join(' ');
 assert.match(lines,/задержан/);
 assert.match(lines,/4\/18/);
 assert.match(lines,/301/);
 assert.doesNotMatch(lines,/Повтор/);
 assert.deepEqual(diagnostics({}),[]);
});
