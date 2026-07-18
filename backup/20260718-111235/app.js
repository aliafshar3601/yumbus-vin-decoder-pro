const form = document.querySelector("#vin-form");
const vinInput = document.querySelector("#vin");
const counter = document.querySelector("#counter strong");
const decodeButton = document.querySelector("#decode-button");
const clearButton = document.querySelector("#clear-button");
const loading = document.querySelector("#loading");
const message = document.querySelector("#message");
const results = document.querySelector("#results");

function normalizeVin(value) { return value.toUpperCase().replace(/[^A-HJ-NPR-Z0-9]/g, "").slice(0, 17); }
function updateInput() { vinInput.value = normalizeVin(vinInput.value); counter.textContent = vinInput.value.length; }
function showMessage(text, type) { message.textContent = text; message.className = `message ${type}`; message.hidden = false; }
function setLoading(active) { loading.hidden = !active; decodeButton.disabled = active; decodeButton.textContent = active ? "Decoding…" : "Decode vehicle"; }
function displayVehicle(vehicle) {
  document.querySelectorAll("[data-field]").forEach((element) => { element.textContent = vehicle[element.dataset.field] || "Not available"; });
  results.hidden = false; results.scrollIntoView({ behavior: "smooth", block: "nearest" });
}
vinInput.addEventListener("input", updateInput);
clearButton.addEventListener("click", () => { form.reset(); updateInput(); results.hidden = true; message.hidden = true; vinInput.focus(); });
form.addEventListener("submit", async (event) => {
  event.preventDefault(); updateInput(); message.hidden = true; results.hidden = true;
  if (vinInput.value.length !== 17) { showMessage("Enter a complete 17-character VIN.", "error"); vinInput.focus(); return; }
  setLoading(true);
  try {
    const response = await fetch("/api/decode", { method:"POST", headers:{ "Content-Type":"application/json" }, body:JSON.stringify({ vin:vinInput.value }) });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || "The VIN could not be decoded.");
    displayVehicle(data.vehicle); showMessage("Vehicle decoded and saved successfully.", "success");
  } catch (error) { showMessage(error instanceof TypeError ? "Network error. Check your connection and try again." : error.message, "error"); }
  finally { setLoading(false); }
});
