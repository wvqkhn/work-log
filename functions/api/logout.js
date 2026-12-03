export async function onRequestPost() {
  return new Response(JSON.stringify({ ok: true }), {
    status: 200,
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      'Set-Cookie': 'wl=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0',
    },
  });
}
