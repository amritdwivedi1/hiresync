import { next } from "@vercel/functions";
import { prepareRequest } from "./form-origin.mjs";

export default function proxy(request) {
    const result = prepareRequest(request);
    if (!result.ok) return new Response("Forbidden", { status: 403 });
    return result.headers ? next({ request: { headers: result.headers } }) : next();
}