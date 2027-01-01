import { diagnostics } from './production.js';
import { rpc, tg, url } from './base.js';
import { view, week, commands, publicCommands, acceptance } from './menu.js';
import { archive, deliver, teaching, deliverShort } from './media.js';
const dbFor = uid => (op, data = {}) => rpc('mm_console', { p: { op, uid, ...data } });
const files = { video: 'lesson.mp4', zip: 'lesson.zip', srt: 'lesson.srt', script: 'script.json', cover: 'cover.png' };
export async function handle(uid, u) {
    const db = dbFor(uid), cb = u.callback_query;
    if (cb)
        try {
            await tg('answerCallbackQuery', { callback_query_id: cb.id });
        }
        catch { /* expired button */ }
    let cmd = cb?.data || u.message?.text?.trim() || 'help';
    if (!cb) {
        const match = /^\/schedule\s+([0-9]{1,2},[0-9]{1,2},[0-9]{1,2})$/.exec(cmd);
        const name = cmd.slice(1).split(/[ @]/)[0];
        cmd = cmd.startsWith('/') && (Object.hasOwn(publicCommands, name) || ['schedule','restore','pause','resume','retry','pause_publish','resume_publish','growth','analytics','retention','shorts','shorts_stats','latest_short','pause_shorts','resume_shorts'].includes(name)) ? name : 'help';
        if (match) {
            const hours = match[1].split(',').map(Number);
            if (new Set(hours).size === 3 && hours.every(h => h >= 3 && h <= 23))
                cmd = 'hours:' + hours.join(',');
        }
    }
    if (!cb && /^\/restore [1-9][0-9]*$/.test(u.message?.text || ''))
        cmd = 'restore:' + u.message.text.split(' ')[1];
    if (cmd === 'course') cmd = 'curriculum';
    if (cmd === 'growth') cmd = 'analytics';
    if (cmd === 'shorts_stats') cmd = 'shorts';
    if (cmd === 'refresh')
        cmd = 'start';
    const s = await db('command', { seq: u.update_id, cmd });
    if (s.duplicate)
        return;
    const send = text => tg('sendMessage', { chat_id: uid, text });
    async function display(data) {
        if (cb) {
            try {
                return await tg('editMessageText', { chat_id: uid, message_id: cb.message.message_id, ...data });
            }
            catch (e) {
                if (e.message.endsWith(' 400'))
                    return;
            }
        }
        return tg('sendMessage', { chat_id: uid, ...data });
    }
    if (s.confirmation) {
        const title = cmd.startsWith('rebuild:') ? 'Восстановить урок № '+cmd.slice(8)+' с расходом бесплатной квоты озвучки' : commands[cmd] || 'Установить часы МСК · ' + cmd.slice(6);
        return display({ text: title + '? Подтверждение действует 3 минуты.', reply_markup: { inline_keyboard: [[{ text: 'Подтверждаю', callback_data: 'confirm:' + s.confirmation }, { text: 'Отмена', callback_data: 'cancel:' + s.confirmation }]] } });
    }
    if (s.result)
        return display({ text: s.result, reply_markup: { inline_keyboard: [[{ text: 'Главное меню', callback_data: 'start' }]] } });
    if (/^restore:[1-9][0-9]{0,7}$/.test(cmd)) {
        const lesson=Number(cmd.slice(8));
        const info=await rpc('mm14_restore',{uid,lesson});
        if(info.path?.startsWith('/object/sign/mandarin-previews/test/'))
            return send(url+'/storage/v1'+info.path);
        if(!info.state) return send('Нет резервного сценария для этого выпуска.');
        return display({text:'Урок '+lesson+' · '+info.state, reply_markup:{inline_keyboard:[
            [{text:'Исходный ZIP',callback_data:'zip:'+lesson}],
            [{text:'Повторить сборку',callback_data:'rebuild:'+lesson}]]}});
    }
    if (cmd === 'latest_short') return deliverShort(uid);
    if (cmd === 'restore') return send('Пример команды /restore 25. Повторная сборка потребует подтверждения.');
    if (['youtube','health','analytics','retention','monetization','storage','queue','published','shorts'].includes(cmd)) {
        const p = await rpc('mm14_panel',{uid});
        const buttons = cmd==='shorts' ? [['latest_short'],[p.short22?.enabled?'pause_shorts':'resume_shorts'],['youtube','start']]
          : [['youtube','queue','published'],['storage','analytics','monetization'],['retention','shorts'],[p.paused?'resume_publish':'pause_publish','start']];
        return display({text:panel(p,cmd,s),reply_markup:{inline_keyboard:buttons.map(row=>row.map(k=>({text:commands[k],callback_data:k})))}});
    }
    if (cmd === 'latest')
        cmd = 'video:' + s.verified;
    const [action, num] = cmd.split(':'), n = Number(num);
    if (Object.hasOwn(files, action) || ['read', 'qa'].includes(action)) {
        if (!s.history[n - 1])
            return send('Выпуск пока недоступен.');
        try {
            if (files[action])
                return await deliver(uid, s, n, files[action], db, 'Mandarin Minutes · Урок ' + n);
            const pack = await archive(s.history[n - 1], n);
            if (action === 'read') {
                const text = teaching(pack);
                for (let i = 0; i < text.length; i += 3800)
                    await send(text.slice(i, i + 3800));
                return;
            }
            const meta = pack.json('review.json'), t = pack.json('teaching.json'), role = pack.json('roles.json');
            return await send([meta.title, 'Контрольная сумма ZIP подтверждена', 'Голоса · ' + (meta.speakers?.join(', ') || meta.voice),
                t ? 'Секунды · ' + t.seconds + ' · задания · ' + t.turns + ' · диалоги · ' + t.dialogues : 'Ранний выпуск без отчёта STEP 12',
                'Аудио · ' + (pack.json('audio-qa.json') ? 'отчёт сохранён' : 'нет отчёта'),
                'Кадр · ' + (pack.json('motion.json')?.resolution?.join(' × ') || 'ранний формат'),
                ...(role?.reviewer?.decisions || [])].join('\n'));
        }
        catch {
            return send('Не удалось получить файл. Проверьте раздел ошибок и повторите запрос.');
        }
    }
    return display(view(s, cmd));
}
export async function flush(uid) {
    if (!uid)
        return;
    const db = dbFor(uid);
    for (let i = 0; i < 3; i++) {
        const s = await db('take'), e = s.event;
        if (!e?.reserved)
            return;
        let failure;
        try {
            if(e.kind==='published'){
                const p=await rpc('mm14_panel',{uid});
                const v=p.items?.find(x=>x.n===e.n);
                await tg('sendMessage',{chat_id:uid,text:'Урок '+e.n+' опубликован'+(v?.video?' https://youtu.be/'+v.video:'')});
            } else if (e.kind === 'short_published') {
                const p=await rpc('mm14_panel',{uid});
                const item=p.short22?.items?.find(x=>x.n===e.n && x.state==='published');
                await tg('sendMessage',{chat_id:uid,text:'Short по уроку '+e.n+' опубликован'+(item?.video?' https://youtube.com/shorts/'+item.video:'')});
            } else if (e.kind === 'weekly') {
                let text=week(s);
                try { text+='\n\n'+growthDigest(await rpc('mm14_panel',{uid})); } catch {/* analytics never blocks the weekly course report */}
                await tg('sendMessage',{chat_id:uid,text:text.slice(0,3900)});
            } else if (e.kind === 'video') {
                const r = s.history[e.n - 1].record;
                await deliver(uid, s, e.n, files.video, db, '✅ Урок ' + e.n + ' · ' + (r.topic || 'Mandarin Minutes') + '\nВведено · ' + r.introduced.length + ' · повторение · ' + r.review.length + (r.turns ? '\nЗадания · ' + r.turns + ' · диалоги · ' + r.dialogues : '') + '\nАрхив проверен. Материалы в /videos');
            }
            else {
                // Capacity waits are visible in status. A missed window still alerts.
                if (!e.kind.includes('wait_capacity')) {
                const text = e.kind === 'exhausted' && s.production?.scheduled>0 ? 'Производственное окно завершено. Видео по расписанию · '+s.production.scheduled+' · /status' : e.kind === 'trial' ? acceptance(s) : e.kind === 'weekly' ? week(s) : e.kind === 'complete' ? '🎓 Выпущено уроков · ' + e.n + '. Следующий урок № ' + (e.n + 1) : e.kind === 'quota' ? '⚠️ Зарезервировано более 90% суточной квоты Aura' : e.kind === 'recovered' ? '✅ Работа восстановлена' : e.kind === 'exhausted' ? '🔴 Последнее окно прошло без выпуска. Проверьте /errors' : e.kind === 'offline' ? '🔴 Render не подтвердил запуск. Проверьте /status' : '⚠️ Урок ' + e.n + ' · ' + e.kind + '\nПроверить /status и /budget' + (e.kind.includes('script') ? '\nПоследний ответ ИИ · ' + (s.recent_calls.at(-1)?.status || 'нет данных') : '');
                await tg('sendMessage', { chat_id: uid, text });
                }
            }
        }
        catch (err) {
            failure = /^(send\w+ \d+|Storage \d+|SHA mismatch|telegram timeout)$/.test(err.message) ? err.message : 'delivery error';
        }
        await db('ack', { reservation: e.reserved, failure });
    }
}

