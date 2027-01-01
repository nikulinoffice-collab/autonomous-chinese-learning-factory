import { tg, headers, url, rpc } from './base.js';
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
// Read ISO BMFF headers from the already hash-verified MP4, without decoding or modifying it.
function boxes(view, start, end) {
    const result = [];
    for (let p = start; p + 8 <= end;) {
        let size = view.getUint32(p), header = 8;
        const type = String.fromCharCode(...new Uint8Array(view.buffer, view.byteOffset + p + 4, 4));
        if (size === 1) {
            if (p + 16 > end) throw Error('MP4 header');
            size = Number(view.getBigUint64(p + 8));
            header = 16;
        } else if (size === 0) size = end - p;
        if (!Number.isSafeInteger(size) || size < header || size > end - p) throw Error('MP4 box size');
        result.push({ type, start: p + header, end: p + size });
        p += size;
    }
    return result;
}
export function videoMetadata(bytes) {
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    const find = (box, type) => boxes(view, box.start, box.end).find(x => x.type === type);
    const movie = find({ start: 0, end: bytes.length }, 'moov');
    if (!movie) throw Error('MP4 movie');
    const header = find(movie, 'mvhd');
    if (!header || header.end - header.start < 20) throw Error('MP4 duration');
    const version = view.getUint8(header.start);
    if (version > 1 || (version === 1 && header.end - header.start < 32)) throw Error('MP4 duration version');
    const scale = view.getUint32(header.start + (version === 1 ? 20 : 12));
    const ticks = version === 1 ? Number(view.getBigUint64(header.start + 24)) : view.getUint32(header.start + 16);
    const duration = Math.ceil(ticks / scale);
    for (const track of boxes(view, movie.start, movie.end).filter(x => x.type === 'trak')) {
        const media = find(track, 'mdia'), handler = media && find(media, 'hdlr');
        if (!handler || handler.end - handler.start < 12 || view.getUint32(handler.start + 8) !== 0x76696465) continue;
        const tkhd = find(track, 'tkhd');
        if (!tkhd || tkhd.end - tkhd.start < 84) throw Error('MP4 video header');
        const width = view.getUint32(tkhd.end - 8) / 65536, height = view.getUint32(tkhd.end - 4) / 65536;
        if (![width, height, duration].every(x => Number.isSafeInteger(x) && x > 0) || width > 8192 || height > 8192)
            throw Error('MP4 video geometry');
        return { width, height, duration };
    }
    throw Error('MP4 video track');
}
// Old Telegram file_ids may retain incorrect geometry. Only reuse the new verified cache namespace.
export function deliveryKey(entry, name) {
    return entry.sha + ':' + name + (name === 'lesson.mp4' ? ':geometry-v2' : '');
}
export async function deliver(uid, s, n, name, db, caption) {
    const entry = s.history[n - 1];
    if (!entry)
        throw Error('Missing lesson');
    const tag = deliveryKey(entry, name);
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
    if (field === 'video') Object.assign(args, videoMetadata(bytes));
    const form = new FormData();
    for (const [k, v] of Object.entries(args))
        form.append(k, String(v));
    form.append(field, new Blob([bytes], { type: field === 'video' ? 'video/mp4' : field === 'photo' ? 'image/png' : 'application/octet-stream' }), 'MM-' + n + '-' + name);
    const msg = await tg(method, form);
    const file = (field === 'photo' ? msg.photo.at(-1) : msg[field]).file_id;
    try {
        // Do not preserve a Telegram file_id with wrong geometry. A fresh upload can recover.
        if (field !== 'video' || (msg.video.width === args.width && msg.video.height === args.height))
            await db('file', { key: tag, file });
    }
    catch { /* Cache is optional after acknowledged delivery. */ }
    return msg;
}

export async function shortPreview(uid) {
    const item=await rpc('mmshort22_media',{uid});
    if(!item) return null;
    if(!item.payload) return {item,bytes:null,meta:null};
    if(typeof item.payload!=='string' || item.payload.length>1350000) throw Error('Short size');
    const bytes=Uint8Array.from(atob(item.payload),x=>x.charCodeAt(0));
    if(!bytes.length || bytes.length>1000000) throw Error('Short size');
    const sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),x=>x.toString(16).padStart(2,'0')).join('');
    if(sha!==item.sha) throw Error('SHA mismatch');
    const meta=videoMetadata(bytes);
    if(meta.width!==720 || meta.height!==1280 || meta.duration<20 || meta.duration>46 || Math.abs(meta.duration-Number(item.duration))>1)
        throw Error('Short geometry');
    return {item,bytes,meta};
}
export async function deliverShort(uid) {
    const p=await shortPreview(uid);
    if(!p) return tg('sendMessage',{chat_id:uid,text:'Short пока не готов.'});
    const {item,bytes,meta}=p;
    if(!bytes) return tg('sendMessage',{chat_id:uid,text:'Short по уроку '+item.n+' · '+item.state+
        (item.state==='published'&&item.video?' https://youtube.com/shorts/'+item.video:'')});
    const form=new FormData();
    for(const [k,v] of Object.entries({chat_id:uid,caption:'Mandarin Minutes · Short по уроку '+item.n+' · '+item.state,
      supports_streaming:true,protect_content:false,...meta})) form.append(k,String(v));
    form.append('video',new Blob([bytes],{type:'video/mp4'}),'MM-short-'+item.n+'.mp4');
    return tg('sendVideo',form);
}
