// The bot shows the next lesson the way the map plans it.
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {courseReport} from '../supabase/functions/telegram-bot/course.js';
const lesson=(step,skill,upcoming)=>({record:{introduced:step?[]:[['你好','nǐ hǎo','hello']],active:['你好'],turns:20,topic:'How to Say Hello',
  course:{step,skill,level:1,kind:skill==='grammar'?'practice':'learn',goal:'stage-1/1/'+skill,domain:'personal life',grammar:'x',reviewed:true,tones:{},upcoming}}});
const next={level:1,week:1,domain:'personal life',lens:'essentials',form:'word order',kind:'practice',skill:'grammar'};
test('a grammar lesson has a name and shows its rule and goals',()=>{
  const text=courseReport([lesson(0,'listening',{...next,goals:['learn names','say goodbye'],rule:'A 是 B'})],'next');
  assert.match(text,/грамматика · learn names · say goodbye/);
  assert.match(text,/Правило · A 是 B/);
  assert.doesNotMatch(text,/undefined|essentials/);
});
test('after the map the old line stays',()=>{
  const text=courseReport([lesson(0,'listening',{...next,kind:'learn',skill:'reading'})],'next');
  assert.match(text,/чтение · personal life · essentials/);
  assert.match(text,/Фокус · word order/);
});
test('grammar lessons are counted',()=>{
  const text=courseReport([lesson(0,'listening',next),lesson(1,'grammar',next)],'progress');
  assert.match(text,/грамматика · 1/);
});
