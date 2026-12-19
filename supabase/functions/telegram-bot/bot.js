import { rpc, tg } from './base.js';
import { view, week, commands, acceptance } from './menu.js';
import { archive, deliver, teaching } from './media.js';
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
        cmd = cmd.startsWith('/') && Object.hasOwn(commands, name) ? name : 'help';
        if (match) {
            const hours = match[1].split(',').map(Number);
            if (new Set(hours).size === 3 && hours.every(h => h >= 3 && h <= 23))
                cmd = 'hours:' + hours.join(',');
        }
    }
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
        const title = commands[cmd] || 'Установить часы МСК · ' + cmd.slice(6);
        return display({ text: title + '? Подтверждение действует 3 минуты.', reply_markup: { inline_keyboard: [[{ text: 'Подтверждаю', callback_data: 'confirm:' + s.confirmation }, { text: 'Отмена', callback_data: 'cancel:' + s.confirmation }]] } });
    }
    if (s.result)
        return display({ text: s.result, reply_markup: { inline_keyboard: [[{ text: 'Главное меню', callback_data: 'start' }]] } });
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
            if (e.kind === 'video') {
                const r = s.history[e.n - 1].record;
                await deliver(uid, s, e.n, files.video, db, '✅ Урок ' + e.n + ' · ' + (r.topic || 'Mandarin Minutes') + '\nВведено · ' + r.introduced.length + ' · повторение · ' + r.review.length + (r.turns ? '\nЗадания · ' + r.turns + ' · диалоги · ' + r.dialogues : '') + '\nАрхив проверен. Материалы в /videos');
            }
            else {
                const text = e.kind === 'trial' ? acceptance(s) : e.kind === 'weekly' ? week(s) : e.kind === 'complete' ? '🎓 Завершён цикл ' + (e.n / 30) + '. Следующий урок № ' + (e.n + 1) : e.kind === 'quota' ? '⚠️ Зарезервировано более 90% суточной квоты Aura' : e.kind === 'recovered' ? '✅ Работа восстановлена' : e.kind === 'exhausted' ? '🔴 Последнее окно прошло без выпуска. Проверьте /errors' : e.kind === 'offline' ? '🔴 Render не подтвердил запуск. Проверьте /status' : '⚠️ Урок ' + e.n + ' · ' + e.kind + '\nПроверить /status и /limits' + (e.kind.includes('script') ? '\nПоследний ответ ИИ · ' + (s.recent_calls.at(-1)?.status || 'нет данных') : '');
                await tg('sendMessage', { chat_id: uid, text });
            }
        }
        catch (err) {
            failure = /^(send\w+ \d+|Storage \d+|SHA mismatch|telegram timeout)$/.test(err.message) ? err.message : 'delivery error';
        }
        await db('ack', { reservation: e.reserved, failure });
    }
}
