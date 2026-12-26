// Editor de currículums: vista previa, filas, habilidades, guardado automático, foto y audios.
// Las direcciones que usa vienen en los data-* de #cv-form.
(function () {
  const form = document.getElementById("cv-form"), iframe = document.getElementById("vista-previa");
  const papel = iframe.parentElement, csrf = form.querySelector("[name=csrfmiddlewaretoken]").value;
  const campoCv = form.querySelector("[name=cv]");
  let fotoUrl = form.dataset.foto, espera = null, ronda = 0;
  let urlAudios = form.dataset.audios;
  const enviando = {valor: false};
  const esWord = () => (form.querySelector("[name=plantilla]:checked") || {}).value?.startsWith("word-");
  function escalar() { iframe.style.transform = `scale(${papel.clientWidth / 816})`; }

  // ---------- vista previa y medidor de una hoja ----------
  const medidor = document.getElementById("medidor-hoja");
  async function actualizar() {
    const datos = new FormData(form);
    datos.delete("foto");
    const quitar = form.querySelector("[name=quitar_foto]");
    datos.set("foto_url", quitar && quitar.checked ? "" : fotoUrl);
    const mia = ++ronda;
    if (esWord()) { papel.classList.add("cargando-word"); medidor.className = "medidor"; medidor.textContent = "Midiendo…"; }
    try {
      const r = await fetch(form.dataset.vista, {method: "POST", body: datos, headers: {"X-CSRFToken": csrf}});
      if (r.ok && mia === ronda) { iframe.srcdoc = await r.text(); papel.classList.remove("cargando-word"); }
    } catch (e) { /* Printable no respondió: se intenta en el próximo cambio */ }
  }
  iframe.addEventListener("load", () => {
    const doc = iframe.contentDocument;
    if (!doc || !doc.body) return;
    let hojas = +doc.body.dataset.hojas || 0, sobra = 0;
    if (!hojas) {
      const hoja = doc.querySelector(".hoja");
      if (!hoja) return;
      // hasta dónde llega el texto de verdad (las franjas de color ocupan toda la hoja y no cuentan)
      let alto = 0;
      const recorrido = doc.createTreeWalker(hoja, NodeFilter.SHOW_TEXT);
      const rango = doc.createRange();
      while (recorrido.nextNode()) {
        if (!recorrido.currentNode.textContent.trim()) continue;
        rango.selectNodeContents(recorrido.currentNode);
        for (const r of rango.getClientRects()) alto = Math.max(alto, r.bottom);
      }
      sobra = Math.max(0, alto - (1056 - 16));
      hojas = sobra > 0 ? 2 : 1;
    }
    if (hojas <= 1) { medidor.className = "medidor cabe"; medidor.textContent = "✓ Cabe en 1 hoja"; }
    else {
      medidor.className = "medidor pasa";
      medidor.textContent = sobra ? `Se pasa de 1 hoja: quita unas ${Math.ceil(sobra / 19)} líneas` : `Sale en ${hojas} hojas: acorta algún texto`;
    }
  });
  const pronto = () => { clearTimeout(espera); espera = setTimeout(actualizar, esWord() ? 1500 : 300); };
  function botonWord() { const b = document.getElementById("descargar-word"); if (b) b.hidden = !esWord(); }
  form.addEventListener("change", e => { if (e.target.name === "plantilla") botonWord(); });
  botonWord();
  form.addEventListener("input", e => { if (!e.target.closest("#panel-audios")) { pronto(); sucio(); } });
  form.addEventListener("change", e => { if (e.target.name === "foto") return; if (!e.target.closest("#panel-audios")) { pronto(); sucio(); } });

  // ---------- filas: agregar, quitar, ordenar, contar ----------
  function renumerar(caja) {
    const pref = caja.dataset.lista;
    caja.querySelectorAll(":scope > .cv-fila").forEach((fila, i) =>
      fila.querySelectorAll(`[name^="${pref}-"]`).forEach(c => { c.name = c.name.replace(/^([a-z]+)-(?:\d+|__i__)-/, `$1-${i}-`); }));
  }
  function limites() {
    form.querySelectorAll(".agregar-fila").forEach(b => {
      const filas = b.closest("fieldset").querySelectorAll(":scope > .cv-fila").length, max = +b.dataset.max;
      b.disabled = filas >= max;
      if (!b.dataset.texto) b.dataset.texto = b.textContent;
      b.textContent = filas >= max ? `Máximo ${max}` : b.dataset.texto;
    });
  }
  function contar() {
    const llenas = pref => [...form.querySelectorAll(`fieldset[data-lista=${pref}] > .cv-fila`)]
      .filter(f => [...f.querySelectorAll("input,textarea")].some(c => c.value.trim())).length;
    for (const pref of ["exp", "est", "idi", "ref"]) document.querySelector(`[data-cuenta=${pref}]`).textContent = llenas(pref) || "";
    document.querySelector("[data-cuenta=hab]").textContent = habilidades().length || "";
  }
  form.addEventListener("input", contar);
  form.addEventListener("click", e => {
    const b = e.target.closest("button");
    if (!b) return;
    const fila = b.closest(".cv-fila"), caja = b.closest("fieldset");
    if (b.matches(".quitar-fila")) { fila.remove(); renumerar(caja); }
    else if (b.matches(".mover-fila")) {
      const otra = b.dataset.dir === "-1" ? fila.previousElementSibling : fila.nextElementSibling;
      if (!otra || !otra.matches(".cv-fila")) return;
      b.dataset.dir === "-1" ? otra.before(fila) : otra.after(fila);
      renumerar(caja); b.focus();
    } else if (b.matches(".agregar-fila")) {
      b.insertAdjacentHTML("beforebegin", caja.querySelector("template").innerHTML);
      renumerar(caja);
      b.previousElementSibling.querySelector("input,textarea").focus();
    } else if (b.matches(".hasta-hoy")) {
      const campo = b.previousElementSibling, palabra = b.textContent.trim() === "cursando" ? "actualidad" : "actual";
      const inicio = (campo.value.match(/(19|20)\d{2}/) || [""])[0];
      campo.value = inicio ? `${inicio} – ${palabra}` : palabra;
      campo.dispatchEvent(new Event("input", {bubbles: true}));
      return;
    } else return;
    limites(); contar(); pronto(); sucio();
  });

  // ---------- mayúsculas automáticas al salir de la casilla ----------
  const menores = new Set(["de", "del", "la", "las", "los", "y", "e", "en", "el", "a", "o", "u", "para", "por"]);
  const propio = t => t !== t.toLowerCase() ? t : t.split(" ").map((p, i) => i && menores.has(p) ? p : p.charAt(0).toUpperCase() + p.slice(1)).join(" ");
  const frase = t => t && t[0] !== t[0].toUpperCase() ? t[0].toUpperCase() + t.slice(1) : t;
  form.addEventListener("focusout", e => {
    const f = e.target.dataset?.formato;
    if (!f || !e.target.value) return;
    const nuevo = f === "propio" ? propio(e.target.value) : frase(e.target.value);
    if (nuevo !== e.target.value) { e.target.value = nuevo; e.target.dispatchEvent(new Event("input", {bubbles: true})); }
  });

  // ---------- habilidades en chips ----------
  const cajaHab = document.getElementById("chips-habilidades"), entradaHab = document.getElementById("f-hab-nueva"), ocultoHab = document.getElementById("f-hab");
  const habilidades = () => [...cajaHab.querySelectorAll(".chip")].map(c => c.firstChild.textContent);
  function marcarSugerencias() { const h = habilidades().map(x => x.toLowerCase()); document.querySelectorAll(".sugerencia-hab").forEach(b => b.disabled = h.includes(b.textContent.toLowerCase())); }
  function syncHab() { ocultoHab.value = habilidades().join(","); marcarSugerencias(); contar(); ocultoHab.dispatchEvent(new Event("input", {bubbles: true})); }
  function agregarHab(texto) {
    const t = frase(texto.trim().replace(/\s+/g, " ").slice(0, 40));
    if (!t || habilidades().map(x => x.toLowerCase()).includes(t.toLowerCase()) || habilidades().length >= 20) return;
    const chip = document.createElement("span"); chip.className = "chip";
    const b = document.createElement("button"); b.type = "button"; b.textContent = "×"; b.setAttribute("aria-label", "Quitar " + t);
    chip.append(document.createTextNode(t), b); cajaHab.insertBefore(chip, entradaHab); syncHab();
  }
  cajaHab.addEventListener("click", e => {
    if (e.target.matches(".chip button")) { e.target.parentElement.remove(); syncHab(); entradaHab.focus(); }
    else if (e.target === cajaHab) entradaHab.focus();
  });
  entradaHab.addEventListener("keydown", e => {
    if (e.key === "Enter" || e.key === ",") { e.preventDefault(); agregarHab(entradaHab.value); entradaHab.value = ""; }
    else if (e.key === "Backspace" && !entradaHab.value) { const u = cajaHab.querySelectorAll(".chip"); if (u.length) { u[u.length - 1].remove(); syncHab(); } }
  });
  entradaHab.addEventListener("input", e => e.stopPropagation());
  entradaHab.addEventListener("blur", () => { if (entradaHab.value.trim()) { agregarHab(entradaHab.value); entradaHab.value = ""; } });
  entradaHab.addEventListener("paste", e => { e.preventDefault(); (e.clipboardData.getData("text") || "").split(/[,\n]/).forEach(agregarHab); });
  document.querySelectorAll(".sugerencia-hab").forEach(b => b.addEventListener("click", () => agregarHab(b.textContent)));
  marcarSugerencias();

  // ---------- guardado automático ----------
  const estado = document.getElementById("estado-guardado");
  let pendiente = false, fotoSinGuardar = false, reloj = null;
  function sucio() { pendiente = true; estado.textContent = "Cambios sin guardar…"; clearTimeout(reloj); reloj = setTimeout(autoguardar, 4000); }
  function ponerUrls(urls) {
    form.action = urls.editar;
    form.querySelectorAll("[data-url]").forEach(b => b.setAttribute("formaction", urls[b.dataset.url]));
    urlAudios = urls.audios;
    history.replaceState(null, "", urls.editar);
  }
  async function autoguardar() {
    if (enviando.valor) return;
    const datos = new FormData(form);
    datos.delete("foto"); datos.delete("quitar_foto");
    try {
      const r = await fetch(form.dataset.autoguardar, {method: "POST", body: datos, headers: {"X-CSRFToken": csrf}});
      const j = await r.json();
      if (!j.pk) { estado.textContent = "Escribe el nombre para guardar"; return; }
      if (!campoCv.value) { campoCv.value = j.pk; ponerUrls(j.urls); }
      pendiente = false;
      estado.textContent = fotoSinGuardar ? `Guardado ${j.hora} · falta guardar la foto` : `✓ Guardado ${j.hora}`;
    } catch (e) { estado.textContent = "No se pudo guardar: se intenta otra vez"; reloj = setTimeout(autoguardar, 8000); }
  }
  form.addEventListener("submit", () => { enviando.valor = true; pendiente = false; fotoSinGuardar = false; });
  addEventListener("beforeunload", e => { if (pendiente || fotoSinGuardar) { e.preventDefault(); e.returnValue = ""; } });
  document.addEventListener("keydown", e => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); form.querySelector("button[value=guardar]").click(); } });

  // ---------- recortar la foto ----------
  const entradaFoto = document.getElementById("f-foto"), dialogo = document.getElementById("recortar-foto");
  const lienzo = document.getElementById("lienzo-recorte"), ctx = lienzo.getContext("2d"), zoom = document.getElementById("zoom-recorte");
  let img = null, x = 0, y = 0, arrastre = null;
  function dibujar() {
    const L = lienzo.width, base = Math.max(L / img.width, L / img.height), esc = base * +zoom.value;
    const w = img.width * esc, h = img.height * esc;
    x = Math.min(0, Math.max(L - w, x)); y = Math.min(0, Math.max(L - h, y));
    ctx.fillStyle = "#000"; ctx.fillRect(0, 0, L, L); ctx.drawImage(img, x, y, w, h);
    ctx.save(); ctx.strokeStyle = "rgba(255,255,255,.8)"; ctx.setLineDash([6, 6]); ctx.beginPath(); ctx.arc(L / 2, L / 2, L / 2 - 2, 0, 7); ctx.stroke(); ctx.restore();
  }
  entradaFoto.addEventListener("change", () => {
    const f = entradaFoto.files[0];
    if (!f || f.dataset === "recortada") return;
    if (entradaFoto.dataset.recortada === "1") { entradaFoto.dataset.recortada = ""; return; }
    const url = URL.createObjectURL(f);
    img = new Image();
    img.onload = () => {
      zoom.value = 1;
      const L = lienzo.width, esc = Math.max(L / img.width, L / img.height);
      x = (L - img.width * esc) / 2; y = (L - img.height * esc) / 2;
      dibujar(); dialogo.showModal();
    };
    img.src = url;
  });
  zoom.addEventListener("input", e => { e.stopPropagation(); const L = lienzo.width, c = L / 2; const antes = zoom._ultimo || 1, ahora = +zoom.value;
    x = c - (c - x) * ahora / antes; y = c - (c - y) * ahora / antes; zoom._ultimo = ahora; dibujar(); });
  lienzo.addEventListener("pointerdown", e => { arrastre = {px: e.clientX, py: e.clientY, x, y}; lienzo.setPointerCapture(e.pointerId); });
  lienzo.addEventListener("pointermove", e => { if (!arrastre) return; x = arrastre.x + e.clientX - arrastre.px; y = arrastre.y + e.clientY - arrastre.py; dibujar(); });
  lienzo.addEventListener("pointerup", () => arrastre = null);
  document.getElementById("cancelar-recorte").addEventListener("click", () => { entradaFoto.value = ""; dialogo.close(); });
  document.getElementById("usar-recorte").addEventListener("click", () => {
    const salida = document.createElement("canvas"); salida.width = salida.height = 800;
    const f = 800 / lienzo.width, base = Math.max(lienzo.width / img.width, lienzo.height / img.height) * +zoom.value;
    salida.getContext("2d").drawImage(img, x * f, y * f, img.width * base * f, img.height * base * f);
    salida.toBlob(blob => {
      const dt = new DataTransfer(); dt.items.add(new File([blob], "foto.jpg", {type: "image/jpeg"}));
      entradaFoto.dataset.recortada = "1"; entradaFoto.files = dt.files;
      fotoUrl = URL.createObjectURL(blob); fotoSinGuardar = true; estado.textContent = "Foto lista: pulsa Guardar";
      dialogo.close(); pronto();
    }, "image/jpeg", 0.9);
  });
  dialogo.addEventListener("cancel", () => { entradaFoto.value = ""; });

  // ---------- audios y texto ----------
  const zona = document.getElementById("zona-audios"), elegir = document.getElementById("f-audios");
  const lista = () => document.getElementById("panel-audios-lista");
  async function mandar(archivos, texto) {
    const nuevo = !campoCv.value;
    const datos = nuevo ? new FormData(form) : new FormData();
    if (nuevo) datos.delete("foto");
    [...(archivos || [])].forEach(a => datos.append("audios", a));
    if (texto) datos.append("texto", texto);
    lista().insertAdjacentHTML("afterbegin", '<p class="transcribiendo"><span class="spinner"></span> Subiendo…</p>');
    const r = await fetch(nuevo ? form.dataset.audiosNuevo : urlAudios, {method: "POST", body: datos, headers: {"X-CSRFToken": csrf, "HX-Request": "true"}});
    if (r.headers.get("HX-Redirect")) { pendiente = false; location.href = r.headers.get("HX-Redirect"); return; }
    lista().outerHTML = await r.text();
    htmx.process(document.getElementById("audios-zona-lista"));
  }
  zona.addEventListener("click", () => elegir.click());
  zona.addEventListener("keydown", e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); elegir.click(); } });
  elegir.addEventListener("change", () => { if (elegir.files.length) mandar(elegir.files); elegir.value = ""; });
  ["dragenter", "dragover"].forEach(t => zona.addEventListener(t, e => { e.preventDefault(); zona.classList.add("encima"); }));
  ["dragleave", "drop"].forEach(t => zona.addEventListener(t, e => { e.preventDefault(); zona.classList.remove("encima"); }));
  zona.addEventListener("drop", e => { if (e.dataTransfer.files.length) mandar(e.dataTransfer.files); });
  document.getElementById("agregar-texto").addEventListener("click", () => {
    const caja = document.getElementById("f-texto-pegado");
    if (caja.value.trim()) { mandar(null, caja.value); caja.value = ""; }
  });
  let destino = null;
  form.addEventListener("focusin", e => {
    if (e.target.matches(".cv-form fieldset:not(#panel-audios) input:not([type=file]):not([type=checkbox]):not([type=hidden]), .cv-form fieldset:not(#panel-audios) textarea")) {
      destino?.classList.remove("campo-destino"); destino = e.target; destino.classList.add("campo-destino");
    }
  });
  function poner(campo, valor) {
    if (!campo || !valor) return;
    const v = valor.trim();
    if (campo === entradaHab) { v.split(/[,\n]/).forEach(agregarHab); return; }
    if (campo.tagName === "TEXTAREA" && campo.value.trim()) campo.value = campo.value.replace(/\s*$/, "") + "\n" + v;
    else if (campo.value.trim() && campo.tagName !== "TEXTAREA") campo.value = campo.value.trim() + " " + v;
    else campo.value = v;
    campo.dispatchEvent(new Event("input", {bubbles: true}));
    campo.focus();
  }
  document.getElementById("poner-en-campo").addEventListener("mousedown", e => e.preventDefault());
  // lo último seleccionado en el texto del panel: se recuerda aunque después se toque la casilla
  // (al tocar una casilla el navegador borra la selección), así funciona en cualquier orden
  let ultimaSeleccion = "";
  document.addEventListener("selectionchange", () => {
    const s = window.getSelection();
    if (s && String(s).trim() && s.anchorNode && document.getElementById("panel-audios").contains(s.anchorNode))
      ultimaSeleccion = String(s);
  });
  document.getElementById("poner-en-campo").addEventListener("click", () => {
    const s = window.getSelection();
    const sel = s && String(s).trim() && document.getElementById("panel-audios").contains(s.anchorNode) ? String(s) : ultimaSeleccion;
    if (!destino) { alertaCampo(); return; }
    if (!sel.trim()) { alertaTexto(); return; }
    poner(destino, sel);
    ultimaSeleccion = "";
    window.getSelection()?.removeAllRanges();
  });
  document.getElementById("panel-audios").addEventListener("click", e => {
    const chip = e.target.closest(".chip-dato");
    if (!chip) return;
    const campo = chip.dataset.campo ? form.querySelector(`[name="${chip.dataset.campo}"]`) : destino;
    if (!campo) { alertaCampo(); return; }
    if (chip.dataset.campo) campo.value = "";
    poner(campo, chip.dataset.valor);
  });
  function alertaTexto() {
    const ayuda = document.querySelector(".ayuda-poner small");
    ayuda.textContent = "Primero selecciona con el ratón el pedazo del texto que quieres pasar, luego pulsa";
    ayuda.classList.add("error");
  }
  function alertaCampo() {
    const ayuda = document.querySelector(".ayuda-poner small");
    ayuda.textContent = "Primero toca la casilla del currículum donde va el texto, luego pulsa";
    ayuda.classList.add("error");
  }

  limites(); contar();
  new ResizeObserver(escalar).observe(papel);
  escalar(); actualizar();
})();
