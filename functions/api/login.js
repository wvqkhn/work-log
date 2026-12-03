import { expectedToken } from '../_middleware.js';

export async function onRequestPost({ request, env }) {
  let body = {};
  try {
    body = await request.json();
  } catch {}

  if (!env.WORKLOG_PASSWORD) {
    return json({ error: 'WORKLOG_PASSWORD 未配置' }, 500);
  }
  if (String(body.password || '') !== env.WORKLOG_PASSWORD) {
    await new Promise((r) => setTimeout(r, 600));
    return json({ error: '密码不对' }, 401);
  }

  const token = await expectedToken(env);
  const cookie = [
    `wl=${token}`,
    'Path=/',
    'HttpOnly',
    'SameSite=Lax',
    `Max-Age=${60 * 60 * 24 * 30}`,
  ].join('; ');

  return new Response(JSON.stringify({ ok: true }), {
    status: 200,
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      'Set-Cookie': cookie,
    },
  });
}

function json(obj, status = 200) {
  return new Response(JSON.stringify(obj), {
    status,
    headers: { 'Content-Type': 'application/json; charset=utf-8' },
  });
}
