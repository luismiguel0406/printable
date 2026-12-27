// Contadores regresivos de las consolas, barra de vida, avisos «READY? GO!» y «+30 MIN»,
// pitidos de los últimos 10 segundos y el «GAME OVER» al terminar.
// Todos los sonidos son originales (8 bits, generados con Web Audio): no copian los de ningún juego.
(function () {
  let audio = null;
  const yaSono = new Set(JSON.parse(sessionStorage.getItem("consolas-sonaron") || "[]"));
  const aviso = document.getElementById("activar-sonido");
  const ultimoPitido = {};
  const yaCayo = new Set();  // la caída de «GAME OVER» se ve una sola vez aunque htmx refresque la tarjeta

  function contexto() {
    if (!audio) audio = new (window.AudioContext || window.webkitAudioContext)();
    if (audio.state === "suspended") audio.resume();
    return audio;
  }
  ["click", "keydown"].forEach(ev => document.addEventListener(ev, () => { contexto(); aviso.hidden = true; }, { once: true }));

  function nota(ctx, frecuencia, inicio, duracion, tipo = "square", volumen = 0.12, hasta = null) {
    const osc = ctx.createOscillator(), gan = ctx.createGain();
    osc.type = tipo;
    osc.frequency.setValueAtTime(frecuencia, inicio);
    if (hasta) osc.frequency.exponentialRampToValueAtTime(hasta, inicio + duracion);
    gan.gain.setValueAtTime(volumen, inicio);
    gan.gain.exponentialRampToValueAtTime(0.0001, inicio + duracion);
    osc.connect(gan).connect(ctx.destination);
    osc.start(inicio);
    osc.stop(inicio + duracion + 0.02);
  }

  // Devuelve el contexto listo para sonar, o null (y muestra el aviso) si el navegador lo bloquea.
  function listo() {
    const ctx = contexto();
    if (ctx.state !== "running") { aviso.hidden = false; return null; }
    return ctx;
  }

  function gameOver() {
    const ctx = listo(); if (!ctx) return;
    let t = ctx.currentTime + 0.05;
    // Escalera que baja, un «uuuuh» que se desliza y dos golpes graves.
    [784, 698, 622, 523].forEach(f => { nota(ctx, f, t, 0.16); t += 0.17; });
    nota(ctx, 466, t, 0.9, "square", 0.12, 110); t += 0.95;
    nota(ctx, 98, t, 0.14, "triangle", 0.25); t += 0.2;
    nota(ctx, 73, t, 0.4, "triangle", 0.25);
  }

  function sonidoInicio() {
    const ctx = listo(); if (!ctx) return;
    let t = ctx.currentTime + 0.05;
    // «READY?»: dos notas medias; «GO!»: arpegio que sube.
    nota(ctx, 392, t, 0.12); t += 0.35;
    nota(ctx, 392, t, 0.12); t += 0.45;
    [523, 659, 784, 1047].forEach(f => { nota(ctx, f, t, 0.1, "square", 0.1); t += 0.07; });
    nota(ctx, 1047, t, 0.3, "square", 0.08);
  }

  function sonidoMoneda() {
    const ctx = listo(); if (!ctx) return;
    const t = ctx.currentTime + 0.03;
    nota(ctx, 988, t, 0.07, "square", 0.1);
    nota(ctx, 1319, t + 0.07, 0.35, "square", 0.1);
  }

  function sonidoPerder() {
    const ctx = listo(); if (!ctx) return;
    const t = ctx.currentTime + 0.03;
    // Moneda que se pierde: dos notas que caen y un golpe grave (original).
    nota(ctx, 784, t, 0.08, "square", 0.1);
    nota(ctx, 523, t + 0.09, 0.3, "square", 0.1, 262);
    nota(ctx, 110, t + 0.36, 0.18, "triangle", 0.22);
  }

  function sonidoPausa() {
    const ctx = listo(); if (!ctx) return;
    const t = ctx.currentTime + 0.03;
    // Dos notas suaves que bajan (original).
    nota(ctx, 659, t, 0.12, "triangle", 0.18);
    nota(ctx, 440, t + 0.14, 0.28, "triangle", 0.18);
  }

  function sonidoReanudar() {
    const ctx = listo(); if (!ctx) return;
    const t = ctx.currentTime + 0.03;
    nota(ctx, 440, t, 0.1, "triangle", 0.18);
    nota(ctx, 659, t + 0.12, 0.1, "triangle", 0.18);
    nota(ctx, 880, t + 0.24, 0.25, "triangle", 0.18);
  }

  function sonidoPremio() {
    const ctx = listo(); if (!ctx) return;
    let t = ctx.currentTime + 0.05;
    // Fanfarria corta que sube (original).
    [523, 659, 784, 1047, 1319].forEach(f => { nota(ctx, f, t, 0.12, "square", 0.09); t += 0.09; });
    nota(ctx, 1568, t, 0.45, "square", 0.08);
  }

  function sonidoLogro() {
    const ctx = listo(); if (!ctx) return;
    let t = ctx.currentTime + 0.05;
    // Arpegio brillante y acorde final (original).
    [392, 523, 659, 784].forEach(f => { nota(ctx, f, t, 0.1, "triangle", 0.12); t += 0.08; });
    [784, 988, 1175].forEach(f => nota(ctx, f, t, 0.6, "square", 0.05));
  }

  // «LOGRO DESBLOQUEADO»: uno tras otro; un clic pasa al siguiente.
  function celebrarLogros(retraso) {
    const datos = document.getElementById("logros-nuevos");
    const caja = document.getElementById("celebracion");
    if (!datos || !caja) return;
    const cola = JSON.parse(datos.textContent);
    let reloj = null;
    const siguiente = () => {
      clearTimeout(reloj);
      const e = cola.shift();
      if (!e) { caja.hidden = true; caja.innerHTML = ""; return; }
      caja.innerHTML = "";
      const card = document.createElement("div");
      card.className = "logro-card";
      card.innerHTML = '<div class="logro-titulo-sup">LOGRO DESBLOQUEADO</div>' +
        '<div class="insignia-icono">' + e.svg + "</div>";
      const h = document.createElement("h2"); h.textContent = e.titulo;
      const quien = document.createElement("p"); quien.innerHTML = "<b></b>"; quien.firstChild.textContent = e.cliente;
      const texto = document.createElement("p"); texto.textContent = e.texto;
      card.append(h, quien, texto);
      caja.append(card);
      caja.hidden = false;
      sonidoLogro();
      reloj = setTimeout(siguiente, 3600);
    };
    caja.addEventListener("click", siguiente);
    setTimeout(siguiente, retraso);
  }

  // Controles: con 3 o más, cada control extra suma su precio; y se piden los nombres de los otros jugadores.
  const plata = n => "RD$ " + n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  function actualizarControles(form) {
    const tarjeta = form.closest(".consola");
    const n = parseInt(form.querySelector("input[name=controles]:checked")?.value || "1", 10);
    const extras = Math.max(0, n - 2);
    const hora = parseFloat(tarjeta.dataset.extraHora || "0"), media = parseFloat(tarjeta.dataset.extraMedia || "0");
    form.querySelectorAll("button[data-precio]").forEach(b => {
      const m = parseInt(b.value, 10);
      const extra = extras * (Math.floor(m / 60) * hora + (m % 60 ? media : 0));
      b.textContent = `${b.dataset.texto} · ${plata(parseFloat(b.dataset.precio) + extra)}`;
    });
    const nota = form.querySelector(".nota-extra");
    if (nota) { nota.hidden = !extras; nota.textContent = extras ? `+${extras} control${extras > 1 ? "es" : ""} extra` : ""; }
    const caja = form.querySelector(".mas-jugadores");
    if (caja) {
      caja.hidden = n < 2;
      caja.querySelectorAll(".jugador-extra").forEach((i, k) => { i.hidden = k >= n - 1; if (i.hidden) i.value = ""; });
    }
  }
  document.addEventListener("change", e => {
    const radio = e.target.closest("input[name=controles]");
    if (!radio) return;
    const cuenta = radio.closest(".selector-controles")?.querySelector(".cuenta-controles");
    if (cuenta) cuenta.textContent = "×" + radio.value;
    if (radio.closest(".form-iniciar")) actualizarControles(radio.form);
  });

  // «Dar logro»: los compañeros solo aparecen si el logro es de equipo.
  document.addEventListener("change", e => {
    const sel = e.target.closest(".dar-logro select");
    if (!sel) return;
    const caja = sel.form.querySelector(".companeros");
    caja.hidden = !sel.selectedOptions[0]?.dataset.equipo;
    if (caja.hidden) caja.querySelectorAll("input").forEach(i => { i.value = ""; });
  });

  // El refresco automático no borra lo que el empleado está escribiendo.
  window.puedeRefrescar = function () {
    const zona = document.getElementById("tarjetas");
    if (!zona) return true;
    if (zona.querySelector("details[open]")) return false;
    if (zona.contains(document.activeElement) && document.activeElement.matches("input")) return false;
    if ([...zona.querySelectorAll(".form-iniciar input[name=controles]:checked")].some(r => r.value !== "1")) return false;
    return ![...zona.querySelectorAll("input.campo-cliente")].some(i => i.value.trim());
  };

  function pitido(final) {
    const ctx = listo(); if (!ctx) return;
    nota(ctx, final ? 1175 : 880, ctx.currentTime + 0.01, final ? 0.18 : 0.06, "square", 0.07);
  }

  function texto(ms) {
    const s = Math.max(0, Math.ceil(ms / 1000)), h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), seg = s % 60;
    const dos = n => String(n).padStart(2, "0");
    return h ? `${h}:${dos(m)}:${dos(seg)}` : `${dos(m)}:${dos(seg)}`;
  }

  function vida(tarjeta, el, restante) {
    const barra = tarjeta.querySelector(".vida");
    if (!barra || !el.dataset.inicio) return;
    const total = new Date(el.dataset.fin) - new Date(el.dataset.inicio);
    const fraccion = total > 0 ? Math.max(0, Math.min(1, restante / total)) : 0;
    barra.firstElementChild.style.width = `${(fraccion * 100).toFixed(2)}%`;
    barra.classList.toggle("media", fraccion <= 0.5 && fraccion > 0.2);
    barra.classList.toggle("baja", fraccion <= 0.2);
  }

  function tic() {
    document.querySelectorAll(".contador[data-fin]").forEach(el => {
      const pausa = el.dataset.pausa;  // en pausa el reloj se queda en esa hora
      const restante = new Date(el.dataset.fin) - (pausa ? new Date(pausa) : Date.now());
      const id = el.dataset.alquiler;
      el.textContent = texto(restante);
      const tarjeta = el.closest(".consola");
      vida(tarjeta, el, restante);
      if (pausa) return;
      tarjeta.classList.toggle("ultimos-minutos", restante > 0 && restante <= 5 * 60 * 1000);
      const segundos = Math.ceil(restante / 1000);
      if (segundos > 0 && segundos <= 10 && ultimoPitido[id] !== segundos) {
        ultimoPitido[id] = segundos;
        pitido(false);
      }
      if (restante <= 0) {
        if (yaCayo.has(id)) tarjeta.classList.add("sin-caida");
        tarjeta.classList.add("terminado");
        yaCayo.add(id);
        el.textContent = el.dataset.alTerminar || "00:00";
        if (!yaSono.has(id)) {
          yaSono.add(id);
          sessionStorage.setItem("consolas-sonaron", JSON.stringify([...yaSono]));
          gameOver();
        }
      }
    });
  }

  function mostrarAviso(tarjeta, clase, html, duracion) {
    const caja = tarjeta && tarjeta.querySelector(".aviso-evento");
    if (!caja) return;
    clearTimeout(caja._fin);  // un aviso nuevo no se borra con el temporizador del anterior
    caja.className = "aviso-evento";
    void caja.offsetWidth;  // reinicia la animación
    caja.innerHTML = html;
    caja.style.animationDuration = `${duracion}ms`;
    clase.split(" ").forEach(c => caja.classList.add(c));
    caja._fin = setTimeout(() => { caja.className = "aviso-evento"; caja.innerHTML = ""; }, duracion);
  }

  function tarjetaDe(alquiler) {
    const el = document.querySelector(`.contador[data-alquiler="${CSS.escape(alquiler)}"]`);
    return el && el.closest(".consola");
  }

  // Avisos que llegan en la URL después de iniciar o extender.
  function evento() {
    const params = new URLSearchParams(location.search);
    const tipo = params.get("evento"), alquiler = params.get("alquiler"), consola = params.get("consola");
    if (!tipo || !(alquiler || consola || tipo === "gratis")) return 300;
    history.replaceState(null, "", location.pathname);
    if (tipo === "gratis") {
      // Completó la tarjeta: «GAME OVER» si terminó antes de tiempo y luego «+1 HORA GRATIS».
      const t = document.querySelector(`.consola[data-consola="${CSS.escape(consola || "")}"]`);
      const regalo = () => { mostrarAviso(t, "regalo", "+1 HORA<br>GRATIS", 2400); sonidoPremio(); };
      if (params.get("fin")) { mostrarAviso(t, "fin", "GAME OVER", 2800); gameOver(); setTimeout(regalo, 2900); return 5500; }
      regalo();
      return 2600;
    }
    if (tipo === "terminar") {
      // Terminado antes de tiempo: la tarjeta ya está libre, pero igual cae el «GAME OVER».
      const t = document.querySelector(`.consola[data-consola="${CSS.escape(consola)}"]`);
      mostrarAviso(t, "fin", "GAME OVER", 2800);
      gameOver();
      return 3000;
    }
    const tarjeta = tarjetaDe(alquiler);
    if (tipo === "inicio") {
      // «READY?» y, justo cuando desaparece, «GO!».
      mostrarAviso(tarjeta, "listo", "READY?", 1000);
      sonidoInicio();
      setTimeout(() => mostrarAviso(tarjeta, "listo go", "GO!", 900), 1050);
    } else if (tipo === "pausa") {
      mostrarAviso(tarjeta, "listo pausa", "PAUSA", 1200);
      sonidoPausa();
    } else if (tipo === "reanudar") {
      mostrarAviso(tarjeta, "listo go", "GO!", 900);
      sonidoReanudar();
    } else if (tipo === "restar") {
      const minutos = parseInt(params.get("minutos"), 10) || 0;
      mostrarAviso(tarjeta, "perder", `<span><span class="moneda-icono moneda-perdida"></span>−${minutos} MIN</span>`, 1300);
      if (tarjeta) {
        tarjeta.classList.remove("golpe"); void tarjeta.offsetWidth; tarjeta.classList.add("golpe");
        setTimeout(() => tarjeta.classList.remove("golpe"), 600);
      }
      sonidoPerder();
    } else if (tipo === "extender") {
      const minutos = parseInt(params.get("minutos"), 10) || 0;
      mostrarAviso(tarjeta, "moneda", `<span><span class="moneda-icono"></span>+${minutos} MIN</span>`, 1300);
      sonidoMoneda();
    }
    return 1500;
  }

  // Vista grande: clic en una consola (fuera de los botones) la abre en pantalla completa.
  const grande = document.getElementById("consola-grande");
  document.getElementById("tarjetas").addEventListener("click", e => {
    const tarjeta = e.target.closest(".consola");
    if (!tarjeta || e.target.closest("form, button, a, details, input")) return;
    const copia = tarjeta.cloneNode(true);
    copia.classList.add("grande");
    copia.querySelectorAll(".consola-botones, .aviso-evento, .asignar-cliente, .form-iniciar").forEach(n => n.remove());
    grande.querySelector(".grande-contenido").replaceChildren(copia);
    grande.showModal();
    tic();
  });
  grande.addEventListener("click", e => { if (e.target === grande || e.target.closest(".cerrar-grande")) grande.close(); });

  document.getElementById("probar-sonido").addEventListener("click", gameOver);
  aviso.querySelector("button").addEventListener("click", () => { contexto(); aviso.hidden = true; });
  document.body.addEventListener("htmx:afterSwap", tic);
  setInterval(tic, 250);
  tic();
  celebrarLogros(evento());
})();
