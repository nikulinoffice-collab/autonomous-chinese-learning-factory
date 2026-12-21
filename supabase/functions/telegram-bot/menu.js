import {diagnostics,factoryMenus,routerBudget,productionReport,stateLabel,gateLabel} from './production.js';
import {panels,courseReport} from './course.js';
export const commands = { ...factoryMenus,...panels, youtube:'YouTube', queue:'Очередь', published:'Опубликовано', storage:'Хранилище', analytics:'Аналитика', monetization:'Монетизация', pause_publish:'Остановить очередь YouTube', resume_publish:'Возобновить очередь YouTube', health:'Диагностика', providers:'Провайдеры', restore:'Архив по номеру', start: 'Главное меню', status: 'Состояние', videos: 'Видеотека', latest: 'Последний урок', scripts: 'Сценарии', agents: 'Модели и решения', limits: 'Лимиты', stats: 'Прогресс курса', errors: 'Сбои', pause: 'Приостановить', resume: 'Возобновить', retry: 'Повторить после сбоя', schedule: 'Расписание', settings: 'Настройки', notifications: 'Уведомления', report: 'Отчёт за неделю', help: 'Справка' };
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
    const [action, arg] = cmd.split(':');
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
    const runs = (s.events || []).filter(e => e.kind === 'run');
    const measured = s.history.map(x => x.record.duration).filter(Number.isFinite);
    const top = ['🏭 Mandarin Minutes', state, 'Проверено · ' + s.verified, 'Следующий урок · ' + (s.verified + 1), s.paused ? '' : 'Ближайшее окно · ' + clock(next) + ' МСК'].filter(Boolean).join('\n');
    let rows = [], text = top;
    if (Object.hasOwn(factoryMenus,action)) {
        text=productionReport(s,action);
        if(action==='progress')text=(text+'\n'+courseReport(s.history,action)).slice(0,3950);
        const keys=Object.keys(factoryMenus).filter(k=>k!==action);
        for(let i=0;i<keys.length;i+=2) rows.push(keys.slice(i,i+2).map(k=>btn(factoryMenus[k],k)));
        rows.push([btn('↻ Обновить',action)]);
    } else if (Object.hasOwn(panels,action)) {
        text=courseReport(s.history,action);
        const keys=Object.keys(panels).filter(k=>k!==action);
        for(let i=0;i<keys.length;i+=2) rows.push(keys.slice(i,i+2).map(k=>btn(panels[k],k)));
    } else switch (action) {
        case 'start':
            rows = [[btn('🏭 Производство','production'),btn('🎞 Резерв','buffer')],[btn('📖 Программа','curriculum'),btn('🎯 Дальше','next')],[btn('📺 YouTube','youtube'),btn('📦 Очередь','queue')],[btn('🎬 Видео', 'videos'), btn('📊 Статус', 'status')], [btn('📝 Сценарии', 'scripts'), btn('📚 Прогресс', 'stats')], [btn('🧠 Агенты', 'agents'), btn('💳 Лимиты', 'limits')], [btn('📈 За неделю', 'report'), btn('⚠️ Ошибки', 'errors')], [btn('🎛 Управление', 'control'), btn('⚙ Настройки', 'settings')], [btn('🔔 Уведомления', 'notifications'), btn('↻ Обновить', 'refresh')]];
            break;
        case 'status':
            text += '\n'+diagnostics(s).join('\n');
            text += '\n' + ['Этап · ' + (s.stage.includes('wait_capacity') ? gateLabel(s) : stateLabel(s.stage)), s.stage.includes('wait_capacity') ? 'Проверка выполняется автоматически.' : gateLabel(s), s.stage.includes('script/fields_') ? 'Ошибок в полях · '+s.stage.split('fields_')[1].split('/')[0] : '', 'Изменено · ' + clock(s.updated), 'Рабочий черновик · '+yes(s.production?.step), 'Сценарий утверждён · ' + yes(s.script_saved), 'ZIP ожидает сверки · ' + yes(s.upload_pending), 'Очередь превью · ' + s.preview_queue.length, 'Попыток в журнале · ' + runs.length, 'Среднее время · ' + (measured.length ? Math.round(measured.reduce((a, b) => a + b, 0) / measured.length) + ' с' : 'нет замеров'), s.busy && s.started ? 'Прошло минут · ' + Math.floor((now - Date.parse(s.started)) / 60000) : ''].join('\n');
            rows = [[btn('↻ Обновить', 'status')]];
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
            rows = [[btn('⏸ Пауза', 'pause'), btn('▶ Продолжить', 'resume')], [btn('Повтор после сбоя', 'retry')], [btn('Расписание', 'schedule'), btn('Уведомления', 'notifications')], [btn('Помощь', 'help')]];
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
            text = week(s) + '\n\n' + acceptance(s);
            break;
        case 'limits':
            text = ['💳 Лимиты', 'Aura · ' + s.aura_reserved_today + '/3400 символов UTC', 'Оценка · ' + Math.round(s.aura_reserved_today * 2.72727) + ' Neurons', 'ZIP и превью · ' + mb(s.bytes), 'База · ' + mb(s.database), 'Резервы провайдеров', ...s.quota.map(x => { const r = s.resources?.[x.name]; if(x.name==="openrouter"&&r?.enabled&&r.reset_at)return routerBudget(r); return x.name + ' · ' + (x.enabled ? x.calls + '/' + (r?.cap ?? 7) + (Date.parse(r?.retry) > Date.now() ? ' · до ' + clock(r.retry) + ' МСК' : '') : 'выключен'); }), 'Фактические счета и внешний трафик не измерены.'].join('\n');
            break;
        case 'agents':
            text = ['🧠 Решения последнего выпуска', ...(s.history.at(-1)?.record.models || ['Нет данных раннего формата']), 'Последние обращения', ...s.recent_calls.slice(-10).map(c => [clock(c.at), c.role, c.model || c.route, c.status, c.tokens?.total_tokens ?? 'usage отсутствует'].join(' · ')), 'Модели выпуска доступны в разделе «Материал».'].join('\n');
            break;
        case 'errors':
            text = ['⚠️ Последние ошибки', ...(s.events || []).filter(e => e.failure || e.kind.startsWith('failed')).slice(0, 12).map(e => clock(e.created) + ' · ' + e.kind + ' ' + (e.failure || ''))].join('\n');
            break;
        default: text = Object.entries(commands).map(([k, v]) => '/' + k + ' · ' + v).join('\n');
    }
    if (action !== 'start')
        rows.push(back);
    return { text, reply_markup: { inline_keyboard: rows } };
}
