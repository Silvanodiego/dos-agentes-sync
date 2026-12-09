"use strict";

const screen = document.querySelector("#screen");
const notice = document.querySelector("#notice");
const dialog = document.querySelector("#item-dialog");
const peso = new Intl.NumberFormat("es-AR", {style: "currency", currency: "ARS", maximumFractionDigits: 2, minimumFractionDigits: 0});
const number = new Intl.NumberFormat("es-AR", {maximumFractionDigits: 6});
const calendar = new Intl.DateTimeFormat("es-AR", {weekday: "long", day: "numeric", month: "long", timeZone: "UTC"});
const mendoza = new Intl.DateTimeFormat("en-CA", {dateStyle: "short", timeZone: "America/Argentina/Mendoza"});
const places = ["Heladera", "Freezer", "Alacena"];
const units = ["g", "kg", "ml", "l", "unidades", "plantas", "cajas", "botellas"];
const tabNames = ["hoy", "stock", "tickets", "sabado", "domingo"];
let activeTab;
let navRevision = 0;
let ticketSelection = [];
let noticeTimer;

const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (character) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
})[character]);
const money = (value) => value == null ? "Sin precio" : peso.format(value);
const singularUnit = { unidades: "unidad", plantas: "planta", cajas: "caja", botellas: "botella" };
const quantity = (value, unit) => `${number.format(value)} ${esc(value === 1 ? (singularUnit[unit] ?? unit) : unit)}`;
const dateText = (value) => calendar.format(new Date(`${value}T12:00:00Z`));
const today = () => mendoza.format(new Date());
const option = (value, label = value) => `<option value="${esc(value)}">${esc(label)}</option>`;
const hero = (title, subtitle) => `<header class="hero"><h1>${title}</h1><p>${subtitle}</p></header>`;
const uid = () => globalThis.crypto.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(36).slice(2)}`;

async function api(path, method = "GET", body) {
  const response = await fetch(`/api/${path}`, {
    method,
    ...(body && {headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)}),
  });
  if (!response.ok) {
    const {detail} = await response.json().catch(() => ({}));
    throw new Error(typeof detail === "string" ? detail : "Revisá las cantidades, los precios y los campos requeridos.");
  }
  return response.json();
}

function message(text, error = false) {
  clearTimeout(noticeTimer);
  notice.textContent = text;
  notice.classList.toggle("error", error);
  notice.hidden = false;
  if (!error) noticeTimer = setTimeout(() => { notice.hidden = true; }, 4500);
}

function failure(error) {
  message(error instanceof TypeError ? "No hay conexión con Piloto Comidas. Probá de nuevo al volver a conectarte." : error.message, true);
}

async function busy(control, task) {
  if (control.disabled) return;
  control.disabled = true;
  try {
    await task();
  } catch (error) {
    failure(error);
  } finally {
    control.disabled = false;
  }
}

function showDashboard({date, gym, weekly_eggs: eggs, budget: b, meals, quick}) {
  document.querySelector("#today-label").textContent = dateText(date);
  const mealList = meals.map((meal, index) => `
    <article class="meal">
      <span class="meal-mark" aria-hidden="true">${["☕", "▤", "◒", "☾"][index]}</span>
      <div><span class="label muted">${esc(meal.label)}</span><h3>${esc(meal.title)}</h3>
        <p class="muted">${meal.ingredients.map((item) => `${quantity(item.quantity, item.unit)} ${esc(item.name)}`).join(" · ")}</p>
      </div>
      <button type="button" class="${meal.consumed ? "quiet" : "primary"}" data-consume="${esc(meal.id)}" ${meal.consumed ? "disabled" : ""}>${meal.consumed ? "Registrado" : "Consumí"}</button>
    </article>`).join("");
  const metrics = [
    ["Caja de hoy", b.cash_today], ["Caja del mes", b.cash_month],
    ["Costo amortizado hoy", b.amortized_daily], ["Promedio diario amortizado", b.amortized_average],
    ["Mascotas y Otros hoy", b.pets_today], ["Mascotas y Otros semanal", b.pets_week],
  ];
  screen.innerHTML = hero("Hoy", "Comidas, consumo y presupuesto de Santa Rosa.") + `
    <div class="layout"><div class="stack">
      <section class="panel"><div class="panel-head"><h2>Menú del día</h2></div><div class="meals">${mealList}</div></section>
      <section class="panel">
        <div class="panel-head"><h2>Consumo rápido</h2></div>
        <div class="controls">${quick.map((item) => `<button type="button" data-consume="${esc(item.id)}" ${item.consumed ? "disabled" : ""}>${item.consumed ? "Registrado · " : "−"}${esc(item.label)}</button>`).join("")}</div>
      </section>
    </div><div class="stack">
      <section class="panel budget">
        <div class="panel-head"><h2>Caja semanal de comida</h2><span class="tag">${money(b.remaining)} de saldo</span></div>
        <p class="budget-total">${money(b.cash_week)} <span>de ${money(b.weekly_limit)}</span></p>
        <progress value="${Math.min(b.cash_week, b.weekly_limit)}" max="${b.weekly_limit}" aria-label="Comida gastada en la semana"></progress>
        <p class="muted">Semana desde el ${dateText(b.cycle_start)} · Tope ${money(b.daily_limit)}/día y ${money(b.monthly_limit)}/mes</p>
        <dl class="totals">${metrics.map(([label, value]) => `<div><dt>${label}</dt><dd>${money(value)}</dd></div>`).join("")}</dl>
      </section>
      <section class="panel">
        <h2>Modo Gimnasio</h2>
        <label class="switch">Refuerzo martes, jueves y sábado <input id="gym" type="checkbox" role="switch" ${gym ? "checked" : ""}></label>
        <p class="muted">El menú semanal prevé ${eggs} huevos.</p>
      </section>
    </div></div>`;
  for (const button of screen.querySelectorAll("[data-consume]")) {
    button.addEventListener("click", () => busy(button, async () => {
      await api("consume", "POST", {action: button.dataset.consume, request_id: uid()});
      if (activeTab === "hoy") await render(false);
      message("Consumo registrado.");
    }));
  }
  const gymInput = screen.querySelector("#gym");
  gymInput.addEventListener("change", () => busy(gymInput, async () => {
    try {
      await api("gym", "PUT", {enabled: gymInput.checked});
    } catch (error) {
      gymInput.checked = !gymInput.checked;
      throw error;
    }
    if (activeTab === "hoy") await render(false);
  }));
}

function showStock(products) {
  screen.innerHTML = hero("Inventario", "Lo que tenés para cocinar y lo que conviene usar primero.") + `
    <div class="stack">${places.map((place) => {
      const items = products.filter((item) => item.location === place)
        .sort((a, b) => Number(b.priority) - Number(a.priority) || a.name.localeCompare(b.name, "es"));
      return `<section class="panel"><div class="panel-head"><h2>${place}</h2><span class="muted">${items.length} insumos</span></div>
        <div>${items.map((item) => `<article class="record"><div>
          <h3>${esc(item.name)} ${item.priority ? '<span class="tag">Usar primero</span>' : ""}</h3>
          <p>${quantity(item.quantity, item.unit)} <span class="muted">· ${money(item.unit_price)}${item.unit_price == null ? "" : ` / ${esc(item.unit)}`}</span></p>
          ${item.priority_quantity ? `<small>${quantity(item.priority_quantity, item.unit)} con prioridad</small>` : ""}
          ${item.category === "other" ? '<small>Mascotas y Otros</small>' : ""}
        </div><button type="button" data-stock="${esc(item.id)}" aria-label="Ajustar ${esc(item.name)}">Ajustar</button></article>`).join("") || '<p class="muted">Todavía no hay insumos en esta ubicación.</p>'}</div>
      </section>`;
    }).join("")}</div>`;
  for (const button of screen.querySelectorAll("[data-stock]")) {
    button.addEventListener("click", () => showStockEditor(products.find((item) => item.id === button.dataset.stock)));
  }
}

function showStockEditor(item) {
  dialog.innerHTML = `<form id="stock-form">
    <div class="panel-head"><h2>${esc(item.name)}</h2><button class="quiet" type="button" id="close-stock">Cerrar</button></div>
    <p class="muted">Stock actual de ${quantity(item.quantity, item.unit)}.</p>
    <div class="form-grid">
      <label>Ubicación<select name="location">${places.map((place) => option(place)).join("")}</select></label>
      <label>Ajuste en ${esc(item.unit)}<input name="delta" type="number" step="any" inputmode="decimal" value="0"></label>
    </div>
    <div class="controls"><button type="button" data-delta="-1" aria-label="Restar una unidad de medida">−1</button><button type="button" data-delta="1" aria-label="Sumar una unidad de medida">+1</button></div>
    <label class="check"><input name="priority" type="checkbox" ${item.priority ? "checked" : ""}> Usar primero</label>
    <button class="primary" type="submit">Guardar ajuste</button>
  </form><h3 class="history-head">Historial de precios</h3><div id="price-history"><p class="muted">Cargando…</p></div>`;
  const form = dialog.querySelector("form");
  form.elements.location.value = item.location;
  dialog.querySelector("#close-stock").onclick = () => dialog.close();
  for (const button of form.querySelectorAll("[data-delta]")) {
    button.onclick = () => { form.elements.delta.value = Number(form.elements.delta.value) + Number(button.dataset.delta); };
  }
  const history = dialog.querySelector("#price-history");
  api(`inventory/${encodeURIComponent(item.id)}/prices`).then((prices) => {
    history.innerHTML = prices.length ? `<ul>${prices.map((price) => `<li>${dateText(price.date)} · ${money(price.unit_price)} / ${esc(item.unit)}</li>`).join("")}</ul>` : '<p class="muted">Todavía no hay precios registrados.</p>';
  }).catch(() => { history.textContent = "No se pudo cargar el historial."; });
  form.onsubmit = (event) => {
    event.preventDefault();
    busy(form.querySelector('[type="submit"]'), async () => {
      const body = {location: form.elements.location.value, delta: Number(form.elements.delta.value)};
      if (form.elements.priority.checked !== item.priority) body.priority = form.elements.priority.checked;
      await api(`inventory/${encodeURIComponent(item.id)}`, "PATCH", body);
      dialog.close();
      if (activeTab === "stock") await render(false);
      message("Inventario actualizado.");
    });
  };
  dialog.showModal();
}

function showTickets(products) {
  screen.innerHTML = hero("Compras", "Registrá los ítems del ticket y sumalos al inventario.") + `
    <div class="layout"><form id="ticket" class="panel">
      <div class="panel-head"><h2>Cargar ticket</h2></div>
      <label class="ticket-date">Fecha de compra<input name="date" type="date" value="${today()}" max="${today()}" required></label>
      <div id="ticket-rows"></div>
      <div class="controls push"><button type="button" id="add-row">Agregar ítem</button><button type="submit" class="primary">Guardar ticket</button></div>
    </form><aside class="panel stack"><h2>Total del ticket</h2>
      <p>Comida <strong id="total-food">${money(0)}</strong></p>
      <p>Mascotas y Otros <strong id="total-other">${money(0)}</strong></p>
      <p class="muted">Marcá el stock multi-semana para repartir su costo entre los días que cubre. El importe completo se registra el día de la compra.</p>
    </aside></div>`;
  const form = screen.querySelector("#ticket");
  const container = form.querySelector("#ticket-rows");
  let requestId = uid();
  function updateTotals() {
    const totals = {food: 0, other: 0};
    for (const row of container.children) totals[row.querySelector('[name="category"]').value] += Number(row.querySelector('[name="total"]').value);
    for (const [category, total] of Object.entries(totals)) screen.querySelector(`#total-${category}`).textContent = money(total);
    for (const button of container.querySelectorAll(".remove-row")) button.hidden = container.children.length === 1;
  }
  function addRow(preset) {
    const row = document.querySelector("#ticket-template").content.firstElementChild.cloneNode(true);
    const fields = Object.fromEntries([...row.querySelectorAll("[name]")].map((field) => [field.name, field]));
    fields.product_id.innerHTML = option("", "Elegí un insumo") + products.map((item) => option(item.id, item.name)).join("") + option("__new", "Agregar producto nuevo");
    const chooseProduct = () => {
      const selected = products.find((item) => item.id === fields.product_id.value);
      const isNew = fields.product_id.value === "__new";
      for (const field of row.querySelectorAll(".new-product")) field.hidden = !isNew;
      fields.name.required = isNew;
      const compatible = selected ? units.filter((unit) => unit === selected.unit ||
        (["g", "kg"].includes(unit) && ["g", "kg"].includes(selected.unit)) ||
        (["ml", "l"].includes(unit) && ["ml", "l"].includes(selected.unit))) : units;
      fields.unit.innerHTML = compatible.map((unit) => option(unit)).join("");
      fields.category.disabled = Boolean(selected);
      if (selected) {
        fields.category.value = selected.category;
        fields.unit.value = selected.unit;
      }
      allowAdvance();
      updateTotals();
    };
    function allowAdvance() {
      fields.multiweek.disabled = fields.category.value !== "food";
      if (fields.multiweek.disabled) fields.multiweek.checked = false;
      row.querySelector(".allocation").hidden = !fields.multiweek.checked;
    }
    container.append(row);
    if (preset) {
      fields.product_id.value = preset.id;
      fields.quantity.value = preset.quantity;
    }
    chooseProduct();
    fields.product_id.addEventListener("change", chooseProduct);
    fields.category.addEventListener("change", allowAdvance);
    fields.multiweek.addEventListener("change", allowAdvance);
    row.querySelector(".remove-row").onclick = () => { row.remove(); updateTotals(); };
  }
  const presets = ticketSelection;
  ticketSelection = [];
  for (const preset of presets.length ? presets : [null]) addRow(preset);
  form.querySelector("#add-row").onclick = () => addRow();
  form.oninput = updateTotals;
  form.onsubmit = (event) => {
    event.preventDefault();
    busy(form.querySelector('[type="submit"]'), async () => {
      const items = [...container.children].map((row) => {
        const get = (name) => row.querySelector(`[name="${name}"]`);
        const id = get("product_id").value;
        const item = {category: get("category").value, unit: get("unit").value,
          quantity: Number(get("quantity").value), total: get("total").value, multiweek: get("multiweek").checked};
        if (id === "__new") Object.assign(item, {name: get("name").value, location: get("location").value});
        else item.product_id = id;
        if (item.multiweek && get("days").value) item.days = Number(get("days").value);
        return item;
      });
      await api("purchases", "POST", {items, date: form.elements.date.value, request_id: requestId});
      requestId = uid();
      if (activeTab === "tickets") await render(false);
      message("Ticket guardado. El stock y los precios se actualizaron.");
    });
  };
}

