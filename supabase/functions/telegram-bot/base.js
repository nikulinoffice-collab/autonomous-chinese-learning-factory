export const url = Deno.env.get('SUPABASE_URL');
const key = JSON.parse(Deno.env.get('SUPABASE_SECRET_KEYS') || '{}').default || Deno.env.get('SUPABASE_SERVICE_ROLE_KEY');
const token = Deno.env.get('TELEGRAM_BOT_TOKEN')?.trim();
export const headers = { apikey: key, ...(key.startsWith('eyJ') ? { Authorization: 'Bearer ' + key } : {}) };
export async function rpc(fn, args) {
    const resp = await fetch(url + '/rest/v1/rpc/' + fn, { method: 'POST', headers: { ...headers, 'Content-Type': 'application/json' }, body: JSON.stringify(args), signal: AbortSignal.timeout(15000) });
    if (!resp.ok)
        throw Error('db ' + resp.status);
    return resp.json();
}
export async function tg(method, args = {}) {
    if (!token)
        throw Error('missing token');
    const file = args instanceof FormData;
    let result;
    try {
        const res = await fetch('https://api.telegram.org/bot' + token + '/' + method, { method: 'POST', redirect: 'error', headers: file ? {} : { 'content-type': 'application/json' }, body: file ? args : JSON.stringify(args), signal: AbortSignal.timeout(45000) });
        result = await res.json();
    }
    catch {
        throw Error('telegram timeout');
    }
    if (!result.ok)
        throw Error(method + ' ' + result.error_code);
    return result.result;
}
export async function probe() {
    const b = await tg('getMe'), w = await tg('getWebhookInfo');
    return { username: b.username, other: !!w.url && w.url !== url + '/functions/v1/telegram-bot', pending: w.pending_update_count };
}
