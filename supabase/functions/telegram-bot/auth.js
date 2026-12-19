import { rpc, tg, probe, url } from './base.js';
export async function register(auth, commands) {
    const state = await probe();
    if (state.other)
        return { conflict: true };
    await tg('setWebhook', { url: url + '/functions/v1/telegram-bot', secret_token: auth.hook, allowed_updates: ['message', 'callback_query'], max_connections: 2 });
    if (commands)
        await tg('setMyCommands', { commands });
    return state;
}
export async function identify(auth, u) {
    const msg = u.callback_query?.message || u.message;
    const uid = (u.callback_query || msg)?.from?.id;
    if (!Number.isSafeInteger(uid) || uid <= 0 || uid !== msg?.chat?.id || msg.chat.type !== 'private' || !Number.isSafeInteger(u.update_id))
        return;
    if (!auth.owner) {
        const match = /^\/start ([a-f0-9]{48})$/.exec(msg.text || '');
        if (!match || !await rpc('mm_pair', { uid, code: match[1] }))
            return;
    }
    else if (auth.owner !== uid)
        return;
    return uid;
}
