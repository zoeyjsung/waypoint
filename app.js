// app.js: Waypoint's trip planner.
// Loads cities.json with fetch, keeps the trip (budget, travelers, dates, items) in one object,
// works out flights and hotel nights from the order you add places in, draws the trip panel,
// the landmark card and the globe screen, and tells the viewer where to fly.
import { createViewer } from "./viewer.js";

const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const wait = (ms) => new Promise((r) => setTimeout(r, ms));
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;

// ---------- 1. data: a plain fetch of the JSON file ----------
const res = await fetch("cities.json");
const DATA = await res.json();
const cities = DATA.cities;
const cityById = (id) => cities.find((c) => c.id === id);
const landmark = (c, id) => c.landmarks.find((l) => l.id === id);
const flightBetween = (a, b) => DATA.flights.find((f) => f.between.includes(a) && f.between.includes(b) && a !== b);

// ---------- 2. the trip, saved in this browser ----------
const KEY = "waypoint-trip-v2";
const isoDay = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const addDays = (iso, n) => { const d = new Date(iso + "T12:00:00"); d.setDate(d.getDate() + n); return isoDay(d); };
const nice = (iso) => new Date(iso + "T12:00:00").toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
function freshTrip() {
  return { budget: DATA.defaultBudgetUSD, travelers: 1, items: [], home: "new-york", start: addDays(isoDay(new Date()), 45), roundTrip: true, skip: [] };
}
function loadTrip() {
  try {
    const t = JSON.parse(localStorage.getItem(KEY));
    if (t && Array.isArray(t.items)) return { ...freshTrip(), ...t };
  } catch (e) {}
  return freshTrip();
}
let trip = loadTrip();
function saveTrip() { try { localStorage.setItem(KEY, JSON.stringify(trip)); } catch (e) {} }

const usd = (n) => "$" + Math.round(n).toLocaleString("en-US");
const money = (c, amount) => new Intl.NumberFormat("en-US", { style: "currency", currency: c.currency, currencyDisplay: c.currency === "GTQ" ? "narrowSymbol" : "symbol", maximumFractionDigits: 0 }).format(amount);
const hrs = (h) => (h % 1 ? h.toFixed(1) : h) + " h";
const rooms = () => Math.ceil(trip.travelers / 2);
const findItem = (cityId, lmId) => trip.items.find((i) => i.type === "landmark" && i.city === cityId && i.id === lmId);
const skipped = (key) => trip.skip.includes(key);

// ---------- 3. the plan: places in the order you added them, flights between, nights in each ----------
// live prices (optional): a small proxy in front of a fare API, see worker.js
const live = new Map();
async function askLive(kind, params) {
  const ep = DATA.live?.endpoint; if (!ep) return null;
  const k = kind + "?" + new URLSearchParams(params);
  if (live.has(k)) return live.get(k);
  live.set(k, null);
  try {
    const r = await fetch(ep.replace(/\/$/, "") + "/" + k);
    if (r.ok) { live.set(k, await r.json()); renderTrip(); }
  } catch (e) {}
  return null;
}

