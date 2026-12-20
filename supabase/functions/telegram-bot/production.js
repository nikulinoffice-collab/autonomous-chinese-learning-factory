export const factoryMenus={production:'Производство',draft:'Черновик',repairs:'Исправления',models:'Рейтинг моделей',budget:'Бюджет',buffer:'Резерв видео',recovery:'Восстановление'};
const names={words:'Лексика',scene:'Тема',dialogs:'Диалоги',grammar:'Грамматика',examples:'Примеры',homework:'Домашнее задание',review:'Рецензия'};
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
    quota:'Лимит запросов',http_401:'Ошибка авторизации',http_402:'Требуется баланс',
    http_403:'Доступ запрещён',http_502:'Ошибка шлюза',http_503:'Сервис недоступен',
    transport_or_schema:'Ошибка соединения или структуры ответа',incomplete:'Ответ не завершён',length:'Ответ оборвался по длине',
});
export function stateLabel(stage){
    if(stage.includes('wait_capacity'))return '⏳ Ожидание модели или квоты';
    if(stage.includes('script/fields_'))return 'Требуют исправления полей · '+stage.split('fields_')[1].split('/')[0];
    if(stage.startsWith('script/'))return names[stage.slice(7)] || 'Подготовка сценария';
    return ({script:'Сценарий',verified:'Архив проверен',yunxi:'Китайская озвучка',aura:'Английская озвучка',timing:'Хронометраж',render:'Монтаж',media_check:'Проверка видео',upload_pending:'Проверка архива'})[stage]||stage;
}
export function productionReport(s,key){
    const p=s.production||{}, events=p.recent||[], sections=p.sections||[], waiting=s.stage.includes('wait_capacity');
    const details=Object.keys(names).map(k=>{
        const done=sections.includes(k) || (k==='review' && (s.script_saved || p.step==='CP08' && events[0]?.code==='pass'));
        const partial=sections.includes('partial_'+k) || (k==='dialogs' && sections.some(x=>/^dialog[12]$/.test(x)));
        return (done?'✅ ':partial?'◐ ':'⏳ ')+names[k];
    });
    const budget=Object.entries(s.resources||{}).map(([k,r])=>k+' · '+(!r.enabled?'отключён':Math.max(0,r.cap-r.used)+' из '+r.cap+' осталось'+(!r.ready?' · ожидание':'')));
    const ledger=events.map(e=>{
        const current=e.output_limit, next=e.next_limit;
        const limit=Number.isInteger(current)?'лимит '+current+
            (Number.isInteger(next)&&next>current?' → '+next:'')+' токенов':'';
        return [names[e.role],e.model,reasons[e.code]||e.code,limit,e.issues?.join(', ')].filter(Boolean).join(' · ');
    });
    const resume=Date.parse(p.resume)>Date.now()?'Повтор возможен после '+new Date(p.resume).toLocaleTimeString('ru-RU',{timeZone:'Europe/Moscow',hour:'2-digit',minute:'2-digit'})+' МСК при наличии ресурсов.':'Проверка возможности повтора каждые 5 минут.';
    let lines;
    switch(key){
        case 'budget':lines=[...budget,'Aura · '+s.aura_reserved_today+'/3400 символов UTC','Внутренние лимиты за скользящие 24 часа.'];break;
        case 'buffer':lines=['В очереди · '+(p.buffer??0),'Из них запланировано · '+(p.scheduled??0),'Опубликовано · '+(p.published??0),'Минимум 2 · цель 3 · предел 5',p.active?'Автопубликация включена':'Автопубликация выключена',(p.buffer??0)<2?'⚠️ Резерв ниже минимума':'Резерв достаточен'];break;
        case 'models':lines=(p.scores||[]).map(x=>names[x.role]+' · '+x.model+' · '+x.rating+'/100 · попыток '+x.calls);break;
        case 'repairs':lines=ledger;break;
        case 'recovery':lines=[stateLabel(s.stage),s.paused?'Пауза по команде владельца':waiting?resume:'Следующий запуск по расписанию или при восстановлении задания.',ledger[0], 'Разделов с замечаниями · '+(p.issues||0)];break;
        default:lines=['Урок № '+(s.verified+1),stateLabel(s.stage),p.step?'Рабочий экземпляр сохранён':'Ожидание первого этапа', ...details,'Сценарий утверждён · '+(s.script_saved?'да':'нет'),'Попыток по разделам · '+(p.attempt||0), ledger[0], waiting&&!s.paused?resume:''];
    }
    return [factoryMenus[key],...(lines.length?lines:['Пока нет данных STEP 15.2'])].filter(Boolean).join('\n').slice(0,3750);
}
