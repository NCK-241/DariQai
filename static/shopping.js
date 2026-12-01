const storageKey = "dariqai-shopping-list";
const pageURL = new URL(location.href);
const listPage = document.querySelector("#shopping-list");
const limit = 8;

function packIds(value) {
  return [...new Set(value.split(",").filter(id => /^[1-9][0-9]{0,8}$/.test(id)))].slice(0, limit);
}

let saved = [];
try {
  saved = packIds(localStorage.getItem(storageKey) || "");
} catch {
  // Comparing through the URL remains available when browser storage is disabled.
}
const onListPage = Boolean(listPage);
let selected = onListPage && pageURL.searchParams.has("ids")
  ? packIds(pageURL.searchParams.get("ids"))
  : saved.slice();
if (onListPage && selected.length && !pageURL.searchParams.has("ids")) {
  pageURL.searchParams.set("ids", selected.join(","));
  location.replace(pageURL);
}

const toggles = document.querySelectorAll("[data-list-toggle]");
const links = document.querySelectorAll("[data-list-link]");

function syncList() {
  for (const button of toggles) {
    const active = selected.includes(button.dataset.listToggle);
    button.setAttribute("aria-pressed", String(active));
    const label = active ? "Тізімнен алып тастау" : "Тізімге қосу";
    const text = button.querySelector("[data-toggle-label]");
    if (text) {
      text.textContent = label;
    } else {
      const item = button.dataset.listName;
      button.setAttribute("aria-label", item + " — " + label);
    }
    button.title = label;
  }
  for (const link of links) {
    const url = new URL(link.href);
    url.searchParams.set("ids", selected.join(","));
    link.href = url;
  }
  const count = document.querySelector("[data-list-count]");
  count.hidden = selected.length === 0;
  count.textContent = selected.length;
}

function saveList() {
  try {
    localStorage.setItem(storageKey, selected.join(","));
  } catch {
    // The links on the current page still carry the selected IDs.
  }
  syncList();
}

for (const button of toggles) {
  button.addEventListener("click", () => {
    const id = button.dataset.listToggle;
    if (selected.includes(id)) {
      selected = selected.filter(value => value !== id);
      notify("Тізімнен алынды.");
    } else if (selected.length < limit) {
      selected.push(id);
      notify("Дәрілер тізіміне қосылды.");
    } else {
      notify("Тізімге 8 қаптамаға дейін қосуға болады.");
    }
    saveList();
  });
}
for (const button of document.querySelectorAll("[data-list-remove]")) {
  button.addEventListener("click", () => {
    selected = selected.filter(id => id !== button.dataset.listRemove);
    saveList();
    pageURL.searchParams.set("ids", selected.join(","));
    location.href = pageURL;
  });
}
syncList();



for (const button of document.querySelectorAll("[data-cart-list]")) {
  button.addEventListener("click", () => perform(button, async () => {
    await api("/cart/from-list", "POST", JSON.parse(button.dataset.cartList));
    location.href = "/cart?" + currentCity();
  }));
}