function buildPlan() {
  const order = [...new Set(trip.items.map((i) => i.city))];
  const blocks = []; let date = trip.start, dayNo = 0, prev = trip.home;
  const legs = [];
  const leg = (a, b) => {
    const f = flightBetween(a, b); if (!f) return null;
    const key = `flight:${a}>${b}`, A = cityById(a), B = cityById(b);
    const L = { kind: "flight", key, a: A, b: B, f, date, skipped: skipped(key) };
    const lv = DATA.live?.endpoint ? live.get("flights?" + new URLSearchParams({ from: A.airport, to: B.airport, date, adults: trip.travelers })) : null;
    if (!lv) askLive("flights", { from: A.airport, to: B.airport, date, adults: trip.travelers });
    L.each = lv?.price ?? f.fareUSD; L.live = lv || null;
    L.cost = L.skipped ? 0 : L.each * trip.travelers;
    L.link = `https://www.kayak.com/flights/${A.airport}-${B.airport}/${date}/${trip.travelers}adults?sort=price_a`;
    legs.push(L); dayNo++; date = addDays(date, 1);
    return L;
  };
  for (const cid of order) {
    const c = cityById(cid), block = { city: c, days: [], flight: null, stay: null };
    if (cid !== prev) block.flight = leg(prev, cid);
    // days of up to hoursPerDay; expenses ride along with their city
    let day = null;
    const newDay = () => { day = { n: ++dayNo, date, items: [], hours: 0 }; block.days.push(day); date = addDays(date, 1); };
    newDay();
    for (const it of trip.items.filter((i) => i.city === cid)) {
      if (it.type === "landmark") {
        if (day.hours > 0 && day.hours + it.hours > DATA.hoursPerDay) newDay();
        day.hours += it.hours;
        // an overnight hike spills into the next days
        if (it.hours > DATA.hoursPerDay) { const extra = Math.ceil(it.hours / DATA.hoursPerDay) - 1; for (let k = 0; k < extra; k++) { day.items.push(it); newDay(); day.hours = DATA.hoursPerDay; } day.items.push(it); continue; }
      }
      day.items.push(it);
    }
    if (cid !== trip.home) {
      const nights = block.days.length, key = `stay:${cid}`, checkin = block.days[0].date, checkout = addDays(checkin, nights);
      const lv = DATA.live?.endpoint ? live.get("hotels?" + new URLSearchParams({ q: c.stay.search.replace(/-/g, " "), checkin, checkout, adults: trip.travelers })) : null;
      if (!lv) askLive("hotels", { q: c.stay.search.replace(/-/g, " "), checkin, checkout, adults: trip.travelers });
      const nightly = lv?.nightly ?? c.stay.nightlyUSD;
      block.stay = { kind: "stay", key, city: c, nights, nightly, live: lv || null, checkin, checkout, skipped: skipped(key),
        cost: skipped(key) ? 0 : nightly * nights * rooms(),
        link: `https://www.kayak.com/hotels/${c.stay.search}/${checkin}/${checkout}/${trip.travelers}adults` };
    }
    blocks.push(block); prev = cid;
  }
  let home = null;
  if (trip.roundTrip && order.length && prev !== trip.home) home = leg(prev, trip.home);
  const things = trip.items.reduce((s, it) => s + (it.type === "landmark" ? it.usdEach * trip.travelers : it.usd), 0);
  const flights = legs.reduce((s, l) => s + l.cost, 0);
  const stays = blocks.reduce((s, b) => s + (b.stay?.cost || 0), 0);
  return { blocks, legs, home, things, flights, stays, total: things + flights + stays, days: dayNo, order };
}
const total = () => buildPlan().total;

