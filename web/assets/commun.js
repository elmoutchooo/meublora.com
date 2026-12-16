/* MEUBLORA — outils communs : API, formats, traduction FR/EN, devis PDF */
window.M = (() => {
  /* ---------------- langue ---------------- */
  let lang = "fr";
  try {
    const q = new URLSearchParams(location.search).get("lang");
    if (q === "fr" || q === "en") localStorage.setItem("meublora-lang", q);
    lang = localStorage.getItem("meublora-lang") === "en" ? "en" : "fr";
  } catch (e) {}
  const EN = {}, ecouteurs = [];
  const norm = (s) => String(s).replace(/\s+/g, " ").trim();
  const dico = (o) => { for (const k in o) EN[norm(k)] = o[k]; };
  const t = (s) => (lang === "en" && EN[norm(s)] !== undefined ? EN[norm(s)] : s);
  /* « Français | English » : la partie de la langue voulue */
  const lg = (s, l = lang) => { const p = String(s ?? "").split(" | "); return (l === "en" && p[1] ? p[1] : p[0]).trim(); };
  const SEL = "title,h1,h2,h3,h4,h5,h6,p,a,button,label,span,b,small,div,li,option,th,td,figcaption,strong,em";
  const traduire = (racine = document) => {
    document.documentElement.lang = lang;
    racine.querySelectorAll(SEL).forEach((el) => {
      if (el._fr === undefined) { const k = norm(el.innerHTML); el._fr = k && EN[k] !== undefined ? el.innerHTML : null; }
      if (el._fr !== null) el.innerHTML = lang === "en" ? EN[norm(el._fr)] : el._fr;
    });
    racine.querySelectorAll("[placeholder],[aria-label]").forEach((el) => {
      ["placeholder", "aria-label"].forEach((a) => {
        if (!el.hasAttribute(a)) return;
        const cle = "_fr_" + a; if (el[cle] === undefined) el[cle] = el.getAttribute(a);
        el.setAttribute(a, lang === "en" && EN[norm(el[cle])] !== undefined ? EN[norm(el[cle])] : el[cle]);
      });
    });
    document.querySelectorAll(".langue").forEach((b) => { b.textContent = lang === "en" ? "FR" : "EN"; b.title = lang === "en" ? "Version française" : "English version"; });
  };
  const changerLangue = (l) => {
    lang = l === "en" ? "en" : "fr";
    try { localStorage.setItem("meublora-lang", lang); } catch (e) {}
    traduire(); ecouteurs.forEach((f) => f(lang));
  };
  document.addEventListener("click", (e) => { if (e.target.closest(".langue")) changerLangue(lang === "en" ? "fr" : "en"); });

  /* ---------------- API & formats ---------------- */
  const api = async (methode, url, corps, type) => {
    const o = { method: methode, headers: { "X-Meublora": "1" }, credentials: "same-origin" };
    if (corps instanceof Blob || corps instanceof ArrayBuffer) { o.body = corps; o.headers["Content-Type"] = type || "application/octet-stream"; }
    else if (corps !== undefined) { o.body = JSON.stringify(corps); o.headers["Content-Type"] = "application/json"; }
    const r = await fetch(url, o);
    let d = {}; try { d = await r.json(); } catch (e) {}
    if (!r.ok) { const e = new Error(t(d.erreur || "Erreur réseau.")); e.code = r.status; throw e; }
    return d;
  };
  const loc = (l = lang) => (l === "en" ? "en-GB" : "fr-FR");
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const argent = (n, devise = "DH", l = lang) => Math.round(+n || 0).toLocaleString(loc(l)).replace(/ | /g, " ") + " " + devise;
  const nb = (n, l = lang) => (+n || 0).toLocaleString(loc(l), { maximumFractionDigits: 2 });
  const versDate = (s) => (typeof s === "number" ? new Date(s * 1000) : new Date(s + "T12:00:00"));
  const date = (s, l = lang) => (s ? versDate(s).toLocaleDateString(loc(l), { day: "numeric", month: "long", year: "numeric" }) : "");
  const dateCourte = (s) => (s ? versDate(s).toLocaleDateString(loc(), { day: "2-digit", month: "short" }) : "");
  const depuis = (ts) => {
    if (!ts) return t("jamais"); const s = Date.now() / 1000 - ts, en = lang === "en";
    if (s < 60) return en ? "just now" : "à l’instant";
    if (s < 3600) return en ? Math.round(s / 60) + " min ago" : "il y a " + Math.round(s / 60) + " min";
    if (s < 86400) return en ? Math.round(s / 3600) + " h ago" : "il y a " + Math.round(s / 3600) + " h";
    if (s < 86400 * 30) return en ? Math.round(s / 86400) + " days ago" : "il y a " + Math.round(s / 86400) + " j";
    return date(ts);
  };
  let tId;
  const toast = (msg, erreur) => {
    let el = document.querySelector(".toast"); if (!el) { el = document.createElement("div"); el.className = "toast"; document.body.appendChild(el); }
    el.textContent = msg; el.classList.toggle("erreur", !!erreur); el.classList.add("on");
    clearTimeout(tId); tId = setTimeout(() => el.classList.remove("on"), 3200);
  };
  const reduire = (fichier, maxi = 2400, qualite = 0.84) => new Promise((ok, ko) => {
    const url = URL.createObjectURL(fichier); const img = new Image();
    img.onload = () => {
      const k = Math.min(1, maxi / Math.max(img.naturalWidth, img.naturalHeight));
      const c = document.createElement("canvas"); c.width = Math.round(img.naturalWidth * k); c.height = Math.round(img.naturalHeight * k);
      c.getContext("2d").drawImage(img, 0, 0, c.width, c.height); URL.revokeObjectURL(url);
      c.toBlob((b) => (b ? ok(b) : ko(new Error("Image illisible."))), "image/jpeg", qualite);
    };
    img.onerror = () => { URL.revokeObjectURL(url); ko(new Error("Image illisible.")); };
    img.src = url;
  });
  const compter = (el, cible, duree = 900, format = (v) => Math.round(v).toLocaleString(loc())) => {
    const depart = el._v || 0, t0 = performance.now();
    cancelAnimationFrame(el._raf);
    const pas = (tt) => { const p = Math.min(1, (tt - t0) / duree), e = 1 - Math.pow(1 - p, 4); const v = depart + (cible - depart) * e;
      el.textContent = format(v); el._v = v; if (p < 1) el._raf = requestAnimationFrame(pas); };
    el._raf = requestAnimationFrame(pas);
  };

  /* ---------------- devis : document et PDF ---------------- */
  const TXT = {
    fr: { titre: "Devis", estimatif: "Devis estimatif", num: "N°", emis: "Émis le", valable: "valable %s jours", client: "Client", chantier: "Chantier",
      objet: "Objet", des: "Désignation", qte: "Qté", pu: "P.U. HT", mt: "Montant HT", brut: "Total avant remise", remise: "Remise", ht: "Total HT",
      tva: "TVA", ttc: "Total TTC", acompte: "Acompte à la commande", cond: "Conditions", bon: "Bon pour accord — date et signature du client",
      auto: "Estimation établie automatiquement à partir des informations fournies. Le prix définitif est arrêté après la prise de mesures sur site et la validation des plans 3D.",
      fourchette: "Fourchette indicative", etude: "Étude 3D offerte." },
    en: { titre: "Quote", estimatif: "Estimated quote", num: "No.", emis: "Issued on", valable: "valid for %s days", client: "Client", chantier: "Site",
      objet: "Subject", des: "Description", qte: "Qty", pu: "Unit price excl. VAT", mt: "Amount excl. VAT", brut: "Total before discount", remise: "Discount",
      ht: "Total excl. VAT", tva: "VAT", ttc: "Total incl. VAT", acompte: "Deposit on order", cond: "Terms", bon: "Accepted — date and client signature",
      auto: "Estimate generated automatically from the information provided. The final price is set after measuring on site and approving the 3D plans.",
      fourchette: "Indicative range", etude: "3D design study included free of charge." },
  };
  /* d = { numero, date (jj/mm/aaaa), nom, tel, email, adresse, objet, conditions, validite, calcul:{...}, estimatif:bool } */
  const devisHTML = (d, c) => {
    const r = d.calcul, L = r.lang === "en" ? "en" : "fr", X = TXT[L], dv = r.devise || "DH";
    const A = (n) => argent(n, dv, L), N = (n) => nb(n, L);
    const st = { cell: "padding:10px 6px;border-bottom:1px solid #e4e1d9;vertical-align:top", th: "text-align:left;font-size:10.5px;color:#66716B;padding:8px 6px;border-bottom:1.5px solid #2E4A40;font-weight:600" };
    return `<div style="font-family:'Instrument Sans',Helvetica,Arial,sans-serif;color:#1E2A24;font-size:12.5px;line-height:1.5;background:#fff;padding:44px 48px;width:794px;box-sizing:border-box">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:20px;padding-bottom:20px;border-bottom:2px solid #2E4A40">
        <img src="/assets/logo-sombre.png" alt="Meublora" style="height:54px;width:auto">
        <div style="text-align:right"><div style="font-family:Newsreader,Georgia,serif;font-size:28px;color:#2E4A40;line-height:1.1">${d.estimatif ? X.estimatif : X.titre}</div>
          <div style="color:#66716B;font-size:12px;margin-top:4px">${X.num} <b style="color:#1E2A24">${esc(d.numero)}</b><br>${X.emis} ${esc(d.date)} · ${X.valable.replace("%s", d.validite || 30)}</div></div></div>
      <div style="display:flex;justify-content:space-between;gap:24px;margin-top:20px">
        <div><div style="color:#9A7A3C;font-weight:600;font-size:11.5px;margin-bottom:4px">${X.client}</div><b style="font-size:14px">${esc(d.nom)}</b>
          ${d.tel ? "<br>" + esc(d.tel) : ""}${d.email ? "<br>" + esc(d.email) : ""}${d.adresse ? "<br>" + X.chantier + " : " + esc(d.adresse) : r.ville ? "<br>" + X.chantier + " : " + esc(r.ville) : ""}</div>
        <div style="text-align:right"><div style="color:#9A7A3C;font-weight:600;font-size:11.5px;margin-bottom:4px">Meublora</div>${esc(lg(c.adresse || "", L))}<br>${esc(c.telephone || "")}<br>${esc(c.email || "")}</div></div>
      ${d.objet ? `<div style="margin-top:18px"><b>${X.objet} :</b> ${esc(d.objet)}</div>` : ""}
      <table style="width:100%;border-collapse:collapse;margin:20px 0 16px"><thead><tr><th style="${st.th}">${X.des}</th><th style="${st.th};text-align:right">${X.qte}</th>
        <th style="${st.th};text-align:right">${X.pu}</th><th style="${st.th};text-align:right">${X.mt}</th></tr></thead><tbody>
        ${r.lignes.map((l) => `<tr style="page-break-inside:avoid"><td style="${st.cell}">${esc(l.libelle)}</td>
          <td style="${st.cell};text-align:right;white-space:nowrap">${l.unite === "%" ? N(l.quantite) + " %" : N(l.quantite) + " " + esc(l.unite)}</td>
          <td style="${st.cell};text-align:right;white-space:nowrap">${l.unite === "%" ? "—" : A(l.pu)}</td>
          <td style="${st.cell};text-align:right;white-space:nowrap">${A(l.montant)}</td></tr>`).join("")}</tbody></table>
      <div style="display:flex;justify-content:flex-end;page-break-inside:avoid"><div style="width:310px;display:grid;gap:5px;font-size:13px">
        ${r.remise ? `<div style="display:flex;justify-content:space-between"><span>${X.brut}</span><span>${A(r.brut)}</span></div>
          <div style="display:flex;justify-content:space-between;color:#9A7A3C"><span>${X.remise} ${N(r.remise_pct)} %</span><span>− ${A(r.remise)}</span></div>` : ""}
        <div style="display:flex;justify-content:space-between"><span>${X.ht}</span><b>${A(r.ht)}</b></div>
        <div style="display:flex;justify-content:space-between"><span>${X.tva} ${N(r.tva_pct)} %</span><span>${A(r.tva)}</span></div>
        <div style="display:flex;justify-content:space-between;font-size:18px;font-weight:700;color:#2E4A40;border-top:2px solid #2E4A40;padding-top:8px;margin-top:3px"><span>${X.ttc}</span><span>${A(r.ttc)}</span></div>
        <div style="display:flex;justify-content:space-between;color:#66716B;font-size:12px"><span>${X.acompte} (${N(r.acompte_pct)} %)</span><span>${A(r.acompte)}</span></div></div></div>
      ${d.conditions ? `<div style="margin-top:22px;page-break-inside:avoid"><div style="color:#9A7A3C;font-weight:600;font-size:11.5px;margin-bottom:4px">${X.cond}</div><div style="white-space:pre-wrap">${esc(d.conditions)}</div></div>` : ""}
      ${d.estimatif ? `<div style="font-size:11px;color:#66716B;margin-top:22px">${X.auto} ${X.fourchette} : ${A(r.min)} – ${A(r.max)}. ${X.etude}</div>`
        : `<div style="display:flex;justify-content:flex-end;margin-top:26px;page-break-inside:avoid"><div style="width:310px;height:90px;border:1px dashed #b9b3a5;border-radius:6px;padding:8px 10px;font-size:11px;color:#66716B">${X.bon}</div></div>`}
      <div style="font-size:10.5px;color:#66716B;margin-top:24px;border-top:1px solid #e4e1d9;padding-top:10px">Meublora · ${esc(lg(c.adresse || "", L))} · ${esc(c.telephone || "")} · ${esc(c.email || "")}${c.mentions ? "<br>" + esc(c.mentions) : ""}</div>
    </div>`;
  };
  let charge = null;
  const chargerPdf = () => charge || (charge = new Promise((ok, ko) => {
    if (window.html2pdf) return ok();
    const s = document.createElement("script"); s.src = "https://cdnjs.cloudflare.com/ajax/libs/html2pdf.js/0.10.1/html2pdf.bundle.min.js";
    s.onload = ok; s.onerror = () => { charge = null; ko(new Error("PDF indisponible (connexion).")); }; document.head.appendChild(s);
  }));
  /* fabrique le PDF du devis ; sortie : "save" (téléchargement) ou "blob" */
  const devisPDF = async (d, c, sortie = "save") => {
    await chargerPdf(); if (document.fonts) await document.fonts.ready;
    const boite = document.createElement("div"); boite.style.cssText = "position:fixed;left:0;top:0;width:794px;z-index:-1;opacity:0;pointer-events:none";
    boite.innerHTML = devisHTML(d, c); document.body.appendChild(boite);
    await Promise.all([...boite.querySelectorAll("img")].map((i) => i.complete ? 0 : new Promise((r) => (i.onload = i.onerror = r))));
    const w = html2pdf().set({ margin: [6, 0, 8, 0], filename: `${d.estimatif ? "estimation" : "devis"}-${d.numero}.pdf`, image: { type: "jpeg", quality: 0.95 },
      html2canvas: { scale: 2, useCORS: true, scrollX: 0, scrollY: 0 }, jsPDF: { unit: "mm", format: "a4", orientation: "portrait" }, pagebreak: { mode: ["css", "legacy"] } })
      .from(boite.firstElementChild);
    try { return sortie === "blob" ? await w.outputPdf("blob") : await w.save(); } finally { boite.remove(); }
  };

  return { api, esc, argent, nb, date, dateCourte, depuis, toast, reduire, compter, devisHTML, devisPDF,
    t, lg, dico, traduire, changerLangue, surLangue: (f) => ecouteurs.push(f), get lang() { return lang; } };
})();
