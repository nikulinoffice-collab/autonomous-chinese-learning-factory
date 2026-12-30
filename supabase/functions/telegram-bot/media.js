import { tg, headers, url } from './base.js';
export async function archive(entry, n) {
    const res = await fetch(url + '/storage/v1/object/authenticated/mandarin-private/' + (['step18','step19','step20'].includes(entry.edition)?entry.edition+'/':'') + String(n).padStart(2, '0') + '.zip', { headers, signal: AbortSignal.timeout(35000) });
    if (!res.ok)
        throw Error('Storage ' + res.status);
    const raw = new Uint8Array(await res.arrayBuffer());
    const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', raw));
    if (Array.from(hash, x => x.toString(16).padStart(2, '0')).join('') !== entry.sha)
        throw Error('SHA mismatch');
    return unpack(raw);
}
// Only ZIP_STORED packages already verified by the producer. No file system writes.
export function unpack(raw) {
    const view = new DataView(raw.buffer, raw.byteOffset, raw.byteLength);
    const u16 = i => view.getUint16(i, true), u32 = i => view.getUint32(i, true);
    const decoder = new TextDecoder(), parts = new Map([['lesson.zip', raw]]);
    let p = 0;
    while (p + 30 <= raw.length && u32(p) === 0x04034b50) {
        if (u16(p + 8) !== 0 || (u16(p + 6) & 9) !== 0)
            throw Error('Unsupported ZIP');
        const name = decoder.decode(raw.subarray(p + 30, p + 30 + u16(p + 26)));
        const start = p + 30 + u16(p + 26) + u16(p + 28), end = start + u32(p + 18);
        if (end > raw.length || parts.has(name))
            throw Error('Invalid ZIP');
        parts.set(name, raw.subarray(start, end));
        p = end;
    }
    if (!parts.has('lesson.mp4') || u32(p) !== 0x02014b50)
        throw Error('Invalid package');
    return { parts, json: name => parts.has(name) ? JSON.parse(decoder.decode(parts.get(name))) : null };
}
export function teaching(pack) {
    const t = pack.json('teaching.json'), roles = pack.json('roles.json');
    if (!t)
        return 'Архив ранней версии. Доступны субтитры.';
    const lines = pack.json('script.json');
    const turns = [...new Set(lines.map(x => x.section))];
    const glossary = (t.targets || t.introduced).map(x => x.join(' · ')).join('\n');
    // A written lesson names its chapters by parts: both talks, the rule and the homework are read.
    const rule = turns.findIndex(x => x.endsWith(': Rule'));
    const body = [1, 5, rule < 0 ? 7 : rule, 11].map(i => turns[i] + '\n' + lines.filter(x => x.section === turns[i]).map(x => x.spoken).join('\n')).join('\n\n');
    return [t.topic, glossary, body, 'Решения моделей', ...(roles?.reviewer?.decisions || [])].join('\n\n');
}
export async function deliver(uid, s, n, name, db, caption) {
    const entry = s.history[n - 1];
    if (!entry)
        throw Error('Missing lesson');
    const tag = entry.sha + ':' + name;
    const field = name === 'lesson.mp4' ? 'video' : name === 'cover.png' ? 'photo' : 'document';
    const method = { video: 'sendVideo', document: 'sendDocument', photo: 'sendPhoto' }[field];
    const args = { chat_id: uid, caption, protect_content: false };
    if (field === 'video')
        args.supports_streaming = true;
    if (s.files?.[tag]) {
        try {
            return await tg(method, { ...args, [field]: s.files[tag] });
        }
        catch (e) {
            if (!e.message.endsWith(' 400'))
                throw e;
        }
    }
    const pack = await archive(entry, n), bytes = pack.parts.get(name);
    if (!bytes)
        return tg('sendMessage', { chat_id: uid, text: 'В раннем архиве нет этого файла. Доступны видео и субтитры.' });
    const form = new FormData();
    for (const [k, v] of Object.entries(args))
        form.append(k, String(v));
    form.append(field, new Blob([bytes], { type: field === 'video' ? 'video/mp4' : field === 'photo' ? 'image/png' : 'application/octet-stream' }), 'MM-' + n + '-' + name);
    const msg = await tg(method, form);
    const file = (field === 'photo' ? msg.photo.at(-1) : msg[field]).file_id;
    try {
        await db('file', { key: tag, file });
    }
    catch { /* Cache is optional after acknowledged delivery. */ }
    return msg;
}