// ---------- 4. trip panel ----------
const row = (cls, name, sub, cost, key, extra = "") => `<div class="item ${cls}" ${key ? `data-key="${esc(key)}"` : ""}><span class="n">${name}<small>${sub}</small></span><span class="c">${cost}</span>${extra}</div>`;
function legRow(L) {
  if (L.skipped) return `<div class="item leg off"><span class="n">Flight ${esc(L.a.name)} to ${esc(L.b.name)}<small>Not counted</small></span><button class="btn quiet tiny" type="button" data-unskip="${esc(L.key)}">Count it</button></div>`;
  const time = L.live?.duration || L.f.time, stops = L.live ? (L.live.airline || "") : L.f.stops;
  return row("leg", `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M21 15.5v-2l-8-5V3.6a1.5 1.5 0 0 0-3 0v4.9l-8 5v2l8-2.5v5.4l-2 1.5V21l3.5-1 3.5 1v-1.6l-2-1.5V13z" fill="currentColor"/></svg>${esc(L.a.airport)} to ${esc(L.b.airport)}, ${esc(L.b.name)}`,
    `${nice(L.date)}, ${esc(time)}, ${esc(stops)}. ${L.live ? "Live fare" : "From"} ${usd(L.each)} each. <a href="${esc(L.link)}" target="_blank" rel="noopener">Check fares</a>`,
    usd(L.cost), null, `<button class="rm" type="button" data-skip="${esc(L.key)}" aria-label="Don't count this flight">&times;</button>`);
}
function stayRow(S) {
  if (S.skipped) return `<div class="item stay off"><span class="n">Stay in ${esc(S.city.name)}<small>Not counted</small></span><button class="btn quiet tiny" type="button" data-unskip="${esc(S.key)}">Count it</button></div>`;
  return row("stay", `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M3 18V6h2v7h7V8h6a3 3 0 0 1 3 3v7h-2v-2H5v2Zm5-6a2 2 0 1 1 0-4 2 2 0 0 1 0 4Z" fill="currentColor"/></svg>Stay in ${esc(S.city.name)}`,
    `${S.nights} ${S.nights === 1 ? "night" : "nights"}, ${S.live ? "live rate" : "about"} ${usd(S.nightly)} a night, ${rooms()} ${rooms() === 1 ? "room" : "rooms"}. <a href="${esc(S.link)}" target="_blank" rel="noopener">Find hotels</a>`,
    usd(S.cost), null, `<button class="rm" type="button" data-skip="${esc(S.key)}" aria-label="Don't count this stay">&times;</button>`);
}
function renderTrip() {
  const P = buildPlan(), budget = trip.budget || 0, spent = P.total, over = spent - budget;
  $("#tripMeta").textContent = P.order.length
    ? `${P.days} ${P.days === 1 ? "day" : "days"}, ${nice(trip.start)} to ${nice(addDays(trip.start, Math.max(0, P.days - 1)))}, ${trip.travelers} ${trip.travelers === 1 ? "traveler" : "travelers"}`
    : "Nothing planned yet";
  $("#spent").textContent = usd(spent);
  if (document.activeElement !== $("#budgetInput")) $("#budgetInput").value = budget;
  const pct = (n) => (budget > 0 ? Math.min(100, (n / Math.max(budget, spent)) * 100) : 0);
  $("#meterFill").style.width = pct(P.flights) + "%";
  $("#meterStay").style.width = pct(P.stays) + "%";
  $("#meterDo").style.width = pct(P.things) + "%";
  $("#meter").setAttribute("aria-valuenow", Math.round(spent)); $("#meter").setAttribute("aria-valuemax", Math.round(budget));
  const isOver = over > 0;
  document.querySelector(".budget").classList.toggle("over", isOver);
  $("#trip").classList.toggle("over", isOver);
  $("#budgetNote").textContent = isOver
    ? `Over budget by ${usd(over)}. Remove something, drop a night, or raise the budget.`
    : spent === 0 ? `${usd(budget)} for flights, hotels and things to do.` : `${usd(budget - spent)} left.`;
  $("#split").innerHTML = `<span><i class="k f"></i>Flights ${usd(P.flights)}</span><span><i class="k s"></i>Stays ${usd(P.stays)}</span><span><i class="k d"></i>Things to do ${usd(P.things)}</span>`;
  $("#handleSum").textContent = `${usd(spent)} of ${usd(budget)}`;
  $("#travelers").textContent = trip.travelers;
  if (document.activeElement !== $("#home")) $("#home").value = trip.home;
  if (document.activeElement !== $("#startDate")) $("#startDate").value = trip.start;
  $("#roundTrip").checked = trip.roundTrip;

  $("#plan").innerHTML = P.blocks.length ? P.blocks.map((b) => {
    const c = b.city;
    return (b.flight ? legRow(b.flight) : "") + (b.stay ? stayRow(b.stay) : "") + b.days.map((d) => {
      const seen = new Set();
      return `<div class="day"><h3>Day ${d.n}, ${esc(c.name)}<span>${nice(d.date)}${d.hours ? `, ${hrs(Math.min(d.hours, DATA.hoursPerDay))}` : ""}</span></h3>${d.items.map((it) => {
        const lm = it.type === "landmark" ? landmark(c, it.id) : null;
        const cont = seen.has(it.key); seen.add(it.key);
        const name = lm ? lm.name : it.name;
        const sub = lm ? hrs(it.hours) : "Expense";
        const cost = it.type === "landmark" ? it.usdEach * trip.travelers : it.usd;
        return row(lm ? "go" : "", esc(name), esc(sub), cost ? usd(cost) : "Free", it.key, `<button class="rm" type="button" data-rm="${esc(it.key)}" aria-label="Remove ${esc(name)}">&times;</button>`);
      }).join("") || `<p class="free">Free day. Click a landmark to fill it.</p>`}</div>`;
    }).join("");
  }).join("") + (P.home ? legRow(P.home) : "")
    : `<p class="empty">Pick a city on the globe, then click a landmark to add it here. Flights and hotel nights fill in as you go.</p>`;

  const ec = cur || cityById(trip.items.at(-1)?.city) || cities[0];
  $("#expCity").textContent = `Goes under ${ec.name}. Amount in US dollars, for the whole group.`;
  $("#fine").innerHTML = `Ticket prices checked November 2026, per person. Fares are the lowest one-way prices public fare pages showed on ${esc(nice(DATA.flightsCheckedOn))}; hotel rates are typical 3-star nights. Both change daily, so use the links for real prices.${DATA.live?.endpoint ? "" : ""}`;
  refreshPins();
  if (openLm) renderCard();
  if (view === "globe") renderGlobeUI();
  viewer?.setRoutes(P.legs.filter((l) => !l.skipped).map((l) => [l.a, l.b]), stripLeg ? [stripLeg.a, stripLeg.b] : null);
}

