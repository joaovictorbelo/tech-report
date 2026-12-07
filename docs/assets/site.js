/* Tema, lido, copiar link, índice ativo e progresso. Tudo local: nada é enviado a servidor. */
(function () {
  var root = document.documentElement;
  function store(key, value) {
    try { if (value === undefined) return localStorage.getItem(key); localStorage.setItem(key, value); } catch (e) {}
    return null;
  }

  /* tema: auto -> claro -> escuro */
  var themeBtn = document.querySelector(".theme");
  var order = ["auto", "light", "dark"], labels = { auto: "Tema: automático", light: "Tema: claro", dark: "Tema: escuro" };
  function applyTheme(mode) {
    if (mode === "auto") root.removeAttribute("data-theme"); else root.setAttribute("data-theme", mode);
    if (themeBtn) { themeBtn.setAttribute("aria-label", labels[mode] + ". Tocar para trocar"); themeBtn.dataset.mode = mode; }
  }
  var current = store("tr-theme") || "auto";
  if (order.indexOf(current) < 0) current = "auto";
  applyTheme(current);
  if (themeBtn) themeBtn.addEventListener("click", function () {
    current = order[(order.indexOf(current) + 1) % order.length];
    store("tr-theme", current); applyTheme(current);
  });

  /* lido */
  var read = {};
  try { read = JSON.parse(store("tr-read") || "{}"); } catch (e) { read = {}; }
  var cutoff = Date.now() - 45 * 864e5;
  Object.keys(read).forEach(function (k) { if (read[k] < cutoff) delete read[k]; });
  document.querySelectorAll(".it[data-id]").forEach(function (item) {
    var btn = item.querySelector(".rd"), id = item.dataset.id;
    function paint() {
      var on = !!read[id];
      item.classList.toggle("read", on);
      btn.setAttribute("aria-pressed", on ? "true" : "false");
      btn.setAttribute("aria-label", on ? "Marcar como não lido" : "Marcar como lido");
    }
    paint();
    btn.addEventListener("click", function () {
      if (read[id]) delete read[id]; else read[id] = Date.now();
      store("tr-read", JSON.stringify(read)); paint();
    });
  });
  var skillBtn = document.querySelector(".done-btn");
  if (skillBtn) {
    var sid = "skill:" + skillBtn.dataset.id;
    function paintSkill() {
      var on = !!read[sid];
      skillBtn.setAttribute("aria-pressed", on ? "true" : "false");
      skillBtn.textContent = on ? "Feita" : "Marcar como feita";
    }
    paintSkill();
    skillBtn.addEventListener("click", function () {
      if (read[sid]) delete read[sid]; else read[sid] = Date.now();
      store("tr-read", JSON.stringify(read)); paintSkill();
    });
  }

  /* copiar link */
  document.querySelectorAll("[data-copy]").forEach(function (btn) {
    var label = btn.querySelector("span"), original = label.textContent, timer;
    btn.addEventListener("click", function () {
      var url = btn.dataset.copy;
      function done(ok) {
        label.textContent = ok ? "Link copiado" : "Não consegui copiar";
        clearTimeout(timer); timer = setTimeout(function () { label.textContent = original; }, 1800);
      }
      if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(url).then(function () { done(true); }, function () { done(false); });
      } else {
        var t = document.createElement("textarea"); t.value = url; t.style.position = "fixed"; t.style.opacity = "0";
        document.body.appendChild(t); t.select();
        var ok = false; try { ok = document.execCommand("copy"); } catch (e) {}
        document.body.removeChild(t); done(ok);
      }
    });
  });

  /* índice ativo */
  var links = Array.prototype.slice.call(document.querySelectorAll(".nav a"));
  var targets = links.map(function (a) { return document.getElementById(a.getAttribute("href").slice(1)); });
  function setActive(i) {
    var nav = links[0].parentNode;
    links.forEach(function (a, n) {
      if (n === i) {
        a.setAttribute("aria-current", "true");
        nav.scrollLeft = a.offsetLeft - (nav.clientWidth - a.offsetWidth) / 2;
      } else a.removeAttribute("aria-current");
    });
  }
  if (links.length) {
    setActive(0);
    var ticking = false;
    function onScroll() {
      var y = window.scrollY + 120, idx = 0;
      targets.forEach(function (el, n) { if (el && el.offsetTop <= y) idx = n; });
      if (window.innerHeight + window.scrollY >= document.body.scrollHeight - 4) idx = links.length - 1;
      if (links[idx].getAttribute("aria-current") !== "true") setActive(idx);
      var bar = document.querySelector(".progress");
      if (bar) { var max = document.body.scrollHeight - window.innerHeight; bar.style.transform = "scaleX(" + (max > 0 ? Math.min(window.scrollY / max, 1) : 0) + ")"; }
      ticking = false;
    }
    window.addEventListener("scroll", function () { if (!ticking) { ticking = true; requestAnimationFrame(onScroll); } }, { passive: true });
    onScroll();
  }
})();
