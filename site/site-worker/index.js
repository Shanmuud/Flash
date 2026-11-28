export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const local = url.hostname === "localhost" || url.hostname === "127.0.0.1";
    if (url.protocol === "http:" && !local) {
      url.protocol = "https:";
      return Response.redirect(url.toString(), 301);
    }
    const res = await env.ASSETS.fetch(request);
    const out = new Response(res.body, res);
    const h = out.headers;
    h.set("X-Content-Type-Options", "nosniff");
    h.set("Referrer-Policy", "strict-origin-when-cross-origin");
    h.set("X-Frame-Options", "DENY");
    h.set("Permissions-Policy", "camera=(), microphone=(), geolocation=()");
    if (!local) h.set("Strict-Transport-Security", "max-age=31536000");
    // Card images are downloaded from the web; an SVG opened on its own must never run script on this origin.
    if (url.pathname.toLowerCase().endsWith(".svg")) h.set("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; sandbox");
    else h.set("Content-Security-Policy", "frame-ancestors 'none'; object-src 'none'; base-uri 'self'");
    return out;
  },
};
