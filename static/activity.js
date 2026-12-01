for (const button of document.querySelectorAll("[data-watch]")) {
  button.addEventListener("click", () => perform(button, async () => {
    const watching = button.getAttribute("aria-pressed") === "true";
    const result = await api("/stock-watches/" + button.dataset.watch, watching ? "DELETE" : "PUT");
    button.setAttribute("aria-pressed", String(result.watching));
    button.textContent = result.watching ? "Жазылуды жою" : "Қорға жазылу";
    notify(result.watching ? "Дәрі түскенде кабинетке хабарлама келеді." : "Жазылу жойылды.");
  }));
}

for (const button of document.querySelectorAll("[data-watch-remove]")) {
  button.addEventListener("click", () => perform(button, async () => {
    await api("/stock-watches/" + button.dataset.watchRemove, "DELETE");
    location.reload();
  }));
}

const mark = document.querySelector("[data-read-notices]");
mark?.addEventListener("click", () => perform(mark, async () => {
  await api("/notifications/read", "POST", { through_id: Number(mark.dataset.readNotices) });
  location.reload();
}));

const chart = document.querySelector("[data-prices]");
if (chart) {
  const prices = JSON.parse(chart.dataset.prices);
  const draw = () => {
    const width = chart.clientWidth;
    const height = chart.clientHeight;
    if (!width || !height) return;
    const ratio = window.devicePixelRatio || 1;
    chart.width = Math.round(width * ratio);
    chart.height = Math.round(height * ratio);
    const context = chart.getContext("2d");
    context.scale(ratio, ratio);
    const min = Math.min(...prices);
    const max = Math.max(...prices);
    const range = Math.max(max - min, 1);
    const left = 64;
    const right = width - 18;
    const top = 25;
    const bottom = height - 30;
    const x = index => left + index * (right - left) / (prices.length - 1);
    const y = price => bottom - (price - min) * (bottom - top) / range;

    const ticks = [...new Set([max, Math.round((max + min) / 2), min])];
    context.font = "12px Segoe UI";
    context.textBaseline = "middle";
    for (const value of ticks) {
      context.fillStyle = "#625e74";
      context.fillText(value.toLocaleString("kk-KZ") + " ₸", 4, y(value));
      context.strokeStyle = "#e5e2f1";
      context.beginPath();
      context.moveTo(left, y(value));
      context.lineTo(right, y(value));
      context.stroke();
    }
    context.strokeStyle = "#4934ad";
    context.lineWidth = 2.5;
    context.beginPath();
    prices.forEach((price, index) => {
      if (index === 0) context.moveTo(x(index), y(price));
      else context.lineTo(x(index), y(price));
    });
    context.stroke();
    context.fillStyle = "#4934ad";
    prices.forEach((price, index) => {
      context.beginPath();
      context.arc(x(index), y(price), 3.8, 0, 2 * Math.PI);
      context.fill();
    });
  };
  new ResizeObserver(draw).observe(chart);
  draw();
}