$("#plan").addEventListener("click", (e) => {
  if (e.target.closest("a")) return;
  const rm = e.target.closest("[data-rm]");
  if (rm) { trip.items = trip.items.filter((i) => i.key !== rm.dataset.rm); saveTrip(); renderTrip(); return; }
  const sk = e.target.closest("[data-skip]");
  if (sk) { trip.skip.push(sk.dataset.skip); saveTrip(); renderTrip(); return; }
  const un = e.target.closest("[data-unskip]");
  if (un) { trip.skip = trip.skip.filter((k) => k !== un.dataset.unskip); saveTrip(); renderTrip(); return; }
  const r = e.target.closest(".item.go");
  if (!r) return;
  const it = trip.items.find((i) => i.key === r.dataset.key);
  if (!it) return;
  const c = cityById(it.city), lm = landmark(c, it.id);
  if (cur && cur.id === c.id && view === "city") openCard(lm);
  else goCity(c.id).then(() => openCard(lm));
});
$("#budgetInput").addEventListener("input", (e) => { trip.budget = Math.max(0, +e.target.value || 0); saveTrip(); renderTrip(); });
$("#travLess").addEventListener("click", () => { trip.travelers = Math.max(1, trip.travelers - 1); saveTrip(); renderTrip(); });
$("#travMore").addEventListener("click", () => { trip.travelers = Math.min(12, trip.travelers + 1); saveTrip(); renderTrip(); });
$("#home").innerHTML = cities.map((c) => `<option value="${esc(c.id)}">${esc(c.name)} (${esc(c.airport)})</option>`).join("");
$("#home").addEventListener("change", (e) => { trip.home = e.target.value; saveTrip(); renderTrip(); });
$("#startDate").addEventListener("change", (e) => { if (e.target.value) { trip.start = e.target.value; saveTrip(); renderTrip(); } });
$("#roundTrip").addEventListener("change", (e) => { trip.roundTrip = e.target.checked; saveTrip(); renderTrip(); });
$("#expense").addEventListener("submit", (e) => {
  e.preventDefault();
  const name = $("#expName").value.trim(), amt = +$("#expAmt").value;
  if (!name || !(amt >= 0)) return;
  const c = cur || cityById(trip.items.at(-1)?.city) || cities[0];
  trip.items.push({ key: "x" + Date.now(), type: "expense", city: c.id, name, usd: amt });
  $("#expName").value = ""; $("#expAmt").value = "";
  saveTrip(); renderTrip();
});
$("#tripHandle").addEventListener("click", () => {
  const open = $("#trip").classList.toggle("openSheet");
  $("#tripHandle").setAttribute("aria-expanded", open ? "true" : "false");
});

