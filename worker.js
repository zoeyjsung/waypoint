// worker.js: optional live prices for Waypoint.
// The site never holds an API key. This tiny proxy does: it runs on Cloudflare Workers (free plan),
// keeps a SerpApi key as a secret, and answers two questions the site asks:
//   GET /flights?from=JFK&to=HND&date=2027-01-14&adults=2  ->  { price, airline, duration, link }
//   GET /hotels?q=Tokyo,Japan&checkin=2027-01-15&checkout=2027-01-17&adults=2  ->  { nightly, name, link }
// Setup: npx wrangler deploy worker.js --name waypoint-prices --compatibility-date 2026-11-30, then
//        npx wrangler secret put SERPAPI_KEY   (free SerpApi plan: 250 searches a month)
// Then put the worker's URL in cities.json under live.endpoint. Leave it empty and the site uses saved prices.
// This file is not used by the site itself and is safe to keep in the repo (no key in it).

const API = "https://serpapi.com/search.json";
const cors = { "Access-Control-Allow-Origin": "*", "Content-Type": "application/json" };
const send = (obj, status = 200) => new Response(JSON.stringify(obj), { status, headers: { ...cors, "Cache-Control": "public, max-age=21600" } });

export default {
  async fetch(req, env, ctx) {
    const url = new URL(req.url), q = url.searchParams;
    // answer from the edge cache first so repeat visits don't spend searches
    const cache = caches.default, hit = await cache.match(req);
    if (hit) return hit;
    let out;
    try {
      if (url.pathname.endsWith("/flights")) out = await flights(q, env);
      else if (url.pathname.endsWith("/hotels")) out = await hotels(q, env);
      else return send({ error: "use /flights or /hotels" }, 404);
    } catch (e) {
      return send({ error: "lookup failed" }, 502);
    }
    const res = send(out);
    ctx.waitUntil(cache.put(req, res.clone()));
    return res;
  },
};

async function serp(params, env) {
  const p = new URLSearchParams({ ...params, currency: "USD", hl: "en", api_key: env.SERPAPI_KEY });
  const r = await fetch(API + "?" + p);
  if (!r.ok) throw new Error("serpapi " + r.status);
  return r.json();
}

async function flights(q, env) {
  const j = await serp({
    engine: "google_flights", type: "2",                       // 2 = one way
    departure_id: q.get("from"), arrival_id: q.get("to"), outbound_date: q.get("date"), adults: q.get("adults") || "1",
  }, env);
  const best = (j.best_flights || j.other_flights || [])[0];
  if (!best) return { price: null };
  const mins = best.total_duration || 0;
  // Google Flights prices the whole group; the site wants one ticket
  const each = best.price / Math.max(1, +(q.get("adults") || 1));
  return {
    price: Math.round(each),
    airline: [...new Set(best.flights.map((f) => f.airline))].join(", "),
    duration: `${Math.floor(mins / 60)}h ${String(mins % 60).padStart(2, "0")}m`,
    link: j.search_metadata?.google_flights_url || null,
  };
}

async function hotels(q, env) {
  const j = await serp({
    engine: "google_hotels", q: "hotels in " + q.get("q"),
    check_in_date: q.get("checkin"), check_out_date: q.get("checkout"), adults: q.get("adults") || "2",
  }, env);
  // a typical night, not the cheapest hostel: the median of the first results that list a price
  const rates = (j.properties || []).map((p) => p.rate_per_night?.extracted_lowest).filter(Boolean).sort((a, b) => a - b);
  if (!rates.length) return { nightly: null };
  return { nightly: Math.round(rates[Math.floor(rates.length / 2)]), name: null, link: j.search_metadata?.google_hotels_url || null };
}
