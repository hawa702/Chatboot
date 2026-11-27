/*!
 * Widget chatbot — démarches administratives
 * Intégration : une seule balise dans la page du site
 *
 *   <script src="https://VOTRE-API/static/chatbot-widget.js"
 *           data-api-url="https://VOTRE-API"
 *           data-titre="Assistant démarches"
 *           data-couleur="#1d4ed8"
 *           data-url-contact="https://monsite.sn/contact"></script>
 *
 * Attributs (tous facultatifs) :
 *   data-api-url      URL de l'API (défaut : l'origine du fichier .js)
 *   data-titre        Titre de la fenêtre
 *   data-couleur      Couleur principale (hex)
 *   data-url-contact  Page ouverte par le bouton « Contacter un agent »
 *   data-mode         "page" : la bulle ouvre la page de chat plein écran (/assistant)
 *                     au lieu de la petite fenêtre. data-page-url pour changer l'adresse,
 *                     data-cible="_blank" pour l'ouvrir dans un nouvel onglet.
 *
 * Événement pour le site : window.addEventListener("chatbot:transfert", e => ...)
 * est déclenché quand le chatbot propose un agent humain (e.detail = réponse API).
 * Aucune clé secrète n'est utilisée ici : le navigateur ne parle qu'à l'API.
 */
