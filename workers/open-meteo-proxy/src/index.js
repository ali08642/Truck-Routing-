const OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast";
const FORECAST_PATH = "/v1/forecast";

function jsonResponse(body, status) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8" },
  });
}

export default {
  async fetch(request, env) {
    const requestUrl = new URL(request.url);

    if (request.method !== "GET") {
      return new Response("Method not allowed", {
        status: 405,
        headers: { Allow: "GET" },
      });
    }

    if (requestUrl.pathname !== FORECAST_PATH) {
      return new Response("Not found", { status: 404 });
    }

    const secret = env.OPEN_METEO_PROXY_SECRET;
    if (!secret) {
      return jsonResponse({ error: "Proxy secret is not configured." }, 503);
    }
    if (request.headers.get("Authorization") !== `Bearer ${secret}`) {
      return jsonResponse({ error: "Unauthorized." }, 401);
    }

    const upstreamUrl = new URL(OPEN_METEO_URL);
    upstreamUrl.search = requestUrl.search;

    let upstream;
    try {
      upstream = await fetch(upstreamUrl);
    } catch (error) {
      console.error("Open-Meteo upstream request failed.", error);
      return jsonResponse({ error: "Open-Meteo is unavailable." }, 502);
    }

    return new Response(upstream.body, {
      status: upstream.status,
      headers: {
        "Content-Type": upstream.headers.get("Content-Type") || "application/json",
        "Cache-Control": "no-store",
      },
    });
  },
};