// ---------- 5. landmark card ----------
let openLm = null, cardHours = 1;
function openCard(lm) {
  openLm = lm;
  cardHours = findItem(cur.id, lm.id)?.hours ?? lm.hours;
  renderCard();
  $("#card").hidden = false;
  document.body.classList.add("cardOpen");
  viewer.focusLandmark(lm);
  refreshPins();
}
function closeCard() { openLm = null; $("#card").hidden = true; document.body.classList.remove("cardOpen"); refreshPins(); }
function renderCard() {
  const lm = openLm, c = cur, added = findItem(c.id, lm.id);
  const eachUSD = lm.price * c.usdPerUnit;
  const groupUSD = eachUSD * trip.travelers;
  const now = total();
  // what the whole trip costs with this landmark in it, flights and nights included
  const was = trip.items;
  trip.items = added ? was.map((i) => (i === added ? { ...i, hours: cardHours } : i))
    : was.concat({ key: "probe", type: "landmark", city: c.id, id: lm.id, hours: cardHours, usdEach: eachUSD });
  const after = total(); trip.items = was;
  const over = after - trip.budget, extra = after - now;
  const priceBig = lm.price ? money(c, lm.price) : "Free";
  const priceSmall = lm.price
    ? (c.currency === "USD" ? "per person" : `about ${usd(eachUSD)} per person`)
    : lm.priceNote.replace(/^Free,?\s*/, "") || "no ticket needed";
  const afterLine = added && Math.abs(extra) < 0.5 ? `Already in your plan. Trip total ${usd(now)}.`
    : over > 0 ? `This puts the trip ${usd(over)} over budget.`
    : `Trip total after this: ${usd(after)} of ${usd(trip.budget)}${extra > groupUSD + 0.5 ? `, including ${usd(extra - groupUSD)} for the flights and nights it adds` : ""}.`;
  $("#card").innerHTML = `
    <div class="top"><div><span class="kind">${esc(lm.kind)}</span><h2 id="card-name">${esc(lm.name)}</h2>${lm.localName && lm.localName !== lm.name ? `<p class="local">${esc(lm.localName)}</p>` : ""}</div>
      <button class="x" type="button" id="cardClose" aria-label="Close">&times;</button></div>
    <p class="about">${esc(lm.about)}</p>
    <div class="facts">
      <div class="fact"><span>Time here</span>
        <div class="stepper"><button type="button" id="hLess" aria-label="Less time">&minus;</button><output id="hOut">${hrs(cardHours)}</output><button type="button" id="hMore" aria-label="More time">+</button></div></div>
      <div class="fact"><span>Ticket</span><b>${esc(priceBig)}</b><small>${esc(priceSmall)}</small></div>
    </div>
    <p class="after ${over > 0 ? "over" : ""}">${esc(trip.travelers > 1 && lm.price ? `${trip.travelers} travelers, ${usd(groupUSD)} together. ` : "")}${esc(afterLine)}</p>
    <div class="cardBtns">${added
      ? `<button class="btn solid" type="button" id="cardSave" ${added.hours === cardHours ? "disabled" : ""}>${added.hours === cardHours ? "In your plan" : "Update time"}</button><button class="btn quiet" type="button" id="cardRemove">Remove</button>`
      : `<button class="btn solid" type="button" id="cardAdd">Add to day plan</button>`}</div>
    ${lm.source ? `<p class="source">Price from <a href="${esc(lm.source)}" target="_blank" rel="noopener">${esc(new URL(lm.source).hostname.replace(/^www\./, ""))}</a></p>` : ""}`;
}
$("#card").addEventListener("click", (e) => {
  const id = e.target.closest("button")?.id;
  if (!id || !openLm) return;
  const lm = openLm, c = cur;
  if (id === "cardClose") return closeCard();
  if (id === "hLess") cardHours = Math.max(0.5, cardHours - 0.5);
  if (id === "hMore") cardHours = Math.min(24, cardHours + 0.5);
  if (id === "cardAdd") trip.items.push({ key: c.id + ":" + lm.id, type: "landmark", city: c.id, id: lm.id, hours: cardHours, usdEach: lm.price * c.usdPerUnit });
  if (id === "cardSave") findItem(c.id, lm.id).hours = cardHours;
  if (id === "cardRemove") trip.items = trip.items.filter((i) => !(i.type === "landmark" && i.city === c.id && i.id === lm.id));
  if (id === "hLess" || id === "hMore") { renderCard(); return; }
  saveTrip(); renderTrip();
});
addEventListener("keydown", (e) => { if (e.key === "Escape" && openLm) closeCard(); });

