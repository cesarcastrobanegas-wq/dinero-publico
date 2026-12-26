/* Licito, el ayudante de Dinero Público (21-12-2026). SIN IA y sin API: compara lo que se escribe con las palabras
   clave de cada respuesta (/licito.json, textos fijos) y contesta en el navegador. NO GUARDA NI ENVÍA NADA de lo que
   se escribe: ninguna petición lleva el texto, ni cookies ni almacenamiento del navegador. Ver backend/licito.py. */
(function (raiz) {
  "use strict";

  // ── elegir la respuesta (también lo usa prueba_licito.py con node) ──────────────────────────────────────────
  function norm(s) {
    s = String(s || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/ñ/g, "n");
    s = s.replace(/[^a-z0-9@.]+/g, " ").replace(/\./g, " ");
    var fijo = { q: "que", k: "que", xq: "por que", pq: "por que", porq: "por que", xk: "por que", tb: "tambien",
                 tmb: "tambien", d: "de", x: "x", pa: "para" };
    return s.split(/\s+/).filter(Boolean).map(function (t) { return fijo.hasOwnProperty(t) ? fijo[t] : t; }).join(" ");
  }

  function casaPalabra(token, clave) {
    if (token === clave) return true;
    if (clave.length >= 5 && token.indexOf(clave) === 0) return true;          // subvencion -> subvenciones
    if (token.length >= 5 && clave.indexOf(token) === 0 && clave.length - token.length <= 2) return true;
    return false;
  }

  // Palabras vacías: una clave de varias palabras pesa por las que dicen algo («que es» pesa poco; «fondos ue», mucho)
  var VACIAS = {}; ("que es de la el los las lo un una mi mis me te se en y o a al del para por como con sin " +
    "su sus os nos le hay esta este esto donde cuanto cuando quien").split(" ").forEach(function (w) { VACIAS[w] = 1; });

  function puntos(texto, claves) {
    var t = " " + texto + " ", tokens = texto.split(" "), usados = {}, total = 0;
    claves.forEach(function (c) {
      var k = norm(c);
      if (!k) return;
      if (k.indexOf(" ") >= 0) {
        if (t.indexOf(" " + k + " ") >= 0) {
          total += 1 + 2 * k.split(" ").filter(function (w) { return !VACIAS[w]; }).length;
        }
      } else {
        // cada palabra escrita cuenta una sola vez por respuesta (subvencion y subvenciones no suman dos veces)
        var i = tokens.findIndex(function (tk, j) { return !usados[j] && casaPalabra(tk, k); });
        if (i >= 0) { usados[i] = 1; total += VACIAS[k] ? 1 : 2; }
      }
    });
    return total;
  }

  var RX_CORREO = /[^\s@]+@[^\s@]+\.[a-z]{2,}/i, RX_TEL = /(\+34\s?)?[6789]\d{2}[\s.-]?\d{3}[\s.-]?\d{3}\b/,
      RX_DNI = /\b(\d{8}\s?[a-z]|[xyz]\s?\d{7}\s?[a-z])\b/i;

  /* -> {tipo: "pregunta"|"conversacion"|"duda"|"no_lo_se"|"persona"|"datos_personales", id, ids, texto} */
  function elegir(D, entrada) {
    if (RX_CORREO.test(entrada) || RX_TEL.test(entrada) || RX_DNI.test(entrada)) return { tipo: "datos_personales" };
    var texto = norm(entrada);
    if (!texto) return { tipo: "no_lo_se" };
    var conv = {};
    D.conversacion.forEach(function (c) { conv[c[0]] = puntos(texto, c[1]); });
    if (conv.INSULTO > 0) return { tipo: "conversacion", id: "INSULTO" };
    var pts = D.preguntas.map(function (p) { return { id: p.id, n: puntos(texto, p.claves) }; });
    pts.push({ id: "PERSONA", n: puntos(texto, D.persona_claves) });
    ["OPINION", "MUNICIPIO", "LEGAL", "IA"].forEach(function (k) { pts.push({ id: k, n: conv[k] * 1.5 }); });
    pts.sort(function (a, b) { return b.n - a.n; });
    var top = pts[0], palabras = texto.split(" ").length;
    // saludo, gracias, despedida y «quién eres»: solo si no se pregunta nada más
    var charla = ["SALUDO", "GRACIAS", "DESPEDIDA", "LICITO"].filter(function (k) { return conv[k] > 0; });
    if (charla.length && (top.n < 3 || palabras <= 2)) return { tipo: "conversacion", id: charla[charla.length - 1] };
    if (top.n < 2) return { tipo: "no_lo_se" };
    var cerca = pts.filter(function (p) { return p.n > 0 && p.n >= top.n * 0.8 && p.id !== top.id; }).slice(0, 2);
    if (cerca.length && top.n - cerca[0].n < 2) {
      return { tipo: "duda", ids: [top.id].concat(cerca.map(function (p) { return p.id; })) };
    }
    if (top.id === "PERSONA") return { tipo: "persona" };
    if (D.conversacion.some(function (c) { return c[0] === top.id; })) return { tipo: "conversacion", id: top.id };
    return { tipo: "pregunta", id: top.id };
  }

  raiz.LicitoElegir = { norm: norm, elegir: elegir };
  if (typeof document === "undefined") return;

  // ── la ventana ────────────────────────────────────────────────────────────────────────────────────────────
  var D = null, fallos = 0, caja, lista, campo;

  function esc(s) {
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function enlazar(linea) {
    var h = esc(linea);
    h = h.replace(/contacto@dinero-publico\.com/g, '<a href="mailto:contacto@dinero-publico.com">contacto@dinero-publico.com</a>');
    h = h.replace(/\((\/[a-z0-9\-#\/]*)\)/g, function (_m, r) { return '(<a href="' + r + '">' + r + "</a>)"; });
    h = h.replace(/(^|\s)(\/informe-gratis|\/alertas)(?=[\s:.,])/g, '$1<a href="$2">$2</a>');
    h = h.replace(/\baepd\.es\b/g, '<a href="https://www.aepd.es" target="_blank" rel="noopener">aepd.es</a>');
    return h;
  }
  function burbuja(html, quien) {
    var d = document.createElement("div");
    d.className = "licito-msg " + (quien || "licito");
    d.innerHTML = html;
    lista.appendChild(d);
    lista.scrollTop = lista.scrollHeight;
    return d;
  }
  function texto(lineas) { return lineas.map(function (l) { return "<p>" + enlazar(l) + "</p>"; }).join(""); }
  function botones(lista_b) {
    var d = burbuja("", "botones");
    lista_b.forEach(function (b) {
      var x = document.createElement(b.href ? "a" : "button");
      x.className = "licito-btn";
      x.textContent = b.txt;
      if (b.href) x.href = b.href; else x.type = "button";
      if (b.fn) x.addEventListener("click", b.fn);
      d.appendChild(x);
    });
  }
  function pregunta(id) { return D.preguntas.filter(function (p) { return p.id === id; })[0]; }
  function irA(id) {
    if (id === "PERSONA") return persona();
    var p = pregunta(id);
    if (!p) return noLoSe();
    fallos = 0;
    burbuja("<b>" + esc(p.pregunta) + "</b>" + texto(p.texto));
    var sigue = (p.sigue || []).map(function (s) { var q = pregunta(s); return q && { txt: q.pregunta, fn: function () { irA(s); } }; })
      .filter(Boolean);
    if (sigue.length) botones(sigue);
    burbuja(esc(D.te_ha_servido), "licito");
    botones([{ txt: "Sí, gracias", fn: function () { burbuja(esc(D.despedida_corta)); } },
             { txt: "No", fn: persona }]);
  }
  function inicio() {
    botones(D.inicio.map(function (b) { return { txt: b[0], fn: function () { irA(b[1]); } }; }));
  }
  function noLoSe() {
    fallos += 1;
    if (fallos >= 2) return persona();
    burbuja(enlazar(D.no_lo_se));
    botones(D.botones_no_lo_se.map(function (b) { return { txt: b[0], fn: function () { irA(b[1]); } }; }));
  }
  function persona() {
    fallos = 0;
    burbuja(texto(D.persona));
    botones([{ txt: "Copiar el correo", fn: function (ev) {
                 var b = ev.currentTarget;
                 if (navigator.clipboard) navigator.clipboard.writeText(D.contacto).then(function () { b.textContent = "Copiado ✓"; });
               } },
             { txt: "Abrir mi correo", href: "mailto:" + D.contacto + "?subject=" + encodeURIComponent(D.asunto) }]);
  }
  function conversacion(id) {
    var c = D.conversacion.filter(function (x) { return x[0] === id; })[0];
    fallos = 0;
    burbuja(enlazar(c[2]));
    if (c[3] === "inicio") inicio();
    if (c[3] === "municipio") botones([{ txt: D.boton_municipio[0], href: D.boton_municipio[1] }]);
    if (c[3] === "buscador") botones([{ txt: D.boton_buscador[0], href: D.boton_buscador[1] }]);
  }
  function contestar(entrada) {
    burbuja(esc(entrada), "persona-msg");
    var r = elegir(D, entrada);
    if (r.tipo === "datos_personales") { fallos = 0; return burbuja(esc(D.datos_personales)); }
    if (r.tipo === "conversacion") return conversacion(r.id);
    if (r.tipo === "persona") return persona();
    if (r.tipo === "pregunta") return irA(r.id);
    if (r.tipo === "duda") {
      fallos = 0;
      burbuja("¿Te refieres a…?");
      return botones(r.ids.map(function (id) {
        var p = pregunta(id), txt = p ? p.pregunta : (id === "PERSONA" ? "Hablar con una persona" : null);
        if (!txt) { var c = D.conversacion.filter(function (x) { return x[0] === id; })[0]; txt = c ? c[2].split(".")[0] : id; }
        return { txt: txt, fn: function () { if (pregunta(id) || id === "PERSONA") irA(id); else conversacion(id); } };
      }));
    }
    return noLoSe();
  }
  function abrir() {
    if (!caja) montar();
    caja.hidden = false;
    document.getElementById("licito-boton").setAttribute("aria-expanded", "true");
    if (!D) {
      fetch("/licito.json", { credentials: "omit" }).then(function (r) { return r.json(); }).then(function (d) {
        D = d;
        burbuja(esc(D.bienvenida));
        inicio();
        campo.disabled = false;
        campo.focus();
      }).catch(function () { burbuja("Ahora no puedo cargar las respuestas. Escribe a contacto@dinero-publico.com."); });
    } else {
      campo.focus();
    }
  }
  function cerrar() {
    caja.hidden = true;
    document.getElementById("licito-boton").setAttribute("aria-expanded", "false");
  }
  function montar() {
    caja = document.createElement("div");
    caja.id = "licito-ventana";
    caja.setAttribute("role", "dialog");
    caja.setAttribute("aria-label", "Licito, el ayudante de Dinero Público");
    caja.innerHTML = '<div class="licito-cab"><b>Licito</b><span>Ayudante de Dinero Público · respuestas preparadas, no guarda nada</span>'
      + '<button type="button" class="licito-cerrar" aria-label="Cerrar">×</button></div>'
      + '<div class="licito-lista" aria-live="polite"></div>'
      + '<form class="licito-form" autocomplete="off"><input type="text" maxlength="300" placeholder="Escribe tu pregunta" aria-label="Escribe tu pregunta" disabled>'
      + '<button type="submit">Enviar</button></form>';
    document.body.appendChild(caja);
    lista = caja.querySelector(".licito-lista");
    campo = caja.querySelector("input");
    caja.querySelector(".licito-cerrar").addEventListener("click", cerrar);
    caja.querySelector("form").addEventListener("submit", function (ev) {
      ev.preventDefault();                // nada sale de aquí: la pregunta no se envía a ninguna parte
      var v = campo.value.trim();
      campo.value = "";
      if (v && D) contestar(v);
    });
    document.addEventListener("keydown", function (ev) { if (ev.key === "Escape" && !caja.hidden) cerrar(); });
  }
  function iniciar() {
    var b = document.getElementById("licito-boton");
    if (b) b.addEventListener("click", function () { if (caja && !caja.hidden) cerrar(); else abrir(); });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", iniciar); else iniciar();
})(typeof window !== "undefined" ? window : globalThis);
