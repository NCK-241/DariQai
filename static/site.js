const note = document.querySelector("#notification");
let noteTimer;

function notify(message) {
  clearTimeout(noteTimer);
  note.textContent = message;
  note.hidden = false;
  noteTimer = setTimeout(() => { note.hidden = true; }, 6000);
}

async function api(path, method = "GET", body) {
  const response = await fetch("/api" + path, {
    method,
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map(field => field.loc.join(".") + " — " + field.msg).join(" · ")
      : data.detail;
    throw new Error(detail || "Сұрауды орындау мүмкін болмады.");
  }
  return data;
}

async function perform(button, action) {
  if (button.disabled) return;
  button.disabled = true;
  try {
    await action();
  } catch (error) {
    notify(error.message);
  } finally {
    button.disabled = false;
  }
}

const citySwitch = document.querySelector("#city-switch");
const currentCity = () => new URLSearchParams({ city: (citySwitch?.value || document.documentElement.dataset.city) }).toString();

citySwitch?.addEventListener("change", () => {
  const url = new URL(location.href);
  if (/^\/pharmacies\/\d+$/.test(url.pathname)) {
    url.pathname = "/pharmacies";
    url.search = "";
  }
  url.searchParams.set("city", citySwitch.value);
  url.searchParams.delete("page");
  location.href = url.href;
});

const auth = document.querySelector("#auth-form");
if (auth) {
  let mode = "login";
  const setMode = value => {
    mode = value;
    for (const tab of document.querySelectorAll("[data-mode]")) {
      const selected = tab.dataset.mode === value;
      tab.classList.toggle("selected", selected);
      tab.setAttribute("aria-pressed", String(selected));
    }
    const nameField = document.querySelector("#name-field");
    nameField.hidden = mode === "login";
    auth.elements.name.disabled = nameField.hidden;
    auth.elements.name.required = !nameField.hidden;
    auth.elements.password.autocomplete = nameField.hidden ? "current-password" : "new-password";
    auth.querySelector(".auth-submit").textContent = mode === "login" ? "Кіру" : "Тіркелу";
  };
  const redirect = () => {
    const query = new URLSearchParams(location.search);
    const next = query.get("next");
    const target = next && /^\/(?:cart|admin|notifications|shopping-list|medicine\/\d+|pharmacies\/\d+)$/.test(next) ? next : "/account";
    const output = new URLSearchParams(currentCity());
    if (target === "/shopping-list") {
      for (const key of ["ids", "open_now"]) {
        if (query.has(key)) output.set(key, query.get(key));
      }
    }
    location.href = target + "?" + output;
  };
  for (const tab of document.querySelectorAll("[data-mode]")) {
    tab.addEventListener("click", () => setMode(tab.dataset.mode));
  }
  auth.addEventListener("submit", event => {
    event.preventDefault();
    perform(event.submitter, async () => {
      await api("/" + mode, "POST", Object.fromEntries(new FormData(auth)));
      redirect();
    });
  });
  const demo = document.querySelector("[data-demo]");
  demo?.addEventListener("click", () => perform(demo, async () => {
    await api("/login", "POST", { email: "demo@dariqai.test", password: "DariDemo38!" });
    redirect();
  }));
}

for (const button of document.querySelectorAll("[data-add]")) {
  button.addEventListener("click", () => perform(button, async () => {
    const cart = await api("/cart");
    if (cart.items.some(row => row.offer_id === Number(button.dataset.add))) {
      notify("Бұл ұсыныс себетте бар.");
      return;
    }
    await api("/cart/" + button.dataset.add, "PUT", { quantity: 1 });
    notify("Себетке қосылды.");
  }));
}
for (const form of document.querySelectorAll("[data-quantity]")) {
  form.addEventListener("submit", event => {
    event.preventDefault();
    perform(event.submitter, async () => {
      await api("/cart/" + form.dataset.quantity, "PUT", { quantity: Number(form.elements.quantity.value) });
      location.reload();
    });
  });
}
for (const button of document.querySelectorAll("[data-remove]")) {
  button.addEventListener("click", () => perform(button, async () => {
    await api("/cart/" + button.dataset.remove, "DELETE");
    location.reload();
  }));
}
const checkout = document.querySelector("[data-checkout]");
checkout?.addEventListener("click", () => perform(checkout, async () => {
  const result = await api("/bookings", "POST");
  location.href = "/account?" + currentCity() + "#booking-" + result.id;
}));
const logout = document.querySelector("[data-logout]");
logout?.addEventListener("click", () => perform(logout, async () => {
  await api("/logout", "POST");
  location.href = "/?" + currentCity();
}));

for (const form of document.querySelectorAll("[data-admin]")) {
  const select = form.elements.id;
  const remove = form.querySelector("[data-delete]");
  select.addEventListener("change", () => {
    for (const field of form.elements) {
      if (field.name && field.name !== "id") field.value = select.selectedOptions[0].dataset[field.name] || "";
    }
    remove.disabled = !select.value;
  });
  form.addEventListener("submit", event => {
    event.preventDefault();
    perform(event.submitter, async () => {
      const { id, ...values } = Object.fromEntries(new FormData(form));
      if ("category_id" in values) values.category_id = Number(values.category_id);
      await api("/admin/" + form.dataset.admin + (id ? "/" + id : ""), id ? "PUT" : "POST", values);
      location.reload();
    });
  });
  remove.addEventListener("click", () => perform(remove, async () => {
    if (!confirm("Осы жазбаны жою керек пе?")) return;
    await api("/admin/" + form.dataset.admin + "/" + select.value, "DELETE");
    location.reload();
  }));
}
const inventorySearch = document.querySelector("#inventory-search");
inventorySearch?.addEventListener("input", () => {
  const terms = inventorySearch.value.toLowerCase().trim().split(/\s+/);
  let visible = 0;
  for (const row of document.querySelectorAll("[data-offer]")) {
    row.hidden = !terms.every(term => row.dataset.search.toLowerCase().includes(term));
    if (!row.hidden) visible += 1;
  }
  document.querySelector("[data-no-matches]").hidden = visible > 0;
});
for (const form of document.querySelectorAll("[data-offer]")) {
  form.addEventListener("submit", event => {
    event.preventDefault();
    perform(event.submitter, async () => {
      const pharmacy = form.closest("[data-pharmacy-id]").dataset.pharmacyId;
      const values = new FormData(form);
      const saved = await api("/admin/medicines/" + form.dataset.offer + "/offers/" + pharmacy, "PUT", {
        price: Number(values.get("price")),
        stock: Number(values.get("stock")),
      });
      const label = form.querySelector("[data-stock-status]");
      label.classList.toggle("green", saved.stock > 0);
      label.classList.toggle("gray", saved.stock === 0);
      label.textContent = saved.stock > 0 ? "Қорда бар" : "Қорда жоқ";
      event.submitter.textContent = "Сақтау";
      if (document.querySelector("#pharmacy-management")) {
        location.hash = "pharmacy-management";
        location.reload();
      } else notify("Ұсыныс сақталды.");
    });
  });
}

for (const form of document.querySelectorAll("[data-pharmacy-edit]")) {
  form.addEventListener("submit", event => {
    event.preventDefault();
    perform(event.submitter, async () => {
      await api("/admin/pharmacies/" + form.dataset.pharmacyEdit, "PUT", Object.fromEntries(new FormData(form)));
      location.reload();
    });
  });
}

if (location.hash === "#pharmacy-management") {
  const management = document.querySelector("#pharmacy-management");
  if (management) management.open = true;
}