// ---------- 6. pins (HTML labels that follow 3D points) ----------
let pins = [], pinsOn = false;
function buildPins() {
  const box = $("#pins");
  if (view === "globe") {
    pins = cities.map((c) => ({ c, world: true }));
    box.innerHTML = cities.map((c) => `<button class="pin city" type="button" data-pick="${esc(c.id)}">${esc(c.name)}</button>`).join("");
  } else if (view === "city") {
    pins = cur.landmarks.map((lm) => ({ lm, point: viewer.v3(lm.pin) }));
    box.innerHTML = cur.landmarks.map((lm) => `<button class="pin" type="button" data-lm="${esc(lm.id)}" aria-label="${esc(lm.name)}">${esc(lm.name)}</button>`).join("");
  } else { pins = []; box.innerHTML = ""; }
  [...box.children].forEach((el, i) => { pins[i].el = el; });
  refreshPins();
}
function refreshPins() {
  for (const p of pins) {
    if (p.c) { p.el.classList.toggle("open", sel === p.c); continue; }
    if (!cur) continue;
    p.el.classList.toggle("added", !!findItem(cur.id, p.lm.id));
    p.el.classList.toggle("open", openLm === p.lm);
  }
}
function placePins() {
  const box = $("#pins");
  box.style.opacity = pinsOn ? 1 : 0;
  box.style.pointerEvents = pinsOn ? "" : "none";
  if (!pinsOn) return;
  const top = view === "globe" ? 90 : 120;
  for (const p of pins) {
    const s = p.c ? viewer.project(viewer.cityPoint(p.c), true) : viewer.project(p.point, false);
    if (!s) { p.el.style.visibility = "hidden"; continue; }
    p.el.style.visibility = "";
    // keep labels on screen: clear of the places bar, the trip panel and the bottom line
    const x = Math.min(Math.max(s.x, 90), innerWidth - panelWidth() - 90);
    const y = Math.min(Math.max(s.y, top), innerHeight - 80);
    p.el.style.transform = `translate3d(${x.toFixed(1)}px, ${y.toFixed(1)}px, 0) translate(-50%, calc(-100% - 18px))`;
  }
}
$("#pins").addEventListener("click", (e) => {
  const b = e.target.closest(".pin"); if (!b) return;
  if (b.dataset.pick) pick(cityById(b.dataset.pick));
  if (b.dataset.lm) openCard(landmark(cur, b.dataset.lm));
});

// ---------- 7. the globe screen: big city name behind the planet, flight strip along the bottom ----------
let sel = null, stripLeg = null;
function origin() {
  const order = [...new Set(trip.items.map((i) => i.city))];
  return cityById(order.at(-1)) || cityById(trip.home);
}
function renderGlobeUI() {
  const c = sel || cities[0];
  const t = new Intl.DateTimeFormat("en-US", { hour: "numeric", minute: "2-digit", timeZone: c.timeZone }).format(new Date());
  $("#gName").textContent = c.name; $("#gGhost").textContent = c.name;
  document.documentElement.style.setProperty("--len", Math.max(6, c.name.length));
  $("#gKick").textContent = c.name === c.country ? `${t} there now` : `${c.country}, ${t} there now`;
  $("#gGo").setAttribute("aria-label", `Fly in to ${c.name}`);
  $("#gGoLabel").textContent = `Fly in`;
  const o = origin(), f = o && o !== c ? flightBetween(o.id, c.id) : null;
  stripLeg = f ? { a: o, b: c, f } : null;
  $("#sFrom").textContent = o ? o.name : ""; $("#sFromSub").textContent = o ? o.airport : "";
  $("#sTo").textContent = c.name; $("#sToSub").textContent = c.airport;
  $("#strip").classList.toggle("same", !f);
  $("#sMeta").innerHTML = f
    ? `${esc(f.time)}, ${esc(f.stops.toLowerCase())}, one way from ${usd(f.fareUSD)}`
    : (o === c ? (trip.items.length ? "You're already here on this trip" : "Your trip starts here") : "");
}
function pick(c, fly = true) {
  sel = c; viewer.highlight(c.id); viewer.setAutoRotate(false);
  renderGlobeUI(); refreshPins(); renderTrip();
  if (fly) viewer.flyGlobe(c.lat, c.lon, GLOBE_DIST, 1.1);
}
$("#gPrev").addEventListener("click", () => pick(cities[(cities.indexOf(sel || cities[0]) - 1 + cities.length) % cities.length]));
$("#gNext").addEventListener("click", () => pick(cities[(cities.indexOf(sel || cities[0]) + 1) % cities.length]));
$("#gGo").addEventListener("click", () => goCity((sel || cities[0]).id));
async function runStrip(dur) {
  const prog = $("#sProg"), pl = $("#sPlane");
  prog.style.transition = pl.style.transition = "none"; prog.style.width = "0%"; pl.style.left = "0%";
  prog.getBoundingClientRect();
  prog.style.transition = pl.style.transition = `width ${dur}s cubic-bezier(.65,0,.35,1), left ${dur}s cubic-bezier(.65,0,.35,1)`;
  prog.style.width = "100%"; pl.style.left = "100%";
}