function showShopping(data) {
  const checkedItems = new Set(data.items.filter((item) => item.checked).map((item) => item.id));
  screen.innerHTML = hero("Lista del sábado", `Compra de la mañana · Del ${dateText(data.start)} al ${dateText(data.end)}`) + `
    <div class="layout"><section class="panel"><div class="panel-head"><h2>Faltantes de la semana</h2>
      <button class="primary" id="buy-checked" type="button" ${checkedItems.size ? "" : "disabled"}>Cargar seleccionados</button></div>
      <div>${data.items.map((item) => `<article class="record">
        <label class="check shop-check"><input type="checkbox" data-shop="${esc(item.id)}" ${item.checked ? "checked" : ""}>
          <span><strong>${esc(item.name)}</strong><small>Faltan ${quantity(item.quantity, item.unit)} · Disponible al inicio ${quantity(item.projected_stock, item.unit)}</small></span>
        </label><span class="tag">${money(item.estimated)}</span></article>`).join("") || "<p>El stock cubre el menú de la semana.</p>"}</div>
    </section><aside class="panel stack">
      <h2>Presupuesto de compra</h2>
      <p>Estimado con precios conocidos <strong>${money(data.estimated)}</strong></p>
      <p>Saldo semanal <strong>${money(data.remaining)}</strong></p>
      ${data.unpriced ? `<p class="muted">${data.unpriced} insumos todavía no tienen precio de referencia.</p>` : ""}
      ${data.over_budget ? `<p class="warning">El estimado supera el saldo disponible.</p><h3>Recortes posibles</h3><ul class="steps">${data.suggestions.map((text) => `<li>${esc(text)}</li>`).join("")}</ul>` : ""}
      <p class="muted">Marcá lo comprado y completá cantidades y precios del ticket para ingresarlo al stock. El fraccionado y el freezer quedan para el domingo.</p>
    </aside></div>`;
  const buy = screen.querySelector("#buy-checked");
  for (const box of screen.querySelectorAll("[data-shop]")) {
    box.onchange = () => busy(box, async () => {
      try {
        await api(`shopping/${encodeURIComponent(box.dataset.shop)}`, "PATCH", {checked: box.checked});
      } catch (error) {
        box.checked = !box.checked;
        throw error;
      }
      if (box.checked) checkedItems.add(box.dataset.shop);
      else checkedItems.delete(box.dataset.shop);
      buy.disabled = checkedItems.size === 0;
    });
  }
  buy.onclick = () => {
    ticketSelection = data.items.filter((item) => checkedItems.has(item.id));
    location.hash = "tickets";
  };
}

