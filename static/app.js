const form = document.querySelector("#vin-form");
const vinInput = document.querySelector("#vin");
const counter = document.querySelector("#counter strong");
const decodeButton = document.querySelector("#decode-button");
const clearButton = document.querySelector("#clear-button");
const loading = document.querySelector("#loading");
const message = document.querySelector("#message");
const results = document.querySelector("#results");
const marketResults = document.querySelector("#market-results");
const marketGrid = document.querySelector("#market-grid");
const marketState = document.querySelector("#market-state");
const marketSummary = document.querySelector("#market-summary");
const marketBadge = document.querySelector("#market-badge");

function normalizeVin(value) { return value.toUpperCase().replace(/[^A-HJ-NPR-Z0-9]/g, "").slice(0, 17); }
function updateInput() { vinInput.value = normalizeVin(vinInput.value); counter.textContent = vinInput.value.length; }
function showMessage(text, type) { message.textContent = text; message.className = `message ${type}`; message.hidden = false; }
function setLoading(active) { loading.hidden = !active; decodeButton.disabled = active; decodeButton.textContent = active ? "Searching…" : "Decode vehicle"; }
function clearMarket() { marketGrid.replaceChildren(); marketState.textContent = ""; marketSummary.textContent = ""; marketResults.hidden = true; }
function displayVehicle(vehicle) {
  document.querySelectorAll("[data-field]").forEach((element) => { element.textContent = vehicle?.[element.dataset.field] || "Not available"; });
  results.hidden = false;
}
function validUrl(value) {
  try { const url = new URL(value); return ["http:", "https:"].includes(url.protocol) ? url.href : null; }
  catch { return null; }
}
function addMeta(container, label, value) {
  if (value === null || value === undefined || value === "") return;
  const row = document.createElement("p");
  const name = document.createElement("span");
  name.textContent = `${label}: `;
  row.append(name, document.createTextNode(String(value)));
  container.append(row);
}
function listingCard(listing) {
  const card = document.createElement("article"); card.className = "listing-card";
  const title = document.createElement("h3"); title.textContent = listing.title || "Vehicle listing";
  const price = document.createElement("p"); price.className = "listing-price";
  price.textContent = Number.isFinite(Number(listing.price)) ? Number(listing.price).toLocaleString("en-US", { style:"currency", currency:"USD", maximumFractionDigits:0 }) : "Price unavailable";
  const metadata = document.createElement("div"); metadata.className = "listing-meta";
  addMeta(metadata, "Mileage", Number.isFinite(Number(listing.mileage)) ? `${Number(listing.mileage).toLocaleString("en-US")} miles` : null);
  addMeta(metadata, "Trim", listing.trim); addMeta(metadata, "VIN", listing.vin);
  addMeta(metadata, "Dealer", listing.dealer);
  addMeta(metadata, "Location", [listing.city, listing.state].filter(Boolean).join(", "));
  addMeta(metadata, "Distance", Number.isFinite(Number(listing.distance)) ? `${Number(listing.distance).toLocaleString("en-US", { maximumFractionDigits:1 })} miles away` : null);
  addMeta(metadata, "Source", listing.source);
  card.append(title, price, metadata);
  const href = validUrl(listing.link);
  if (href) { const link = document.createElement("a"); link.className = "listing-link"; link.textContent = "View Listing"; link.href = href; link.target = "_blank"; link.rel = "noopener noreferrer"; card.append(link); }
  return card;
}
function displayMarket(market, vehicle) {
  clearMarket(); marketResults.hidden = false;
  const search = market?.search || { year:vehicle?.year, make:vehicle?.make, model:vehicle?.model };
  marketSummary.textContent = `Searched ${[search.year, search.make, search.model].filter(Boolean).join(" ")} near ${search.zip || "the default ZIP"} within ${search.radius ?? "the configured"} miles.`;
  const cached = Boolean(market?.cached);
  marketBadge.textContent = cached ? "Cached" : market?.status === "success" ? "Live" : "Unavailable";
  marketBadge.className = `status-badge ${cached ? "cached" : market?.status === "success" ? "live" : "unavailable"}`;
  const listings = Array.isArray(market?.listings) ? market.listings.slice(0, 5) : [];
  if (cached) marketState.textContent = "Showing previously saved listings.";
  else if (market?.status === "no_results") marketState.textContent = "The VIN was decoded, but no matching vehicles for sale were found.";
  else if (market?.status === "not_configured") marketState.textContent = "VIN decoded successfully. Add a MarketCheck API key to search live inventory.";
  else if (market?.status === "service_error") marketState.textContent = "VIN decoded successfully, but current market listings are temporarily unavailable.";
  else if (market?.status === "invalid_vehicle") marketState.textContent = "VIN decoded successfully, but year, make, and model are needed to search inventory.";
  listings.forEach((listing) => marketGrid.append(listingCard(listing)));
}

vinInput.addEventListener("input", updateInput);
clearButton.addEventListener("click", () => { form.reset(); updateInput(); results.hidden = true; clearMarket(); message.hidden = true; vinInput.focus(); });
form.addEventListener("submit", async (event) => {
  event.preventDefault(); updateInput(); message.hidden = true; results.hidden = true; clearMarket();
  if (vinInput.value.length !== 17) { showMessage("Enter a complete 17-character VIN.", "error"); vinInput.focus(); return; }
  setLoading(true);
  try {
    const response = await fetch("/api/decode", { method:"POST", headers:{ "Content-Type":"application/json" }, body:JSON.stringify({ vin:vinInput.value }) });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || "The VIN could not be decoded.");
    displayVehicle(data.vehicle || data); displayMarket(data.market || { status:"not_configured", listings:[] }, data.vehicle || data);
    showMessage("Vehicle decoded and saved successfully.", "success");
    results.scrollIntoView({ behavior:"smooth", block:"nearest" });
  } catch (error) { showMessage(error instanceof TypeError ? "Network error. Check your connection and try again." : error.message, "error"); }
  finally { setLoading(false); }
});
