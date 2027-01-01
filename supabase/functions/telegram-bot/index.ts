import { archive, videoMetadata, deliveryKey, shortPreview } from './media.js';
import { publicCommands as commands } from './menu.js';
import { handle, flush } from './bot.js';
import { rpc, probe, tg } from './base.js';
import { register, identify } from './auth.js';
Deno.serve(async (req) => {
    try {
        if (req.method !== 'POST')
            return new Response(null, { status: 405 });
        const worker = !!req.headers.get('x-admin');
        const k = req.headers.get(worker ? 'x-admin' : 'x-telegram-bot-api-secret-token');
        if (!k || k.length !== 64)
            return new Response(null, { status: 403 });
        const auth = await rpc('mm_bot_auth', { k, worker });
        if (!auth)
            return new Response(null, { status: 403 });
        if (worker) {
            const action = new URL(req.url).pathname.split('/').pop();
            if (action === 'commands') {
                const list = Object.entries(commands).map(([command,description]) => ({command,description}));
                await tg('setMyCommands',{commands:list});
                const live = await tg('getMyCommands');
                return Response.json({count:live.length, matched:live.length===list.length &&
                    list.every((c,i)=>live[i].command===c.command && live[i].description===c.description)});
            }
            if (action === 'register')
                return Response.json(await register(auth, Object.entries(commands).map(([command, description]) => ({ command, description }))));
            if (action === 'tick') {
                await flush(auth.owner);
                return new Response('ok');
            }
            if (action === 'verify' && auth.owner) {
                const s = await rpc("mm_console", { p: { uid: auth.owner, op: "status" } });
                const z = s.verified ? await archive(s.history.at(-1), s.verified) : null;
                const short = await shortPreview(auth.owner);
                return Response.json({ short_preview: short ? {n:short.item.n,state:short.item.state,bytes:short.bytes?.length||null,metadata:short.meta} : null, linked: true, verified: s.verified, readable: z?.parts.has("lesson.srt"), mp4: z?.parts.get("lesson.mp4")?.length, video_metadata: z ? videoMetadata(z.parts.get("lesson.mp4")) : null, corrected_cache: !!(z && s.files?.[deliveryKey(s.history.at(-1), "lesson.mp4")]), commands: (await tg('getMyCommands')).length, webhook: (await tg('getWebhookInfo')).url.endsWith('/telegram-bot') });
            }
            if (action === 'probe')
                return Response.json(await probe());
            return new Response(null, { status: 404 });
        }
        const u = await req.json();
        const uid = await identify(auth, u);
        if (uid)
            await handle(uid, u);
        return new Response('ok');
    }
    catch {
        return new Response(null, { status: 503 });
    }
});