const blocks = [
  {
    name: "Anafe", status: "Anafe encendido · Horno apagado",
    steps: [
      "Herví los huevos. Cronometrá 11 minutos desde el hervor y pasalos a agua fría.",
      "Cociná los ravioles 2 minutos menos que el tiempo del paquete. Escurrilos y mezclalos con el tuco.",
      "Herví arroz o fideos para los tuppers y apagá el anafe.",
    ],
    timers: [
      {id: "eggs", label: "Huevos desde el hervor", initial: 11},
      {id: "ravioli", label: "Ravioles", initial: 6, setting: "Minutos del paquete", offset: 2},
      {id: "side", label: "Arroz o fideos", initial: 12, setting: "Minutos de cocción"},
    ],
    confirm: "Confirmo que el anafe está apagado", next: "Pasar al horno",
  },
  {
    name: "Horno", status: "Anafe apagado · Horno encendido",
    steps: [
      "Horneá milanesas y hamburguesas juntas según las indicaciones de sus envases. Si hay papas, agregalas a la misma tanda.",
      "Retirá cada alimento cuando esté cocido. Apagá el horno al terminar la tanda.",
    ],
    timers: [{id: "oven", label: "Tanda de horno", initial: 18, setting: "Minutos de cocción"}],
    confirm: "Confirmo que el horno está apagado", next: "Pasar a los tuppers",
  },
  {
    name: "Tuppers y freezer", status: "Anafe apagado · Horno apagado",
    steps: [
      "Repartí las porciones cocidas en recipientes poco profundos y enfrialas rápido.",
      "Armá cinco tuppers de lunes a viernes. Guardá la ensalada fresca aparte y freezá las porciones de más adelante, especialmente arroz y fideos. Descongelá en heladera y recalentá en el microondas del trabajo.",
      "Freezá los ravioles ya mezclados con tuco. Fraccioná las milanesas y hamburguesas crudas entre films y guardalas en bolsas cerradas, separadas de la comida cocida.",
    ],
    timers: [],
    next: "Finalizar tanda",
  },
];

