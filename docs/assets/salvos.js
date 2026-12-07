/* Página "Para ler depois": lê, filtra e edita a lista salva no navegador. Textos entram só por textContent. */
(function () {
  var TR = window.TR;
  if (!TR) return;
  var AXES = { ia: "IA", dados: "Dados", dev: "Dev", design: "Design", carreira: "Carreira" };
  var MONTHS = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
  var list = document.getElementById("saved-list"), empty = document.getElementById("saved-empty");
  var toolbar = document.querySelector(".toolbar"), axisSel = document.getElementById("axis-filter");
  var toggle = document.getElementById("toggle-read"), summary = document.querySelector(".screen p");
  var showRead = false;

  function shortDate(iso) {
    var d = new Date(iso);
    if (isNaN(d)) return "";
    return d.getDate() + " " + MONTHS[d.getMonth()];
  }
  function editionDate(str) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(str || "");
    return m ? parseInt(m[3], 10) + " " + MONTHS[parseInt(m[2], 10) - 1] : "";
  }
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  }
  function actionButton(label, onClick) {
    var b = el("button", null, label);
    b.type = "button"; b.addEventListener("click", onClick);
    return b;
  }
  function update(mutator, message, undo) {
    var items = TR.loadSaved(), before = JSON.stringify(items);
    mutator(items);
    if (!TR.writeSaved(items)) { TR.toast("Não consegui salvar neste navegador."); return; }
    render();
    if (message) TR.toast(message, undo ? "Desfazer" : null, function () {
      try { localStorage.setItem("tr-saved", JSON.stringify({ v: 1, items: JSON.parse(before) })); } catch (e) {}
      render();
    });
  }

  function row(e) {
    var li = el("li", "saved-item" + (e.read ? " read" : ""));
    var h = el("h3"), a = el("a", null, e.title);
    a.href = e.url; a.target = "_blank"; a.rel = "noopener noreferrer"; h.appendChild(a);
    var meta = [e.source, e.axis && AXES[e.axis], editionDate(e.edition) && "edição de " + editionDate(e.edition)].filter(Boolean).join(" · ");
    li.appendChild(h);
    li.appendChild(el("div", "meta", "Salvo em " + shortDate(e.savedAt) + (meta ? " · " + meta : "")));
    if (e.what) li.appendChild(el("p", null, e.what));
    var act = el("div", "act");
    var open = el("a", "main", "Ler original"); open.href = e.url; open.target = "_blank"; open.rel = "noopener noreferrer";
    act.appendChild(open);
    var copy = actionButton("Copiar link", function () {
      function ok() { TR.toast("Link copiado."); }
      if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(e.url).then(ok, function () { TR.toast("Não consegui copiar."); });
      else { var t = document.createElement("textarea"); t.value = e.url; document.body.appendChild(t); t.select(); try { document.execCommand("copy"); ok(); } catch (x) { TR.toast("Não consegui copiar."); } document.body.removeChild(t); }
    });
    act.appendChild(copy);
    act.appendChild(actionButton(e.read ? "Voltar para a lista" : "Marcar como lido", function () {
      update(function (items) { items.forEach(function (x) { if (x.id === e.id) x.read = !x.read; }); });
    }));
    act.appendChild(actionButton("Remover", function () {
      update(function (items) { items.splice(items.findIndex(function (x) { return x.id === e.id; }), 1); }, "Removido da lista.", true);
    }));
    li.appendChild(act);
    return li;
  }

  function render() {
    var all = TR.loadSaved().sort(function (a, b) { return String(b.savedAt).localeCompare(String(a.savedAt)); });
    var pending = all.filter(function (e) { return !e.read; }).length, readCount = all.length - pending;
    var axis = axisSel.value;
    var shown = all.filter(function (e) { return (showRead || !e.read) && (!axis || e.axis === axis); });
    list.textContent = "";
    shown.forEach(function (e) { list.appendChild(row(e)); });
    empty.hidden = all.length > 0;
    toolbar.hidden = all.length === 0;
    toggle.textContent = (showRead ? "Esconder lidos" : "Mostrar lidos") + " (" + readCount + ")";
    toggle.setAttribute("aria-pressed", showRead ? "true" : "false");
    if (all.length === 0) summary.textContent = "Sua lista está vazia.";
    else summary.textContent = pending + (pending === 1 ? " para ler" : " para ler") + (readCount ? " · " + readCount + (readCount === 1 ? " lido" : " lidos") : "");
    if (all.length && shown.length === 0) {
      var none = el("li", "empty", axis ? "Nada neste eixo." : "Tudo lido. Mostre os lidos para rever.");
      list.appendChild(none);
    }
    TR.paintCount();
  }

  axisSel.addEventListener("change", render);
  toggle.addEventListener("click", function () { showRead = !showRead; render(); });
  window.addEventListener("storage", function (ev) { if (ev.key === "tr-saved") render(); });

  document.getElementById("export").addEventListener("click", function () {
    var items = TR.loadSaved();
    if (!items.length) { TR.toast("Nada para exportar."); return; }
    var blob = new Blob([JSON.stringify({ v: 1, items: items }, null, 1)], { type: "application/json" });
    var a = document.createElement("a"), d = new Date();
    a.href = URL.createObjectURL(blob);
    a.download = "tech-report-salvos-" + d.getFullYear() + "-" + ("0" + (d.getMonth() + 1)).slice(-2) + "-" + ("0" + d.getDate()).slice(-2) + ".json";
    document.body.appendChild(a); a.click(); document.body.removeChild(a);
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
    TR.toast("Arquivo exportado.");
  });
  document.getElementById("import").addEventListener("change", function (ev) {
    var file = ev.target.files && ev.target.files[0];
    ev.target.value = "";
    if (!file) return;
    if (file.size > 2e6) { TR.toast("Arquivo grande demais."); return; }
    var reader = new FileReader();
    reader.onload = function () {
      var data;
      try { data = JSON.parse(String(reader.result)); } catch (e) { TR.toast("Arquivo inválido."); return; }
      var incoming = data && data.v === 1 && Array.isArray(data.items) ? data.items.filter(TR.validSaved) : [];
      if (!incoming.length) { TR.toast("Não encontrei itens válidos nesse arquivo."); return; }
      var added = 0;
      update(function (items) {
        var have = {};
        items.forEach(function (x) { have[x.id] = true; });
        incoming.forEach(function (e) {
          if (have[e.id]) return;
          have[e.id] = true; added++;
          items.push({ id: e.id, url: e.url, title: String(e.title).slice(0, 300), source: String(e.source || "").slice(0, 80), what: String(e.what || "").slice(0, 300),
            axis: AXES[e.axis] ? e.axis : "", edition: String(e.edition || "").slice(0, 10), savedAt: String(e.savedAt || new Date().toISOString()), read: !!e.read });
        });
      });
      TR.toast(added ? added + (added === 1 ? " item importado." : " itens importados.") : "Todos esses itens já estavam na lista.");
    };
    reader.readAsText(file);
  });
  render();
})();
