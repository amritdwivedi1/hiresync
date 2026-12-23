const BACKEND_ORIGIN = "https://hiresync-ioqs.onrender.com";
const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

export function allowedOrigins(env = process.env) {
    const origins = new Set(["https://hiresync-pi.vercel.app"]);
    for (const host of [env.VERCEL_URL, env.VERCEL_BRANCH_URL, env.VERCEL_PROJECT_PRODUCTION_URL]) {
        if (typeof host === "string" && /^[a-z0-9.-]+\.vercel\.app$/i.test(host)) origins.add(`https://${host.toLowerCase()}`);
    }
    return origins;
}

export function prepareRequest(request, origins = allowedOrigins()) {
    if (SAFE_METHODS.has(request.method.toUpperCase())) return { ok: true };
    let requestUrl, referer;
    try {
        requestUrl = new URL(request.url);
        referer = new URL(request.headers.get("referer"));
    } catch {
        return { ok: false };
    }
    if (requestUrl.protocol !== "https:" || !origins.has(requestUrl.origin) || referer.origin !== requestUrl.origin) return { ok: false };
    const origin = request.headers.get("origin");
    if (origin && origin !== requestUrl.origin) return { ok: false };
    const headers = new Headers(request.headers);
    headers.set("referer", `${BACKEND_ORIGIN}/`);
    return { ok: true, headers };
}