function sundayKey() {
  const date = new Date(`${today()}T12:00:00Z`);
  date.setUTCDate(date.getUTCDate() - date.getUTCDay());
  return `piloto-sunday-${date.toISOString().slice(0, 10)}`;
}

function readSunday(key) {
  try {
    const state = JSON.parse(localStorage.getItem(key));
    if (state && Number.isInteger(state.block)) return state;
  } catch {
    // A blocked or empty local store starts a fresh session.
  }
  return {block: 0, ticks: {}, minutes: {}, deadlines: {}};
}

let sundayState;
let sundayStorage;

function saveSunday() {
  try {
    localStorage.setItem(sundayStorage, JSON.stringify(sundayState));
  } catch {
    message("Este navegador no permite guardar el avance del domingo.", true);
  }
}

function updateCountdowns() {
  if (activeTab !== "domingo" || !sundayState) return;
  for (const output of screen.querySelectorAll("[data-clock]")) {
    const deadline = sundayState.deadlines[output.dataset.clock];
    if (!deadline) {
      output.textContent = "Sin iniciar";
      continue;
    }
    const seconds = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
    output.textContent = seconds ? `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}` : "00:00 · Terminó";
  }
}

function showSunday() {
  const key = sundayKey();
  if (key !== sundayStorage) {
    sundayStorage = key;
    sundayState = readSunday(key);
  }
  const state = sundayState;
  screen.innerHTML = hero("Domingo secuencial", "Tanda de unos 45 minutos. Usá el anafe y el horno por turnos.") + `
    <div class="stack">${blocks.map((block, index) => {
      const current = index === state.block;
      const complete = index < state.block;
      const stepKeys = block.steps.map((_, stepIndex) => `${index}-${stepIndex}`);
      const completeKeys = block.confirm ? [...stepKeys, `off-${index}`] : stepKeys;
      return `<section class="panel">
        <div class="panel-head"><h2>${index + 1}. ${block.name}</h2><span class="tag">${complete ? "Completado" : current ? "En curso" : "Pendiente"}</span></div>
        ${current ? `<p><strong>${block.status}</strong></p>
          <div class="steps">${block.steps.map((step, stepIndex) => `<label class="check"><input type="checkbox" data-step="${stepKeys[stepIndex]}" ${state.ticks[stepKeys[stepIndex]] ? "checked" : ""}><span>${step}</span></label>`).join("")}</div>
          ${block.timers.map((timer) => `<div class="timer">
            <div class="controls push"><strong>${timer.label}</strong><output data-clock="${timer.id}"></output></div>
            <div class="controls">
              ${timer.setting ? `<label class="timer-setting">${timer.setting}<input aria-label="${timer.label} · ${timer.setting}" data-minutes="${timer.id}" type="number" inputmode="numeric" min="${(timer.offset ?? 0) + 1}" max="120" required value="${state.minutes[timer.id] ?? timer.initial}"></label>` : ""}
              <button type="button" data-start="${timer.id}">${state.deadlines[timer.id] ? "Reiniciar" : "Iniciar"}${timer.offset ? " (−2 min)" : ""}</button>
              ${state.deadlines[timer.id] ? `<button type="button" data-reset="${timer.id}" class="quiet">Borrar timer</button>` : ""}
            </div></div>`).join("")}
          ${block.confirm ? `<label class="check"><input type="checkbox" data-step="off-${index}" ${state.ticks[`off-${index}`] ? "checked" : ""}> ${block.confirm}</label>` : ""}
          <button type="button" class="primary" id="next-block" ${completeKeys.every((item) => state.ticks[item]) ? "" : "disabled"}>${block.next}</button>
        ` : ""}
      </section>`;
    }).join("")}
    ${state.block === blocks.length ? '<p class="panel" role="status">Tanda terminada. Los cinco tuppers están listos.</p>' : ""}
  </div>`;
  const current = blocks[state.block];
  if (!current) return;
  const controls = [...screen.querySelectorAll("[data-step]")];
  const next = screen.querySelector("#next-block");
  for (const input of controls) {
    input.onchange = () => {
      state.ticks[input.dataset.step] = input.checked;
      saveSunday();
      next.disabled = !controls.every((control) => control.checked);
    };
  }
  for (const timer of current.timers) {
    const field = screen.querySelector(`[data-minutes="${timer.id}"]`);
    if (field) field.onchange = () => {
      if (field.checkValidity()) {
        state.minutes[timer.id] = field.valueAsNumber;
        saveSunday();
      }
    };
    screen.querySelector(`[data-start="${timer.id}"]`).onclick = () => {
      if (field && !field.reportValidity()) return;
      state.deadlines[timer.id] = Date.now() + ((field?.valueAsNumber ?? timer.initial) - (timer.offset ?? 0)) * 60000;
      saveSunday();
      showSunday();
    };
    const reset = screen.querySelector(`[data-reset="${timer.id}"]`);
    if (reset) reset.onclick = () => { delete state.deadlines[timer.id]; saveSunday(); showSunday(); };
  }
  next.onclick = () => {
    if (!controls.every((control) => control.checked)) return;
    state.block += 1;
    saveSunday();
    showSunday();
    screen.querySelector(".panel:has(#next-block)")?.scrollIntoView({block: "start"});
  };
  updateCountdowns();
}

