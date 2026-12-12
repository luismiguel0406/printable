// Muro en la TV: alterna las páginas, muestra la hora y anuncia en grande cada logro nuevo.
(function () {
  "use strict";
  const cfg = window.MURO_TV;

  // Páginas: logros de juego / logros de la casa, cada 15 s.
  const paginas = [...document.querySelectorAll(".pagina")];
  const puntos = [...document.querySelectorAll(".puntos i")];
  let actual = 0;
  setInterval(() => {
    if (!document.getElementById("celebracion").hidden) return;
    paginas[actual].classList.remove("visible"); puntos[actual]?.classList.remove("on");
    actual = (actual + 1) % paginas.length;
    paginas[actual].classList.add("visible"); puntos[actual]?.classList.add("on");
  }, 15000);

  // Reloj.
  const reloj = document.getElementById("reloj");
  const hora = () => { reloj.textContent = new Date().toLocaleTimeString("es-DO", { hour: "numeric", minute: "2-digit" }); };
  hora(); setInterval(hora, 10000);

  // Sonido original (fanfarria corta). El acceso directo abre el navegador con permiso para sonar.
  let ctx = null;
  function nota(f, t, d, tipo, vol) {
    const o = ctx.createOscillator(), g = ctx.createGain();
    o.type = tipo; o.frequency.value = f;
    g.gain.setValueAtTime(vol, t); g.gain.exponentialRampToValueAtTime(0.001, t + d);
    o.connect(g).connect(ctx.destination); o.start(t); o.stop(t + d + 0.05);
  }
  function fanfarria() {
    try { ctx = ctx || new AudioContext(); if (ctx.state === "suspended") ctx.resume(); } catch (e) { return; }
    let t = ctx.currentTime + 0.05;
    [392, 523, 659, 784].forEach(f => { nota(f, t, 0.12, "triangle", 0.14); t += 0.09; });
    [784, 988, 1175].forEach(f => nota(f, t, 0.8, "square", 0.05));
  }

  function chispas() {
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const colores = ["#ffd23f", "#9fe9ff", "#39e6a0", "#ff7ab6"];
    for (let i = 0; i < 70; i++) {
      const c = document.createElement("i");
      c.className = "chispa";
      c.style.left = Math.random() * 100 + "vw";
      c.style.background = colores[i % colores.length];
      c.style.animationDuration = 2.2 + Math.random() * 2 + "s";
      c.style.animationDelay = Math.random() * 0.8 + "s";
      document.body.append(c);
      setTimeout(() => c.remove(), 5200);
    }
  }

  // Cola de anuncios: uno tras otro, 6 s cada uno.
  const caja = document.getElementById("celebracion");
  const cola = [];
  let mostrando = false;
  function siguiente() {
    const e = cola.shift();
    if (!e) { caja.hidden = true; caja.innerHTML = ""; mostrando = false; return; }
    mostrando = true;
    const card = document.createElement("div");
    card.className = "logro-card";
    card.innerHTML = '<div class="sup">LOGRO DESBLOQUEADO</div><div class="icono">' + e.svg + "</div>";
    const h = document.createElement("h2"); h.textContent = e.titulo;
    const quien = document.createElement("p"); quien.className = "quien"; quien.textContent = e.cliente;
    const que = document.createElement("p"); que.className = "que"; que.textContent = e.texto;
    card.append(h, quien, que);
    caja.innerHTML = ""; caja.append(card); caja.hidden = false;
    fanfarria(); chispas();
    setTimeout(siguiente, 6000);
  }

  let desde = cfg.desde;
  async function revisar() {
    try {
      const r = await fetch(cfg.nuevos + "?desde=" + desde, { cache: "no-store" });
      if (r.ok) {
        const d = await r.json();
        desde = d.ahora;
        if (d.eventos.length) {
          cola.push(...d.eventos);
          if (!mostrando) siguiente();
          const lado = document.getElementById("lado");
          if (lado && window.htmx) htmx.trigger(lado, "refrescar");
        }
      }
    } catch (e) { /* Printable reiniciándose: se intenta de nuevo */ }
    setTimeout(revisar, 4000);
  }
  setTimeout(revisar, 4000);
})();