// ---------- 8. places bar and the line along the bottom ----------
let view = "intro", cur = null, busy = false;
const GLOBE_DIST = 4.1;
function renderChrome() {
  const here = view === "city" ? cur.id : "globe";
  document.body.dataset.view = view;
  $("#pills").innerHTML = [`<button class="pill" type="button" data-go="globe" aria-current="${here === "globe"}">Globe</button>`]
    .concat(cities.map((c) => `<button class="pill" type="button" data-go="${esc(c.id)}" aria-current="${here === c.id}">${esc(c.name)}</button>`)).join("");
  if (view === "city") {
    const next = cities[(cities.indexOf(cur) + 1) % cities.length];
    $("#where").innerHTML = `<span class="name">${esc(cur.name)}</span><span class="muted" id="clock"></span>
      <button class="btn quiet" type="button" data-go="globe">Globe</button>
      <button class="btn solid" type="button" data-go="${esc(next.id)}">Fly to ${esc(next.name)}</button>`;
    tick();
  } else {
    $("#where").innerHTML = "";
    renderGlobeUI();
  }
}
function tick() {
  if (view === "globe") return renderGlobeUI();
  const el = $("#clock"); if (!el || !cur) return;
  const t = new Intl.DateTimeFormat("en-US", { hour: "numeric", minute: "2-digit", timeZone: cur.timeZone }).format(new Date());
  el.textContent = `${t} there now`;
}
setInterval(tick, 20000);
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-go]"); if (!b) return;
  const go = b.dataset.go;
  if (go === "globe") toGlobe(); else goCity(go);
});
$("#brand").addEventListener("click", () => toGlobe());
$("#zin").addEventListener("click", () => viewer.zoom(0.7));
$("#zout").addEventListener("click", () => viewer.zoom(1.4));
$("#reset").addEventListener("click", () => { closeCard(); viewer.resetView(); });

// ---------- 9. moving between places ----------
async function veil(text, small) {
  $("#veilText").innerHTML = esc(text) + (small ? `<small>${esc(small)}</small>` : "");
  $("#veil").classList.add("on");
  await wait(reduceMotion ? 150 : 460);
}
function unveil() { $("#veil").classList.remove("on"); }
function setHash(h) { if (location.hash.slice(1) !== h) { ignoreHash = true; location.hash = h; } }
let ignoreHash = false;
function panelWidth() { return innerWidth > 760 ? 352 + 16 : 0; }

function startApp() {
  if (view !== "intro" || !viewer) return;
  view = "globe";
  document.body.classList.remove("intro");
  document.body.dataset.glass = "dark";
  scrollTo(0, 0);
  viewer.useGlobe();
  viewer.setPanel(panelWidth());
  viewer.setAutoRotate(true);
  sel = origin(); viewer.highlight(sel.id);
  renderChrome(); buildPins(); renderTrip(); pinsOn = true;
  viewer.flyGlobe(sel.lat, sel.lon, GLOBE_DIST, 1.6);
  if (!location.hash) setHash("globe");
}

async function toGlobe() {
  if (busy || view === "globe") return;
  busy = true; closeCard(); pinsOn = false;
  const from = cur;
  await veil("Globe");
  viewer.useGlobe(from.lat, from.lon, 1.5);
  view = "globe"; cur = null; sel = from; viewer.highlight(from.id); document.body.dataset.glass = "dark";
  renderChrome(); buildPins(); renderTrip();
  unveil();
  await viewer.flyGlobe(from.lat, from.lon, GLOBE_DIST, 1.1);
  pinsOn = true; busy = false; setHash("globe");
}

