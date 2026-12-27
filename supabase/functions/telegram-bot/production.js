export const factoryMenus={progress:'Прогресс',efficiency:'Эффективность',tokens:'Токены',production:'Производство',draft:'Черновик',repairs:'Исправления',models:'Рейтинг моделей',budget:'Бюджет',buffer:'Резерв видео',recovery:'Восстановление'};
const names={dialog1:'Диалог 1',dialog2:'Диалог 2',words:'Лексика',scene:'Тема',dialogs:'Диалоги',grammar:'Грамматика',examples:'Примеры',homework:'Домашнее задание',review:'Рецензия'};
const reasons={valid:'принято локально',pass:'одобрено',rejected:'нужны правки',identity:'повтор модели',provider:'API недоступен',fields:'ошибки в полях',schema:'ошибка формата'};
Object.assign(reasons,{
    '400_format':'HTTP 400 · формат ответа JSON · проверка JSON в фабрике сохранена',
    '400_reasoning':'HTTP 400 · параметр рассуждения модели',
    '400_limit':'HTTP 400 · параметр длины ответа',
    '400_output':'HTTP 400 · превышена длина ответа',
    '400_context':'HTTP 400 · превышено окно контекста',
    '400_token_budget':'HTTP 400 · ограничение токенов провайдера',
    '400_policy':'HTTP 400 · ограничение политики провайдера',
    '400_bad_request':'HTTP 400 · причина не распознана',
    local_quota:'Локальный запрет до отправки',quota:'Лимит запросов',http_401:'Ошибка авторизации',http_402:'Требуется баланс',
    http_403:'Доступ запрещён',http_502:'Ошибка шлюза',http_503:'Сервис недоступен',
    transport_or_schema:'Ошибка соединения или структуры ответа',incomplete:'Ответ не завершён',length:'Ответ оборвался по длине',
});
export function timingReport(s,full=false){
    const t=s.timing18;
    const labels=['Вступление','Диалог 1','Повторение','Словарь','Выражения','Грамматика','Аудирование','Диалог 2','Практика','Задание','Итоги','Домашняя работа'];
    if(!t)return [];
    const sec=v=>(v/10).toFixed(1);
    if(Number.isInteger(t.section) && labels[t.section] && Number.isInteger(t.delta)){
        return ['Урок № '+t.lesson+' · '+labels[t.section]+' · '+(t.delta>0?'не хватает ':'превышение ')+sec(Math.abs(t.delta))+' с'];
    }
    if(!(t.total>=4800&&t.total<=9000)||t.delta?.length!==12||t.lengths?.length!==12)return [];
    const moved=t.delta.reduce((n,x)=>n+Math.max(0,x),0);
    const lines=['Урок № '+t.lesson+' · '+Math.floor(t.total/600)+':'+String(Math.floor(t.total%600/10)).padStart(2,'0')+(t.total===6000?' · перераспределено '+sec(moved)+' с':'')];
    // Lessons of free length are laid out in another order, their chapters have only numbers here.
    if(full&&t.total!==6000)t.lengths.forEach((v,i)=>lines.push('Раздел '+(i+1)+' · '+sec(v)+' с'));
    else if(full)t.lengths.forEach((v,i)=>lines.push(labels[i]+' · '+sec(v)+' с ('+(t.delta[i]>0?'+':'')+sec(t.delta[i])+')'));
    return lines;
}
export function stateLabel(stage){
    if(stage.startsWith('failed/timing_limit/'))return 'Хронометраж · ожидается автоматический пересчёт';
    if(stage.startsWith('failed/timing_hold/'))return 'Хронометраж вне допустимых границ · сценарий сохранён';
    if(stage.includes('wait_capacity'))return '⏳ Ожидание модели или квоты';
    if(stage.includes('script/fields_'))return 'Требуют исправления полей · '+stage.split('fields_')[1].split('/')[0];
    if(stage.startsWith('script/'))return names[stage.slice(7)] || 'Подготовка сценария';
    return ({script:'Сценарий',verified:'Архив проверен',yunxi:'Китайская озвучка',aura:'Английская озвучка',timing:'Хронометраж',render:'Монтаж',media_check:'Проверка видео',upload_pending:'Проверка архива'})[stage]||stage;
}
export function gateLabel(s){
    const g=s.production?.gate;
    if(s.paused)return 'Пауза по команде владельца';
    if(!g)return 'Возможность повтора проверяется автоматически.';
    const labels={paused:'Пауза',busy:'Исполнитель занят',pending:'Сверка ZIP',preview:'Повтор превью',storage:'Недостаточно места для ZIP и превью',buffer_full:'Резерв заполнен',daily_done:'Суточная цель выполнена',aura:'Ожидание квоты озвучки',reserve_review:'Резерв запросов для завершения и рецензии',backoff:'Задержка после ошибки',interval:'Интервал между запусками',ready:'Допуск открыт'};
    const why={circles:'Модели не договорились о тексте, завтра будет новая попытка',rules:'Нет подходящего правила грамматики, завтра будут другие слова',assets:'Ресурсы графики',review_input:'Размер входа рецензии',run_budget:'Бюджет запуска',reserve_review:'Резерв рецензии',provider_preflight:'Проверка провайдера не подтвердила доступный бюджет',route_unavailable:'Нет подходящего маршрута',review_identity:'Нет независимого рецензента',capacity:'Лимит запуска'};
    const time=Date.parse(g.resume);
    const msg=[labels[g.reason]||'Проверка допуска'];
    if(!s.script_saved&&g.next==='review'&&Date.parse(g.reviewer_at)>Date.now())msg.push('Независимая модель не ранее '+new Date(g.reviewer_at).toLocaleString('ru-RU',{timeZone:'Europe/Moscow'})+' МСК');
    if(!s.script_saved&&g.last_wait && !s.busy && !s.paused)msg.push('Последняя причина · '+(why[g.last_wait]||g.last_wait));
    if(time>Date.now())msg.push('Проверка не ранее '+new Date(time).toLocaleString('ru-RU',{timeZone:'Europe/Moscow',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'})+' МСК');
    if(!s.script_saved&&g.policy===161 && !s.busy && !s.paused && ['reserve_review','interval','backoff','ready'].includes(g.reason)){
        msg.push('Внутренние запросы · '+g.remaining+' доступно, '+g.minimum+' для старта, '+g.required+' до завершения без повторов');
        for(const [key,label] of [['first_release','Ближайшее освобождение'],['full_at','Бюджет всех этапов'],['tick','Проверка по расписанию']]){
            const ts=Date.parse(g[key]);
            if(ts>Date.now())msg.push(label+' · '+new Date(ts).toLocaleString('ru-RU',{timeZone:'Europe/Moscow',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'})+' МСК');
        }
        if(g.reason==='ready')msg.push('Допуск не гарантирует ответ провайдера.');
    }
    return msg.join('\n');
}
export function routerBudget(r){
    const reset=new Date(r.reset_at).toLocaleString('ru-RU',{timeZone:'Europe/Moscow',day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'});
    return ['OpenRouter · '+r.used+'/'+r.cap+' учтено, остаток '+r.available+(r.ready?'':' · ожидание'),
        'Сброс в '+reset+' МСК (00:00 UTC)',
        'Попытки с начала суток UTC · '+r.attempts+'/'+r.attempt_cap,
        r.external_limit?'Последняя сверка · у провайдера осталось '+(r.external_limit-r.external_used)+'/'+r.external_limit+' · запас 5':'Остаток уточняется перед генерацией'].join('\n');
}
export function productionReport(s,key){
    const p=s.production||{}, events=p.recent||[], sections=p.sections||[], waiting=s.stage.includes('wait_capacity');
    const details=Object.keys(names).map(k=>{
        const done=sections.includes(k) || (k==='review' && (s.script_saved || p.step==='CP08' && events[0]?.code==='pass'));
        const partial=sections.includes('partial_'+k) || (k==='dialogs' && sections.some(x=>/^dialog[12]$/.test(x)));
        return (done?'✅ ':partial?'◐ ':'⏳ ')+names[k];
    });
    for(const [key,rows] of Object.entries(p.gate?.rows||{})){
        if(!Array.isArray(rows)||!['dialog1','dialog2'].includes(key)) continue;
        const icons={EMPTY:'▫️',LOCAL_VALID:'🟡',NEEDS_REPAIR:'🔧',CONTEXT_VALID:'🟢',APPROVED:'✅'};
        details.push(names[key]+' · '+rows.map(v=>icons[v]||'▫️').join(' '));
    }
    if(p.gate?.rows)details.push('🟡 Локальная проверка · 🔧 Правка · 🟢 Сцена проверена · ✅ Рецензия');
    const units=p.gate?.units||{};
    const local=(p.gate?.local_fixes||[]).map(k=>names[k]).filter(Boolean);
    const fixed=local.length?['Исправлено при переносе · '+local.join(', ')]:[];
    for(const [k,v] of Object.entries(units)){
        if(Array.isArray(v)) details.push(names[k]+' · '+v.map(ok=>ok?'🟡':'▫️').join(' '));
        else if(v&&!sections.includes(k))details.push('🟡 Сохранено локально · '+names[k]);
    }
    const stats=(p.gate?.task_stats||[]).filter(x=>x.measured);
    const efficiency=stats.map(x=>[
        names[x.task],x.provider,x.model,'полезных ответов '+x.useful+'/'+x.measured,
        'элементов '+x.gained,x.gained&&!x.gaps?Math.round(x.measured_tokens/x.gained)+' ток./элемент':'',
        x.gaps?'без данных о токенах '+x.gaps:''
    ].filter(Boolean).join(' · '));
    const budget=Object.entries(s.resources||{}).map(([k,r])=>k==='openrouter'&&r.enabled&&r.reset_at?routerBudget(r):k+' · '+(!r.enabled?'отключён':Math.max(0,r.cap-r.used)+' из '+r.cap+' осталось'+(!r.ready?' · ожидание':'')));
    const probe=events.find(e=>Number.isInteger(e.preflight_remaining));
    if(probe&&!s.resources?.openrouter?.reset_at)budget.push('OpenRouter перед последним измеренным запросом · '+probe.preflight_remaining+'/'+probe.preflight_limit+' у провайдера');
    const rateLabels={openrouter_free_tier_per_minute:'минутный лимит OpenRouter',openrouter_free_tier_per_day:'суточный лимит OpenRouter',upstream_provider_shared_pool:'общий пул поставщика',model:'лимит модели',unknown:'источник не указан'};
    const ledger=events.map(e=>{
        const current=e.output_limit, next=e.next_limit;
        const limit=Number.isInteger(current)?'лимит '+current+
            (Number.isInteger(next)&&next>current?' → '+next:'')+' токенов':'';
        return [names[e.role],e.provider,e.model,e.filtered_keys?'лишних ключей удалено '+e.filtered_keys:'',
        e.normalized_fields?.length?'нормализация · '+e.normalized_fields.map(k=>names[k]).join(', '):'',
        e.new_units?'новых элементов '+e.new_units:'',reasons[e.code]||e.code,limit,e.sent===false?'без отправки':'',e.http_status?'HTTP '+e.http_status:'',rateLabels[e.limit_source],e.reset_seconds?'ожидание по ответу '+e.reset_seconds+' с':'',e.scope==='model'?'модель':e.scope==='provider'?'провайдер':'',e.latency_ms?e.latency_ms+' мс':'',Number.isInteger(e.preserved_rows)?'сохранено '+e.preserved_rows+'/4':'',e.error_codes?.join(', '),e.issues?.join(', ')].filter(Boolean).join(' · ');
    });
    const resume=gateLabel(s);
    let lines;
    switch(key){
        case 'tokens':lines=[...efficiency,...Object.entries(p.gate?.cost||{}).map(([k,c])=>names[k]+' · '+c.tokens+' токенов, вызовов '+c.calls+', без данных '+c.unknown),...events.map(e=>[names[e.role],e.model,e.code,'вход '+(e.prompt_tokens??'—'),'выход '+(e.completion_tokens??'—'),'рассуждение '+(e.reasoning_tokens??'—'),'символов '+(e.chars??'—'),'строк '+(e.items??'—'),'лимит '+(e.output_limit??'—'),e.finish_reason,e.native_finish_reason].filter(Boolean).join(' · '))];break;
        case 'budget':lines=[...budget,'Aura (лимит фабрики) · '+s.aura_reserved_today+'/20000 символов UTC. Квота Cloudflare отдельная.','Groq, Z.AI и Cloudflare Text · скользящие 24 часа.'];break;
        case 'buffer':lines=['В очереди · '+(p.buffer??0),'Из них запланировано · '+(p.scheduled??0),'Опубликовано · '+(p.published??0),p.gate?.cap?'Предел · '+p.gate.cap:'Приватный архив ограничен объёмом', gateLabel(s),p.active?'Автопубликация включена':'Автопубликация выключена',(p.buffer??0)<2?'⚠️ Резерв ниже минимума':'Резерв достаточен'];break;
        case 'models':lines=p.gate?.task_stats?.length ? ['До 100 отправленных запросов · локальные результаты',...p.gate.task_stats.map(x=>(names[x.task]||x.task)+' · '+[x.provider,x.model,x.rating!=null?'рейтинг '+x.rating:''].filter(Boolean).join(' · ')+' · принято '+x.accepted+'/'+x.sent+' · лимит '+x.limited+' · обрыв '+x.truncated+' · токены '+(x.tokens??'—')+' · без данных '+x.unknown)] : (p.scores||[]).map(x=>names[x.role]+' · '+x.model+' · '+x.rating+'/100 · попыток '+x.calls);break;
        case 'efficiency':lines=efficiency.length?['STEP 16.3 · до 100 последних отправок',...efficiency]:['Пока нет измерений STEP 16.3'];break;
        case 'repairs':lines=[...fixed,...ledger];break;
        case 'recovery':lines=[resume,ledger[0], 'Разделов с замечаниями · '+(p.issues||0)];break;
        default:lines=['Урок № '+(s.verified+1),waiting?resume:stateLabel(s.stage),p.step?'Рабочий экземпляр сохранён':'Ожидание первого этапа', ...details,'Сценарий утверждён · '+(s.script_saved?'да':'нет'),'Попыток по разделам · '+(p.attempt||0), ledger[0], waiting?'':resume];
    }
    if(['production','recovery','progress'].includes(key))lines.unshift(...timingReport(s,key==='production'||key==='recovery'),...diagnostics(s));
    return [factoryMenus[key],...(lines.length?lines:['Пока нет данных STEP 15.2'])].filter(Boolean).join('\n').slice(0,3750);
}

export function diagnostics(s,now=Date.now()){
    const w=s.worker17;
    if(!w)return [];
    const lines=[];
    if(s.busy){
        const age=Math.max(0,Math.floor((now-Date.parse(w.pulse))/1000));
        lines.push(!Number.isFinite(age)?'Нет сигнала исполнителя':(age>=90?'⚠️ Сигнал задержан · ':'Связь с исполнителем · ')+age+' с назад');
        if(s.lease_until)lines.push('Аренда до '+new Date(s.lease_until).toLocaleTimeString('ru-RU',{timeZone:'Europe/Moscow'})+' МСК');
    }
    if(w.total>0 && ['yunxi','aura'].includes(s.stage))lines.push(stateLabel(s.stage)+' · '+w.done+'/'+w.total);
    if(w.cached!=null)lines.push('Сохранено аудиофрагментов · '+w.cached);
    if(w.mib!=null)lines.push('Память при последнем сигнале · '+w.mib+' МиБ, максимум по замерам '+w.peak+' МиБ');
    if(w.failures)lines.push('Сбоев без прогресса · '+w.failures);
    if(Date.parse(w.retry)>now)lines.push('Повтор не ранее '+new Date(w.retry).toLocaleString('ru-RU',{timeZone:'Europe/Moscow'})+' МСК');
    return lines;
}