async function render(navigate = true) {
  const requested = location.hash.slice(1);
  const tab = tabNames.includes(requested) ? requested : "hoy";
  const revision = ++navRevision;
  activeTab = tab;
  if (navigate) {
    notice.hidden = true;
    window.scrollTo(0, 0);
    if (dialog.open) dialog.close();
    screen.innerHTML = '<p class="panel">Cargando…</p>';
  }
  for (const link of document.querySelectorAll("[data-tab]")) {
    if (link.dataset.tab === tab) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  if (tab === "domingo") {
    showSunday();
    return;
  }
  const paths = {hoy: "dashboard", stock: "inventory", tickets: "inventory", sabado: "shopping"};
  const views = {hoy: showDashboard, stock: showStock, tickets: showTickets, sabado: showShopping};
  try {
    const data = await api(paths[tab]);
    if (revision === navRevision) views[tab](data);
  } catch (error) {
    if (revision !== navRevision) return;
    screen.innerHTML = '<section class="panel stack"><h2>No se pudo cargar esta pantalla</h2><div class="controls"><button type="button" id="retry">Reintentar</button><a class="button quiet" href="#domingo">Abrir Domingo</a></div></section>';
    screen.querySelector("#retry").onclick = () => render();
    failure(error);
  }
}

document.querySelector("#today-label").textContent = dateText(today());
window.addEventListener("hashchange", () => render());
window.addEventListener("online", () => { if (screen.querySelector("#retry")) render(); });
setInterval(updateCountdowns, 1000);
let installPrompt;
const install = document.querySelector("#install");
window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  installPrompt = event;
  install.hidden = false;
});
install.onclick = async () => {
  if (installPrompt) await installPrompt.prompt();
  installPrompt = null;
  install.hidden = true;
};
window.addEventListener("appinstalled", () => { install.hidden = true; });
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(console.warn);
render();