async function goCity(id) {
  const c = cityById(id);
  if (!c || busy || (view === "city" && cur === c)) return;
  if (view === "intro") startApp();
  busy = true; closeCard(); pinsOn = false;
  viewer.preload(c);
  if (view === "city") {
    // fly city to city: rise out to the globe, cross over with the plane on the route, drop into the next one
    const from = cur;
    await veil(`Leaving ${from.name}`);
    viewer.useGlobe(from.lat, from.lon, 1.5);
    view = "globe"; document.body.dataset.glass = "dark"; cur = null; sel = c; viewer.highlight(c.id);
    renderChrome();
    const f = flightBetween(from.id, c.id);
    stripLeg = f ? { a: from, b: c, f } : null;
    $("#sFrom").textContent = from.name; $("#sFromSub").textContent = from.airport;
    $("#strip").classList.toggle("same", !f);
    if (f) $("#sMeta").innerHTML = `${esc(f.time)}, ${esc(f.stops.toLowerCase())}, one way from ${usd(f.fareUSD)}`;
    buildPins(); renderTrip();
    unveil();
    runStrip(2.6);
    await viewer.flyGlobe(c.lat, c.lon, 1.45, 2.6, true);
  } else {
    sel = c; renderGlobeUI();
    viewer.setRoutes(buildPlan().legs.filter((l) => !l.skipped).map((l) => [l.a, l.b]), stripLeg ? [stripLeg.a, stripLeg.b] : null);
    runStrip(1.6);
    await viewer.flyGlobe(c.lat, c.lon, 1.45, 1.6, !!stripLeg);
  }
  await veil(c.name, `${c.hour}, ${c.country}`);
  await viewer.enterCity(c, (f) => { $("#veilText").querySelector("small").textContent = `Loading the scene, ${Math.round(f * 100)}%`; }, () => {
    view = "city"; cur = c; document.body.dataset.glass = c.glass;
    renderChrome(); buildPins(); renderTrip(); unveil();
  });
  pinsOn = true; busy = false; setHash(c.id);
}

addEventListener("hashchange", () => {
  if (ignoreHash) { ignoreHash = false; return; }
  const h = location.hash.slice(1);
  if (cityById(h)) goCity(h); else if (h === "globe") { if (view === "intro") startApp(); else toGlobe(); }
});
addEventListener("resize", () => viewer?.setPanel(view === "intro" ? 0 : panelWidth()));

// ---------- 10. scroll intro: you look out of a plane window, then the window flies past ----------
const introStage = $(".introStage");
function introProgress() {
  const max = $("#intro").offsetHeight - innerHeight;
  return Math.min(1, Math.max(0, scrollY / max));
}
function onScroll() {
  if (view !== "intro") return;
  const p = introProgress();
  introStage.style.setProperty("--p", p.toFixed(4));
  viewer?.setIntro(p);
  if (p >= 0.995) startApp();
}
addEventListener("scroll", onScroll, { passive: true });
$("#start").addEventListener("click", () => {
  if (reduceMotion) return startApp();
  const p0 = introProgress(), t0 = performance.now();
  const step = (now) => {
    const t = Math.min(1, (now - t0) / 1400), p = p0 + (1 - p0) * (1 - (1 - t) ** 3);
    introStage.style.setProperty("--p", p.toFixed(4)); viewer?.setIntro(p);
    if (t < 1) requestAnimationFrame(step); else startApp();
  };
  requestAnimationFrame(step);
});

// ---------- 11. start ----------
let viewer = null;
try {
  viewer = await createViewer($("#stage"), DATA, { onFrame: placePins, onUserMove: () => {}, globeDist: GLOBE_DIST });
} catch (err) {
  console.error(err);
  $("#veilText").textContent = "This browser could not start the 3D view. Try Chrome or Safari on a laptop.";
  $("#veil").classList.add("on");
}
renderTrip();
const first = location.hash.slice(1);
if (viewer && (first === "globe" || cityById(first))) {
  startApp();
  if (cityById(first)) goCity(first);
}