(function () {
  "use strict";
  if (window.__chatbotDemarchesChargé) return;
  window.__chatbotDemarchesChargé = true;

  var script = document.currentScript;
  var cfg = script ? script.dataset : {};
  var apiUrl = (cfg.apiUrl || (script && script.src ? new URL(script.src).origin : "")).replace(/\/$/, "");
  var titre = cfg.titre || "Assistant démarches";
  var couleur = /^#[0-9a-fA-F]{3,8}$/.test(cfg.couleur || "") ? cfg.couleur : "#1d4ed8";
  var urlContact = cfg.urlContact || "";
  var modePage = cfg.mode === "page";
  var urlPage = cfg.pageUrl || apiUrl + "/assistant";
  var cible = cfg.cible === "_blank" ? "_blank" : "_self";

  var contexte = {};
  var ouvert = false;
  var occupe = false;

  var hote = document.createElement("div");
  hote.id = "chatbot-demarches";
  document.body.appendChild(hote);
  var racine = hote.attachShadow({ mode: "open" });

  racine.innerHTML =
    '<style>' +
    ':host{all:initial}' +
    '*{box-sizing:border-box;font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}' +
    '.w{--c:' + couleur + ';--bg:#fff;--fg:#1f2937;--soft:#f3f4f6;--bord:#e5e7eb;--mute:#6b7280;' +
    'position:fixed;right:16px;bottom:16px;z-index:2147483000;color:var(--fg)}' +
    '@media (prefers-color-scheme:dark){.w{--bg:#1f2937;--fg:#f3f4f6;--soft:#374151;--bord:#4b5563;--mute:#9ca3af}}' +
    '.bulle{width:56px;height:56px;border-radius:50%;border:0;background:var(--c);color:#fff;cursor:pointer;' +
    'box-shadow:0 4px 14px rgba(0,0,0,.25);font-size:26px;line-height:1}' +
    '.bulle:focus-visible,button:focus-visible,input:focus-visible{outline:3px solid #f59e0b;outline-offset:2px}' +
    '.fen{display:none;flex-direction:column;width:360px;max-width:calc(100vw - 32px);height:520px;' +
    'max-height:calc(100vh - 100px);background:var(--bg);border:1px solid var(--bord);border-radius:14px;' +
    'box-shadow:0 10px 30px rgba(0,0,0,.25);overflow:hidden;margin-bottom:12px}' +
    '.w.ouvert .fen{display:flex}.w.ouvert .bulle{display:none}' +
    '.tete{background:var(--c);color:#fff;padding:12px 14px;display:flex;align-items:center;justify-content:space-between}' +
    '.tete strong{font-size:15px}.fermer{background:none;border:0;color:#fff;font-size:22px;cursor:pointer;line-height:1}' +
    '.msgs{flex:1;overflow-y:auto;padding:12px;display:flex;flex-direction:column;gap:8px}' +
    '.m{max-width:88%;padding:9px 12px;border-radius:12px;font-size:14px;line-height:1.4;white-space:pre-wrap;word-wrap:break-word}' +
    '.bot{background:var(--soft);align-self:flex-start;border-bottom-left-radius:4px}' +
    '.moi{background:var(--c);color:#fff;align-self:flex-end;border-bottom-right-radius:4px}' +
    '.av{font-size:11px;color:var(--mute);margin-top:6px;white-space:normal}' +
    '.sug{display:flex;flex-wrap:wrap;gap:6px;padding:0 12px 8px}' +
    '.sug button{background:var(--bg);color:var(--c);border:1px solid var(--c);border-radius:16px;padding:5px 11px;' +
    'font-size:13px;cursor:pointer}.sug button:hover{background:var(--c);color:#fff}' +
    '.sug .agent{border-color:var(--mute);color:var(--mute)}' +
    'form{display:flex;gap:6px;padding:10px;border-top:1px solid var(--bord)}' +
    'input{flex:1;padding:9px 11px;border:1px solid var(--bord);border-radius:8px;font-size:14px;background:var(--bg);color:var(--fg)}' +
    '.env{background:var(--c);color:#fff;border:0;border-radius:8px;padding:0 14px;font-size:14px;cursor:pointer}' +
    '.env:disabled{opacity:.5;cursor:default}' +
    '.pied{font-size:11px;color:var(--mute);text-align:center;padding:0 10px 8px}' +
    '.pts span{display:inline-block;width:6px;height:6px;margin:0 2px;border-radius:50%;background:var(--mute);animation:b 1s infinite}' +
    '.pts span:nth-child(2){animation-delay:.15s}.pts span:nth-child(3){animation-delay:.3s}' +
    '@keyframes b{0%,80%,100%{opacity:.25}40%{opacity:1}}' +
    '@media (prefers-reduced-motion:reduce){.pts span{animation:none}}' +
    '</style>' +
    '<div class="w">' +
    '<section class="fen" role="dialog" aria-label="' + titre.replace(/"/g, "") + '">' +
    '<div class="tete"><strong></strong><button class="fermer" type="button" aria-label="Fermer le chat">×</button></div>' +
    '<div class="msgs" role="log" aria-live="polite"></div>' +
    '<div class="sug"></div>' +
    '<form><input type="text" maxlength="500" placeholder="Posez votre question…" aria-label="Votre question" autocomplete="off">' +
    '<button class="env" type="submit">Envoyer</button></form>' +
    '<div class="pied">Assistant automatique : il ne remplace pas la décision d’un agent.</div>' +
    '</section>' +
    '<button class="bulle" type="button" aria-label="Ouvrir l’assistant démarches">💬</button>' +
    '</div>';

  var $ = function (s) { return racine.querySelector(s); };
  var w = $(".w"), msgs = $(".msgs"), sug = $(".sug"), champ = $("input"), env = $(".env");
  $(".tete strong").textContent = titre;

  function basculer(etat) {
    ouvert = etat;
    w.classList.toggle("ouvert", etat);
    if (etat) {
      if (!msgs.children.length) demarrer();
      champ.focus();
    } else {
      $(".bulle").focus();
    }
  }
  $(".bulle").addEventListener("click", function () {
    if (modePage) window.open(urlPage, cible);
    else basculer(true);
  });
  $(".fermer").addEventListener("click", function () { basculer(false); });
  racine.addEventListener("keydown", function (e) { if (e.key === "Escape" && ouvert) basculer(false); });

  function ajouter(texte, qui, avert) {
    var d = document.createElement("div");
    d.className = "m " + qui;
    d.textContent = texte; // textContent : jamais de HTML injecté
    if (avert) {
      var a = document.createElement("div");
      a.className = "av";
      a.textContent = avert;
      d.appendChild(a);
    }
    msgs.appendChild(d);
    msgs.scrollTop = msgs.scrollHeight;
    return d;
  }

  function suggestions(liste, transfert) {
    sug.textContent = "";
    (liste || []).forEach(function (t) {
      var b = document.createElement("button");
      b.type = "button";
      b.textContent = t;
      if (t === "Parler à un agent") b.className = "agent";
      b.addEventListener("click", function () { envoyer(t); });
      sug.appendChild(b);
    });
    if (transfert && urlContact) {
      var c = document.createElement("button");
      c.type = "button";
      c.className = "agent";
      c.textContent = "Contacter un agent";
      c.addEventListener("click", function () { window.open(urlContact, "_blank", "noopener"); });
      sug.appendChild(c);
    }
  }

  function demarrer() {
    ajouter("Bonjour ! Je peux vous expliquer les étapes, les pièces à fournir et le service à contacter pour vos démarches.", "bot");
    fetch(apiUrl + "/demarches")
      .then(function (r) { return r.json(); })
      .then(function (l) { suggestions(l.slice(0, 4).map(function (x) { return x.nom; })); })
      .catch(function () { suggestions([]); });
  }

  function envoyer(texte) {
    texte = (texte || "").trim();
    if (!texte || occupe) return;
    occupe = true;
    env.disabled = true;
    ajouter(texte, "moi");
    suggestions([]);
    champ.value = "";
    var attente = ajouter("", "bot");
    attente.innerHTML = '<span class="pts"><span></span><span></span><span></span></span>';

    var ctl = new AbortController();
    var minuteur = setTimeout(function () { ctl.abort(); }, 15000);
    fetch(apiUrl + "/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: texte, contexte: contexte }),
      signal: ctl.signal
    })
      .then(function (r) {
        if (r.status === 429) throw new Error("limite");
        if (!r.ok) throw new Error("http");
        return r.json();
      })
      .then(function (rep) {
        attente.remove();
        contexte = rep.contexte || {};
        ajouter(rep.reponse, "bot", rep.avertissement);
        suggestions(rep.suggestions, rep.transfert_humain);
        if (rep.transfert_humain) {
          window.dispatchEvent(new CustomEvent("chatbot:transfert", { detail: rep }));
        }
      })
      .catch(function (e) {
        attente.remove();
        ajouter(e.message === "limite"
          ? "Vous envoyez trop de messages. Réessayez dans une minute."
          : "Le service est momentanément indisponible. Réessayez plus tard ou contactez directement le service concerné.", "bot");
        suggestions([], true);
      })
      .finally(function () {
        clearTimeout(minuteur);
        occupe = false;
        env.disabled = false;
        champ.focus();
      });
  }

  $("form").addEventListener("submit", function (e) { e.preventDefault(); envoyer(champ.value); });
})();