export function growthDigest(p){
    const g=p.growth22||{}, r=p.report||{}, st=r.stats||{};
    const lines=['YouTube · органический рост','Видео · '+(p.count??'—')+' · просмотры '+(st.viewCount??'—')+' · подписчики '+(st.subscriberCount??'—'),
        'Навигация · '+(g.navigation??0)+' · отчёт показов '+(g.reach_status||'ожидается'), 'Shorts · опубликовано '+(p.short22?.published??0)];
    for(const x of (g.reach||[]).slice(0,3))lines.push('№ '+x.n+' · '+x.day+' · показы '+x.impressions+' · CTR '+(x.ctr??'—'));
    for(const x of (g.samples||[]).slice(0,3))lines.push('№ '+x.n+' · контроль '+x.milestone+' ч · просмотры '+(x.payload?.counts?.viewCount??'—')+' · '+(x.payload?.diagnosis||'наблюдение'));
    return lines.join('\n');
}
export function panel(p,cmd,s){
    const r=p.report||{}, st=r.stats||{}, month=r.month?.[0];
    const state=['YouTube · '+p.mode+(p.paused?' · очередь остановлена':''),
        'Проверка · '+(p.checked||'ожидается'), 'Ошибка · '+(p.failure||'нет'),
        'Загрузка · '+(r.upload?'да':'не подтверждена'),'Расписание и SRT · '+(r.edit?'да':'нужен расширенный доступ'),
        'Публикаций · '+p.count+' · очередь '+p.queue,
        'Пауза не отменяет уже назначенные на YouTube публикации.'];
    if(cmd==='storage') return 'Supabase · '+(p.bytes/1e6).toFixed(1)+' МБ объектов. База · '+(s.database/1e6).toFixed(1)+' МБ. Автоудаление выключено.';
    if(cmd==='health') state.push('Производство · '+s.stage,...diagnostics(s),'Aura (лимит фабрики) · '+s.aura_reserved_today+'/3400');
    if(['queue','published'].includes(cmd)) state.push(...(p.items||[]).filter(x=>(x.state==='published')===(cmd==='published')).map(x=>'№ '+x.n+' · '+x.state+' '+(x.slot||'')+(x.state==='published'?' https://youtu.be/'+x.video:'')),'До 20 последних выпусков');
    if(cmd==='shorts'){
        const q=p.short22||{};
        state.push('Shorts · '+(q.enabled?'включены':'выключены')+' · опубликовано '+(q.published??0),
            'LLM / TTS · 0 дополнительных запросов', 'Ошибка · '+(q.error||'нет'));
        for(const x of (q.items||[]))state.push('Урок № '+x.n+' · '+x.state+' · '+(x.format||'—')+(x.duration?' · '+x.duration+' с':'')+(x.state==='published'?' https://youtu.be/'+x.video:''));
        for(const x of (q.metrics||[]))state.push('Short № '+x.n+' · '+x.milestone+' ч · просмотры '+(x.payload?.counts?.viewCount??'—')+' · engaged views '+(x.payload?.analytics?.engagedViews??'—'));
    }
    if(cmd==='retention'){
        state.push('Удержание · нативные метрики YouTube. Нет данных ≠ ноль.');
        for(const x of (p.growth22?.samples||[]).slice(0,5)){
            const a=x.payload?.analytics, curve=x.payload?.retention;
            state.push('№ '+x.n+' · средний просмотр '+(a?.averageViewDuration??'—')+' с · процент '+(a?.averageViewPercentage??'—')+' · точек кривой '+(Array.isArray(curve)?curve.length:'—'));
        }
    }
    if(cmd==='analytics' && p.growth22){
        const g=p.growth22;
        state.push('STEP 22 · '+(g.enabled?'включён':'выключен'),
            'Навигация · '+(g.navigation??0),
            'Показы · '+(g.reach_status||'ожидаются')+(g.reach_day?' · дата '+g.reach_day:''),
            ...(!(g.reach||[]).length?['Нет доступных показов в отчёте; это не ноль.']:[]),
            ...(g.reach||[]).slice(0,5).map(x=>'№ '+x.n+' · '+x.day+' · показы '+x.impressions+' · CTR '+(x.ctr??'—')+(x.ctr==null?'':' (YouTube)')),
            ...(g.samples||[]).slice(0,5).map(x=>'№ '+x.n+' · контроль '+x.milestone+' ч · просмотры '+(x.payload?.counts?.viewCount??'—')),
            ...(g.error?['Последняя ошибка роста · '+g.error]:[]));
    }
    if(['analytics','monetization'].includes(cmd)){
        state.push('Подписчики · '+(st.subscriberCount??'—')+' · просмотры '+(st.viewCount??'—'));
        if(cmd==='monetization') state.push('Реклама · ориентир 1000 подписчиков. Зачтённые часы и допуск проверяйте в YouTube Studio.');
        if(month){
            state.push('28 дней · '+month[0]+' просмотров, '+Math.round(month[1]/60)+' ч, удержание '+month[2]+'%, новых подписчиков '+month[3]);
            state.push('География · '+(r.countries||[]).map(x=>x[0]+' '+x[1]).join(', '));
            state.push('Лидеры · '+(r.top||[]).slice(0,3).map(x=>'https://youtu.be/'+x[0]+' · '+x[1]).join(' / '));
            if(month[0]>=200 && month[2]<40) state.push('Рекомендация · проверить удержание на вступлениях и длинных объяснениях.');
        }else state.push('Нет отчёта за 28 дней · '+(r.analysis_error||'проверьте доступ Analytics и наличие данных'));
    }
    return state.join('\n').slice(0,3900);
}
