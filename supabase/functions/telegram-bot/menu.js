import {timingReport,factoryMenus,routerBudget,productionReport,stateLabel,gateLabel} from './production.js';
import {panels,courseReport} from './course.js';
export const commands = { ...factoryMenus,...panels, youtube:'YouTube', queue:'Очередь', published:'Опубликовано', storage:'Хранилище', analytics:'Аналитика', retention:'Удержание', shorts:'Shorts', latest_short:'Последний Short', pause_shorts:'Остановить Shorts', resume_shorts:'Возобновить Shorts', monetization:'Монетизация', pause_publish:'Остановить очередь YouTube', resume_publish:'Возобновить очередь YouTube', health:'Диагностика', providers:'Провайдеры', restore:'Архив по номеру', start: 'Главное меню', status: 'Состояние', videos: 'Видеотека', latest: 'Последний урок', scripts: 'Сценарии', agents: 'Модели и решения', limits: 'Лимиты', stats: 'Прогресс курса', errors: 'Сбои', pause: 'Приостановить', resume: 'Возобновить', retry: 'Повторить после сбоя', schedule: 'Расписание', settings: 'Настройки', notifications: 'Уведомления', report: 'Отчёт за неделю', help: 'Справка' };
export const publicCommands = Object.fromEntries(
    ['start','status','latest','videos','course','budget','youtube','errors','report','settings','shorts','latest_short']
    .map(k=>[k,k==='course'?'Курс':commands[k]])
);
const btn = (text, callback_data) => ({ text, callback_data });
const back = [btn('‹ Главное меню', 'start')];
const clock = t => new Date(t).toLocaleString('ru-RU', { timeZone: 'Europe/Moscow', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' });
const yes = x => x ? 'да' : 'нет';
const mb = x => (Number(x || 0) / 1e6).toFixed(1) + ' МБ';
export function stats(s) {
    const rows = s.history.map(x => x.record);
    const unique = k => new Set(rows.flatMap(r => r[k] || [])).size;
    const words = new Set(rows.flatMap(r => r.introduced.map(x => x[0])));
    const seen = new Set(rows.flatMap(r => r.review));
    return '📚 Программа · ' + s.verified + '\nВведено уникальных единиц · ' + words.size + '\nПовторено · ' + seen.size + '\nБез отдельного повторения · ' + [...words].filter(x => !seen.has(x)).length + '\nАктивно проверено · ' + unique('active') + '\nВ контексте · ' + unique('contextual') + '\nУчитываются показы, без оценки знаний зрителя.';
}
export function acceptance(s) {
    const days = s.trial || [];
    const count = days.filter(x => x.delivered && x.qa && x.runs > 0 && !x.interventions).length;
    return ['Приёмка · ' + count + '/7 полных дней', ...days.map(x => x.d + ' · ' + (x.n ? '№ ' + x.n : 'нет выпуска') + ' · ' + (x.delivered ? 'доставлено' : 'нет доставки') + ' · ошибок ' + x.failures),
        'Технические показатели не подтверждают произношение и счета провайдеров.'].join('\n');
}
export function week(s) {
    const events = (s.events || []).filter(e => Date.now() - Date.parse(e.created) < 7 * 86400000);
    const count = k => events.filter(e => e.kind === k).length;
    const released = events.filter(e => e.kind === 'video');
    const receipts = released.filter(e => e.sent).length;
    const dates = new Set(released.map(e => s.history[e.n - 1]?.day));
    const calls = s.recent_calls.filter(c => Date.now() - Date.parse(c.at) < 7 * 86400000);
    const measured = calls.filter(c => Number.isFinite(c.tokens?.total_tokens));
    const turns = released.map(e => s.history[e.n - 1]?.record);
    return ['📈 Последние 7 суток', 'Запуски · ' + count('run'), 'Выпуски · ' + dates.size + '/7 дней', 'Видео доставлены · ' + receipts, 'Сбои · ' + events.filter(e => e.kind.startsWith('failed/')).length, 'Ручные команды с подтверждением · ' + s.manual, 'Восстановлений · ' + count('recovered'), 'Модельные ответы 200 · ' + calls.filter(c => c.status === 200).length, 'Английские символы выпусков · ' + turns.reduce((a, x) => a + (x?.english_characters || 0), 0), 'Введено · ' + turns.reduce((a, x) => a + (x?.introduced?.length || 0), 0), 'Попытки ИИ · ' + calls.length, 'Токены · ' + measured.reduce((a, x) => a + x.tokens.total_tokens, 0) + ' (есть usage у ' + measured.length + '/' + calls.length + ')', 'Бюджет $0 · счета поставщиков не подключены', dates.size === 7 && receipts === 7 && !s.manual ? 'Серия собрана. Проверьте качество и расходы.' : 'Приёмка не завершена'].join('\n');
}
export function view(s, cmd) {
    const [action, arg] = (cmd==='course'?'curriculum':cmd).split(':');
    const n = Number(arg), now = Date.now();
    const times = s.hours.map(h => ((h + 3) % 24).toString().padStart(2, '0') + ':23').join(' · ');
    const next = Math.min(...s.hours.map(h => {
        let d = new Date();
        d.setUTCHours(h, 23, 0, 0);
        if (+d <= now)
            d.setUTCDate(d.getUTCDate() + 1);
        return +d;
    }));
    const state = s.paused ? '⏸ Пауза' : s.busy ? '🟡 В работе' : s.stage.includes('wait_capacity') ? '🟡 Ожидание ресурсов' : s.stage.startsWith('failed') ? '🔴 Проверить сбой' : '🟢 Ожидание';
    const top = ['🏭 Mandarin Minutes', state, 'Проверено · ' + s.verified, 'Следующий урок · ' + (s.verified + 1), s.paused ? '' : 'Ближайшее окно · ' + clock(next) + ' МСК'].filter(Boolean).join('\n');
    let rows = [], text = top;
    if (Object.hasOwn(factoryMenus,action)) {
        text=productionReport(s,action);
        if(action==='progress')text=(text+'\n'+courseReport(s.history,action)).slice(0,3950);
        const keys=action==='budget'?['tokens','models','efficiency','limits']:
            action==='production'?['progress','draft','repairs','recovery','buffer','health']:
            ['production','budget'];
        if(['budget','tokens','efficiency'].includes(action) && s.usage18?.sent){
            const u=s.usage18;
            text+='\n№ '+u.lesson+' · '+u.measured+'/'+u.sent+' с данными · '+u.tokens+' ток. Из них на оборванные ответы · '+u.cut;
        }
        for(let i=0;i<keys.length;i+=2) rows.push(keys.slice(i,i+2).map(k=>btn(commands[k],k)));
        rows.push([btn('↻ Обновить',action)]);
    } else if (Object.hasOwn(panels,action)) {
        text=courseReport(s.history,action);
        const keys=Object.keys(panels).filter(k=>k!==action);
        for(let i=0;i<keys.length;i+=2) rows.push(keys.slice(i,i+2).map(k=>btn(panels[k],k)));
    } else switch (action) {
        case 'start':
            rows = [[btn('🏭 Статус','status'),btn('▶ Последний урок','latest')],
                [btn('🎬 Видеотека','videos'),btn('📚 Курс','course')],
                [btn('💳 Бюджет','budget'),btn('📺 YouTube','youtube')],
                [btn('📈 Отчёт','report'),btn('⚙ Настройки','settings')]];
            if(s.stage.startsWith('failed')||s.worker17?.failures) rows.push([btn('⚠ Сбои','errors')]);
            break;
        case 'status':
            text += '\n'+[stateLabel(s.stage),gateLabel(s),...timingReport(s),
                s.stage.includes('wait_capacity')?'Проверка выполняется автоматически.':'',
                s.upload_pending?'ZIP ожидает сверки':'',
                s.busy && s.worker17?.total ? 'Озвучка · '+s.worker17.done+'/'+s.worker17.total:'',
                'Обновлено · '+clock(s.updated)+' МСК'].filter(Boolean).join('\n');
            rows = [[btn('Производство','production'),btn('Сбои','errors')],[btn('↻ Обновить','status')]];
            break;
        case 'videos':
        case 'scripts': {
            const page = Number(arg) || 0;
            text = action === 'scripts' ? '📝 Выберите сценарий' : '🎬 Выберите выпуск';
            const list = s.history.map((e, i) => btn('№ ' + (i + 1) + ' · ' + (e.record.topic || e.day), 'lesson:' + (i + 1))).reverse();
            rows = list.slice(page * 7, page * 7 + 7).map(b => [b]);
            if (page)
                rows.push([btn('← Назад', action + ':' + (page - 1))]);
            if (list.length > page * 7 + 7)
                rows.push([btn('Далее →', action + ':' + (page + 1))]);
            break;
        }
        case 'lesson':
            if (!s.history[n - 1])
                break;
            text = 'Урок ' + n + ' · ' + s.history[n - 1].day + '\nZIP проверен';
            rows = [[btn('▶ Смотреть', 'video:' + n), btn('📥 ZIP', 'zip:' + n)], [btn('📄 SRT', 'srt:' + n), btn('Обложка', 'cover:' + n)], [btn('📝 Материал', 'read:' + n), btn('Сценарий JSON', 'script:' + n)], [btn('Контроль качества', 'qa:' + n), btn('‹ Видео', 'videos')]];
            break;
        case 'settings':
        case 'control':
            text = 'Управление · ' + state;
            rows = [[btn('⏸ Пауза', 'pause'), btn('▶ Продолжить', 'resume')], [btn('Повтор после сбоя', 'retry')], [btn('Расписание', 'schedule'), btn('Уведомления', 'notifications')], [btn('Диагностика','health'),btn('Хранилище','storage')],[btn('Архив','restore'),btn('Помощь','help')]];
            break;
        case 'schedule':
            rows = [[btn('13:23 · 17:23 · 21:23', 'hours:13,17,21')], [btn('12:23 · 16:23 · 20:23', 'hours:12,16,20')]];
            text = 'Окна по Москве · ' + times + '\nДля изменения отправьте /schedule 13,17,21 с тремя разными часами от 3 до 23. Минута фиксирована. Максимум один выпуск за день Нью-Йорка.';
            break;
        case 'notifications':
        case 'weekly':
        case 'toggle':
            text = 'Выпуски и критические ошибки обязательны. Настройте дополнительные сообщения.';
            rows = [[btn('Сбои · ' + yes(s.alerts), 'toggle')], [btn('За неделю · ' + yes(s.weekly), 'weekly')]];
            break;
        case 'stats':
            text = stats(s);
            break;
        case 'report':
            rows=[[btn('Курс','stats'),btn('Решения ИИ','agents')]];
            text = week(s) + '\n\n' + acceptance(s);
            break;
        case 'limits':
            text = ['💳 Лимиты', 'Aura (лимит фабрики) · ' + s.aura_reserved_today + '/3400 символов UTC. Квота Cloudflare отдельная.', 'Оценка · ' + Math.round(s.aura_reserved_today * 2.72727) + ' Neurons', 'ZIP и превью · ' + mb(s.bytes), 'База · ' + mb(s.database), 'Резервы провайдеров', ...s.quota.map(x => { const r = s.resources?.[x.name]; if(x.name==="openrouter"&&r?.enabled&&r.reset_at)return routerBudget(r); return x.name + ' · ' + (x.enabled ? x.calls + '/' + (r?.cap ?? 7) + (Date.parse(r?.retry) > Date.now() ? ' · до ' + clock(r.retry) + ' МСК' : '') : 'выключен'); }), 'Фактические счета и внешний трафик не измерены.'].join('\n');
            break;
        case 'agents':
            text = ['🧠 Решения последнего выпуска', ...(s.history.at(-1)?.record.models || ['Нет данных раннего формата']), 'Последние обращения', ...s.recent_calls.slice(-10).map(c => [clock(c.at), c.role, c.model || c.route, c.status, c.tokens?.total_tokens ?? 'usage отсутствует'].join(' · ')), 'Модели выпуска доступны в разделе «Материал».'].join('\n');
            break;
        case 'errors':
            rows=[[btn('Восстановление','recovery'),btn('Исправления','repairs')]];
            text = ['⚠️ Последние ошибки', ...(s.events || []).filter(e => e.failure || e.kind.startsWith('failed')).slice(0, 12).map(e => clock(e.created) + ' · ' + e.kind + ' ' + (e.failure || ''))].join('\n');
            break;
        default: text = Object.entries(publicCommands).map(([k, v]) => '/' + k + ' · ' + v).join('\n');
    }
    if (action !== 'start')
        rows.push(back);
    return { text, reply_markup: { inline_keyboard: rows } };
}
