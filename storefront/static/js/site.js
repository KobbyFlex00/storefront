// Storefront behaviour: nav, scroll reveal, shop search/sort/filter, galleries, quick view, bag and checkout.
// Security: all store/customer text is inserted with textContent or setAttribute, never innerHTML (XSS-safe).
// Prices always come from the page's server data, never from localStorage.
(function () {
  "use strict";
  const data = JSON.parse(document.getElementById("store-data").textContent);
  const byId = new Map(data.products.map((p) => [p.id, p]));
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));
  const el = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const clamp = (n, lo, hi) => Math.min(hi, Math.max(lo, n));

  function money(minor) {
    const whole = Math.floor(minor / 100);
    const cents = minor % 100;
    return data.currency + whole.toLocaleString("en-US") + (cents ? "." + String(cents).padStart(2, "0") : "");
  }

  // Controls that only make sense with JS (qty steppers, search, add to bag) are hidden in the HTML.
  $$("[data-js-only]").forEach((n) => { n.hidden = false; });

  // ---------------------------------------------------------------- nav
  const nav = $(".nav");
  const toggle = $("#menu-toggle");
  const links = $("#nav-links");
  function setMenu(open) {
    links.classList.toggle("open", open);
    nav.classList.toggle("menu-open", open);
    toggle.setAttribute("aria-expanded", String(open));
  }
  if (toggle && links) {
    toggle.addEventListener("click", () => setMenu(!links.classList.contains("open")));
    links.addEventListener("click", (e) => { if (e.target.closest("a")) setMenu(false); });
  }
  let ticking = false;
  function onScroll() {
    nav.classList.toggle("scrolled", window.scrollY > 40);
    ticking = false;
  }
  window.addEventListener("scroll", () => {
    if (!ticking) { ticking = true; requestAnimationFrame(onScroll); }
  }, { passive: true });
  onScroll();

  // ---------------------------------------------------------------- reveal on scroll
  document.documentElement.classList.add("js-ready"); // turns off the CSS reveal fallback
  const revealables = $$("[data-reveal]");
  if (reduceMotion || !("IntersectionObserver" in window)) {
    revealables.forEach((n) => n.classList.add("in"));
  } else {
    const io = new IntersectionObserver((entries) => {
      let i = 0;
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        entry.target.style.setProperty("--d", Math.min(i++ * 0.07, 0.42) + "s");
        entry.target.classList.add("in");
        io.unobserve(entry.target);
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
    revealables.forEach((n) => io.observe(n));
  }

  // ---------------------------------------------------------------- dialogs (animated open/close)
  // A close in progress, per dialog, so reopening mid-animation can cancel it.
  const pendingClose = new WeakMap();
  function cancelClose(d) {
    const cancel = pendingClose.get(d);
    if (cancel) cancel();
    d.classList.remove("closing");
  }
  function openDialog(d) {
    if (!d) return;
    cancelClose(d);
    if (d.open) return;
    if (typeof d.showModal === "function") d.showModal();
    else d.setAttribute("open", "");
  }
  function closeDialog(d) {
    if (!d || !d.open || d.classList.contains("closing")) return;
    const stop = () => {
      d.removeEventListener("animationend", onEnd);
      clearTimeout(timer);
      pendingClose.delete(d);
    };
    const finish = () => {
      stop();
      d.classList.remove("closing");
      if (typeof d.close === "function") d.close();
      else d.removeAttribute("open");
    };
    // Only the dialog's own closing animation counts (child animations bubble up too).
    const onEnd = (e) => { if (e.target === d && d.classList.contains("closing")) finish(); };
    let timer = 0;
    if (reduceMotion) return finish();
    d.classList.add("closing");
    d.addEventListener("animationend", onEnd);
    pendingClose.set(d, stop);
    timer = setTimeout(() => { if (d.classList.contains("closing")) finish(); }, 400); // safety net
  }
  $$("dialog").forEach((d) => {
    d.addEventListener("click", (e) => {
      if (e.target === d || e.target.closest("[data-close]")) closeDialog(d);
    });
    d.addEventListener("cancel", (e) => { e.preventDefault(); closeDialog(d); });
  });

  // ---------------------------------------------------------------- toast
  const toast = $("#toast");
  let toastTimer = 0;
  function showToast(text) {
    if (!toast) return;
    $("#toast-text").textContent = text;
    toast.hidden = false;
    toast.style.animation = "none";
    void toast.offsetWidth; // restart the entrance animation
    toast.style.animation = "";
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { toast.hidden = true; }, 3200);
  }

  // ---------------------------------------------------------------- zoom
  const zoom = $("#zoom");
  function showZoom(src, alt) {
    if (!zoom) return;
    const img = $("#zoom-img");
    img.src = src;
    img.alt = alt || "";
    openDialog(zoom);
  }
  if (zoom) $("#zoom-img").addEventListener("click", () => closeDialog(zoom));

  // ---------------------------------------------------------------- gallery
  function initGallery(root) {
    const track = $(".gallery-track", root);
    if (!track) return;
    const imgs = $$("img", track);
    const thumbs = $$(".thumb", root);
    const prev = $(".gallery-nav.prev", root);
    const next = $(".gallery-nav.next", root);
    let index = 0;
    let dots = [];
    if (imgs.length > 1) {
      const wrap = el("div", "dots");
      wrap.setAttribute("aria-hidden", "true");
      dots = imgs.map(() => wrap.appendChild(el("span")));
      $(".gallery-stage", root).appendChild(wrap);
    }
    function mark(i) {
      index = i;
      thumbs.forEach((t, k) => t.classList.toggle("active", k === i));
      dots.forEach((d, k) => d.classList.toggle("on", k === i));
      if (prev) prev.disabled = i === 0;
      if (next) next.disabled = i === imgs.length - 1;
    }
    function goTo(i) {
      i = clamp(i, 0, imgs.length - 1);
      track.scrollTo({ left: i * track.clientWidth, behavior: reduceMotion ? "auto" : "smooth" });
      mark(i);
    }
    let raf = 0;
    track.addEventListener("scroll", () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        const w = track.clientWidth || 1;
        mark(clamp(Math.round(track.scrollLeft / w), 0, imgs.length - 1));
      });
    }, { passive: true });
    thumbs.forEach((t) => t.addEventListener("click", () => goTo(Number(t.dataset.goto))));
    [prev, next].forEach((b) => b && b.addEventListener("click", () => goTo(index + Number(b.dataset.step))));
    track.addEventListener("keydown", (e) => {
      if (e.key === "ArrowRight") { e.preventDefault(); goTo(index + 1); }
      if (e.key === "ArrowLeft") { e.preventDefault(); goTo(index - 1); }
    });
    imgs.forEach((img) => img.addEventListener("click", () => showZoom(img.currentSrc || img.src, img.alt)));
    mark(0);
  }
  $$("[data-gallery]").forEach(initGallery);

  // Builds the same markup as the gallery() Jinja macro, for the quick view.
  function buildGallery(p) {
    const root = el("div", "gallery");
    root.setAttribute("data-gallery", "");
    const stage = el("div", "gallery-stage");
    const track = el("div", "gallery-track");
    track.tabIndex = 0;
    track.setAttribute("aria-label", "Photos of " + p.name);
    if (!p.images.length) {
      const empty = el("div", "gallery-empty", p.name.slice(0, 1));
      empty.setAttribute("aria-hidden", "true");
      track.appendChild(empty);
    }
    p.images.forEach((src, i) => {
      const img = el("img");
      img.src = src;
      img.alt = p.name + (p.images.length > 1 ? ", photo " + (i + 1) : "");
      track.appendChild(img);
    });
    stage.appendChild(track);
    if (p.images.length > 1) {
      [["prev", "Previous photo", -1, "M15 5l-7 7 7 7"], ["next", "Next photo", 1, "M9 5l7 7-7 7"]].forEach(([cls, label, step, d]) => {
        const b = el("button", "gallery-nav " + cls);
        b.type = "button";
        b.dataset.step = String(step);
        b.setAttribute("aria-label", label);
        b.appendChild(svgIcon(d));
        stage.appendChild(b);
      });
    }
    root.appendChild(stage);
    if (p.images.length > 1) {
      const thumbs = el("div", "gallery-thumbs");
      p.images.forEach((src, i) => {
        const t = el("button", "thumb");
        t.type = "button";
        t.dataset.goto = String(i);
        t.setAttribute("aria-label", "Photo " + (i + 1));
        const im = el("img");
        im.src = src;
        im.alt = "";
        t.appendChild(im);
        thumbs.appendChild(t);
      });
      root.appendChild(thumbs);
    }
    return root;
  }
  function svgIcon(d) {
    const NS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("class", "ico");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "1.6");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    const path = document.createElementNS(NS, "path");
    path.setAttribute("d", d);
    svg.appendChild(path);
    return svg;
  }

  // ---------------------------------------------------------------- shop: filter, search, sort
  const grid = $("#grid");
  if (grid) {
    const cards = $$(".card", grid);
    const search = $("#shop-search");
    const sort = $("#shop-sort");
    const noResults = $("#no-results");
    const count = $("#result-count");
    let filter = "";
    function apply() {
      const q = (search ? search.value : "").trim().toLowerCase();
      const mode = sort ? sort.value : "featured";
      const ordered = cards.slice().sort((a, b) => {
        if (mode === "price-asc") return a.dataset.price - b.dataset.price;
        if (mode === "price-desc") return b.dataset.price - a.dataset.price;
        if (mode === "newest") return (b.dataset.created || "").localeCompare(a.dataset.created || "");
        return a.dataset.index - b.dataset.index;
      });
      let shown = 0;
      ordered.forEach((card) => {
        const match = (!filter || card.dataset.category === filter) && (!q || card.dataset.name.indexOf(q) !== -1);
        card.hidden = !match;
        if (match) {
          shown += 1;
          card.classList.add("in"); // no reveal delay for cards brought in by a filter
        }
        grid.appendChild(card);
      });
      if (noResults) noResults.hidden = shown > 0;
      if (count) count.textContent = shown + (shown === 1 ? " piece" : " pieces");
    }
    $$(".chip[data-filter]").forEach((chip) => {
      chip.addEventListener("click", () => {
        filter = chip.dataset.filter;
        $$(".chip[data-filter]").forEach((c) => {
          c.classList.toggle("active", c === chip);
          c.setAttribute("aria-pressed", String(c === chip));
        });
        apply();
      });
    });
    if (search) search.addEventListener("input", apply);
    if (sort) sort.addEventListener("change", apply);
    const clear = $("#clear-search");
    if (clear) clear.addEventListener("click", () => {
      if (search) search.value = "";
      const all = $(".chip[data-filter='']");
      if (all) all.click(); else apply();
    });
  }

  // ---------------------------------------------------------------- buy box (quick view + product page)
  // root contains [data-sizes], [data-qty], [data-qty-value], [data-hint], [data-add], [data-ask].
  function buyBox(root) {
    const sizesEl = $("[data-sizes]", root);
    const qtyOut = $("[data-qty-value]", root);
    const hint = $("[data-hint]", root);
    const addBtn = $("[data-add]", root);
    const ask = $("[data-ask]", root);
    let product = null;
    let size = "";
    let qty = 1;
    function setQty(n) { qty = clamp(n, 1, 20); if (qtyOut) qtyOut.textContent = String(qty); }
    $$("[data-qty]", root).forEach((b) => b.addEventListener("click", () => setQty(qty + Number(b.dataset.qty))));
    function renderSizes() {
      if (!sizesEl) return;
      sizesEl.replaceChildren();
      sizesEl.hidden = !product.sizes.length;
      product.sizes.forEach((s) => {
        const b = el("button", "size" + (s === size ? " active" : ""), s);
        b.type = "button";
        b.setAttribute("role", "radio");
        b.setAttribute("aria-checked", String(s === size));
        b.addEventListener("click", () => {
          size = s;
          $$(".size", sizesEl).forEach((x) => {
            x.classList.toggle("active", x === b);
            x.setAttribute("aria-checked", String(x === b));
          });
          if (hint) hint.textContent = "";
        });
        sizesEl.appendChild(b);
      });
    }
    function setProduct(p) {
      product = p;
      size = p.sizes.length === 1 ? p.sizes[0] : "";
      setQty(1);
      renderSizes();
      if (hint) hint.textContent = p.soldOut ? "This piece is sold out. Ask us about a restock or made-to-order." : "";
      if (addBtn) {
        addBtn.disabled = p.soldOut;
        addBtn.textContent = p.soldOut ? "Sold out" : "Add to bag";
      }
    }
    if (addBtn) addBtn.addEventListener("click", () => {
      if (!product || product.soldOut) return;
      if (product.sizes.length > 1 && !size) {
        if (hint) hint.textContent = "Please choose a size.";
        if (sizesEl && !reduceMotion) {
          sizesEl.classList.remove("shake");
          void sizesEl.offsetWidth;
          sizesEl.classList.add("shake");
        }
        return;
      }
      addToBag(product, size, qty);
      root.dispatchEvent(new CustomEvent("added"));
    });
    if (ask) ask.addEventListener("click", (e) => {
      const items = $("#enquiry-items");
      if (product && items) {
        const line = product.name + (size ? " (size " + size + ")" : "");
        items.value = items.value ? items.value + "\n" + line : line;
      }
      if (items) closeDialog($("#quick"));
      else e.stopPropagation();
    });
    return { setProduct };
  }

  // Product page
  const pdpBuy = $(".pdp [data-buy]");
  if (pdpBuy) {
    const p = byId.get(Number(pdpBuy.dataset.productId));
    if (p) buyBox(pdpBuy).setProduct(p);
  }

  // Quick view
  const quick = $("#quick");
  const quickBuy = quick ? buyBox($("[data-buy]", quick)) : null;
  if (quick) $("[data-buy]", quick).addEventListener("added", () => closeDialog(quick));
  function showQuick(p) {
    $("#quick-name").textContent = p.name;
    $("#quick-price").textContent = p.priceText;
    $("#quick-was").textContent = p.wasText;
    $("#quick-desc").textContent = p.description;
    $("#quick-more").setAttribute("href", p.url);
    const media = $("#quick-media");
    media.replaceChildren(buildGallery(p));
    initGallery($("[data-gallery]", media));
    quickBuy.setProduct(p);
    openDialog(quick);
  }
  document.addEventListener("click", (e) => {
    const link = e.target.closest("a[data-product]");
    if (!link || !quick || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
    const p = byId.get(Number(link.dataset.product));
    if (!p) return; // unknown product: just follow the link
    e.preventDefault();
    showQuick(p);
  });

  // ---------------------------------------------------------------- bag
  const KEY = "storefront-bag-v1";
  const cartDialog = $("#cart");
  let bag = [];

  function load() {
    try {
      const raw = JSON.parse(localStorage.getItem(KEY) || "[]");
      // Keep only lines for products that are still on sale; prices always come from the page.
      return Array.isArray(raw)
        ? raw.filter((l) => l && byId.has(l.id) && !byId.get(l.id).soldOut)
            .map((l) => ({ id: l.id, size: String(l.size || "").slice(0, 20), qty: clamp(l.qty | 0, 1, 20) }))
        : [];
    } catch (e) {
      return [];
    }
  }
  // Another tab may have changed the bag: always start a change from what is stored.
  let storageWorks = true;
  function update(change) {
    if (storageWorks) bag = load();
    change();
    save();
  }
  function changeQty(id, size, delta) {
    update(() => {
      const i = bag.findIndex((l) => l.id === id && l.size === size);
      if (i < 0) return;
      bag[i].qty += delta;
      if (bag[i].qty < 1) bag.splice(i, 1);
      else bag[i].qty = clamp(bag[i].qty, 1, 20);
    });
  }
  function save() {
    try { localStorage.setItem(KEY, JSON.stringify(bag)); } catch (e) { storageWorks = false; /* bag lasts this visit */ }
    render();
  }
  function total() { return bag.reduce((sum, l) => sum + byId.get(l.id).price * l.qty, 0); }
  function itemCount() { return bag.reduce((n, l) => n + l.qty, 0); }

  function addToBag(p, size, qty) {
    if (!data.cart) return;
    update(() => {
      const existing = bag.find((l) => l.id === p.id && l.size === size);
      if (existing) existing.qty = clamp(existing.qty + qty, 1, 20);
      else bag.push({ id: p.id, size: size, qty: qty });
    });
    const badge = $("#cart-count");
    if (badge && !reduceMotion) {
      badge.classList.remove("bump");
      void badge.offsetWidth;
      badge.classList.add("bump");
    }
    showToast("Added " + p.name + (size ? " · " + size : "") + " to your bag");
  }

  function render() {
    if (!data.cart) return;
    const count = itemCount();
    const badge = $("#cart-count");
    badge.textContent = String(count);
    badge.hidden = count === 0;
    const bar = $("#bagbar");
    if (bar) {
      bar.hidden = count === 0;
      $("#bagbar-count").textContent = String(count);
      $("#bagbar-total").textContent = money(total());
    }
    const list = $("#cart-lines");
    list.replaceChildren();
    bag.forEach((l) => {
      const p = byId.get(l.id);
      const li = el("li", "line");
      if (p.images[0]) {
        const im = el("img", "line-img");
        im.src = p.images[0];
        im.alt = "";
        li.appendChild(im);
      } else {
        li.appendChild(el("div", "line-img"));
      }
      const info = el("div", "line-info");
      const name = el("a", "line-name", p.name);
      name.setAttribute("href", p.url);
      const nameP = el("p");
      nameP.appendChild(name);
      info.appendChild(nameP);
      info.appendChild(el("p", "muted small", (l.size ? "Size " + l.size + " · " : "") + money(p.price)));
      const qty = el("div", "stepper stepper-sm line-qty");
      const minus = el("button", null, "−");
      const plus = el("button", null, "+");
      minus.type = plus.type = "button";
      minus.setAttribute("aria-label", l.qty === 1 ? "Remove " + p.name : "One fewer " + p.name);
      plus.setAttribute("aria-label", "One more " + p.name);
      minus.addEventListener("click", () => changeQty(l.id, l.size, -1));
      plus.addEventListener("click", () => changeQty(l.id, l.size, 1));
      const out = el("output", null, String(l.qty));
      qty.append(minus, out, plus);
      info.appendChild(qty);
      li.appendChild(info);
      li.appendChild(el("p", "line-total", money(p.price * l.qty)));
      list.appendChild(li);
    });
    $("#cart-empty").hidden = bag.length > 0;
    $("#cart-foot").hidden = bag.length === 0;
    $("#cart-total").textContent = money(total());
  }

  function whatsappMessage() {
    const lines = ["Hi " + data.store + "! I'd like to order:", ""];
    bag.forEach((l, i) => {
      const p = byId.get(l.id);
      lines.push((i + 1) + ". " + p.name + (l.size ? " — Size " + l.size : "") + " × " + l.qty + " — " + money(p.price * l.qty));
    });
    lines.push("", "Total: " + money(total()));
    const loc = $("#cart-location").value.trim();
    if (loc) lines.push("Delivery to: " + loc);
    return lines.join("\n");
  }

  if (data.cart && cartDialog) {
    bag = load();
    window.addEventListener("storage", (e) => {
      if (e.key === KEY || e.key === null) { bag = load(); render(); }
    });
    window.__storefrontMessage = whatsappMessage; // used by the end-to-end test
    const openBag = () => { render(); openDialog(cartDialog); };
    const opener = $("#cart-open");
    opener.hidden = false;
    opener.addEventListener("click", openBag);
    const bar = $("#bagbar");
    if (bar) bar.addEventListener("click", openBag);
    const toastAction = $("#toast-action");
    if (toastAction) toastAction.addEventListener("click", () => { toast.hidden = true; openBag(); });

    $("#cart-send").addEventListener("click", () => {
      if (!bag.length || !data.whatsapp) return;
      const url = "https://wa.me/" + encodeURIComponent(data.whatsapp) + "?text=" + encodeURIComponent(whatsappMessage());
      window.open(url, "_blank", "noopener");
    });

    // -------------------------------------------------------------- Paystack
    const payBtn = $("#pay-now");
    if (data.paystack && payBtn) {
      payBtn.addEventListener("click", async () => {
        const hint = $("#pay-hint");
        const body = {
          name: $("#pay-name").value.trim(),
          phone: $("#pay-phone").value.trim(),
          email: $("#pay-email").value.trim(),
          location: $("#cart-location").value.trim(),
          items: bag.map((l) => ({ id: l.id, size: l.size, qty: l.qty })),
        };
        if (!body.name || !body.phone || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(body.email)) {
          hint.textContent = "Please add your name, phone and email.";
          return;
        }
        hint.textContent = "";
        payBtn.disabled = true;
        payBtn.textContent = "Opening secure checkout…";
        try {
          const resp = await fetch(data.checkoutUrl, {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-CSRFToken": data.csrf },
            body: JSON.stringify(body),
            credentials: "same-origin",
          });
          const out = await resp.json().catch(() => ({}));
          if (resp.ok && typeof out.url === "string" && out.url.indexOf("https://checkout.paystack.com/") === 0) {
            window.location.href = out.url;
            return;
          }
          hint.textContent = out.error || "Payment couldn't start. Please try again or use WhatsApp.";
        } catch (e) {
          hint.textContent = "Network problem. Please try again or use WhatsApp.";
        }
        payBtn.disabled = false;
        payBtn.textContent = "Pay now · card or Mobile Money";
      });
    }
    render();
  }
})();
