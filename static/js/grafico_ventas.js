// Gráfico de líneas del historial de ventas por categoría (Chart.js incluido en Printable, sin internet).
(function () {
  const lienzo = document.getElementById("grafico-ventas");
  const datos = document.getElementById("datos-grafico");
  if (!lienzo || !datos || !window.Chart) return;
  const g = JSON.parse(datos.textContent);
  const oscuro = document.documentElement.dataset.modo === "oscuro";
  const colores = { "Impresiones": "#3b82f6", "Copias": "#a855f7", "Papelería": "#f59e0b", "Consolas": "#10b981", "Total": oscuro ? "#e6ecf3" : "#1d2430" };
  const texto = oscuro ? "#c9d2de" : "#3d4757", rejilla = oscuro ? "rgba(255,255,255,.08)" : "rgba(0,0,0,.08)";
  const plata = n => "RD$ " + Number(n).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  new Chart(lienzo, {
    type: "line",
    data: {
      labels: g.etiquetas,
      datasets: Object.entries(g.series).map(([nombre, valores]) => ({
        label: nombre, data: valores, borderColor: colores[nombre], backgroundColor: colores[nombre],
        borderWidth: nombre === "Total" ? 3 : 2, borderDash: nombre === "Total" ? [6, 4] : [],
        pointRadius: g.etiquetas.length > 40 ? 0 : 3, pointHoverRadius: 5, tension: 0.25,
      })),
    },
    options: {
      responsive: true, maintainAspectRatio: false, interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { position: "bottom", labels: { color: texto, usePointStyle: true } },
        tooltip: { callbacks: { label: c => `${c.dataset.label}: ${plata(c.parsed.y)}` } },
      },
      scales: {
        x: { ticks: { color: texto, maxRotation: 0, autoSkip: true, maxTicksLimit: 12 }, grid: { color: rejilla } },
        y: { beginAtZero: true, ticks: { color: texto, callback: v => "RD$ " + Number(v).toLocaleString("en-US") }, grid: { color: rejilla } },
      },
    },
  });
})();
