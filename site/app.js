(function () {
  const cfg = window.SHOP_CONFIG;
  if (!cfg) return;

  const COLORS = [
    { id: "black", name: "Чорний", dot: "#111610", fill: "#0b1409", stroke: "#b6f26b" },
    { id: "white", name: "Білий", dot: "#e7ffba", fill: "#28401b", stroke: "#ddff9e" },
    { id: "blue", name: "Синій фірмовий", dot: "#2652ff", fill: "#142910", stroke: "#b6f26b" },
    { id: "graphite", name: "Графіт", dot: "#55614a", fill: "#192914", stroke: "#a0d95a" }
  ];

  const GARMENT_SHAPES = {
    tshirt: "M68 22 L88 15 Q110 28 132 15 L152 22 L192 50 L178 82 L154 68 L154 176 L66 176 L66 68 L42 82 L28 50 Z",
    hoodie: "M68 24 L88 14 Q110 28 132 14 L152 24 L200 62 L182 132 L164 126 L154 80 L154 176 L66 176 L66 80 L56 126 L38 132 L20 62 Z",
    client_item: "M68 22 L88 15 Q110 28 132 15 L152 22 L192 50 L178 82 L154 68 L154 176 L66 176 L66 68 L42 82 L28 50 Z"
  };

  const PRINT_TRANSFORMS = {
    a4_1: { transform: "translate(84, 58) scale(0.92)", label: "A4" },
    a3_1: { transform: "translate(76, 48) scale(1.22)", label: "A3" },
    a4_2: { transform: "translate(84, 58) scale(0.92)", label: "A4×2" },
    a3_2: { transform: "translate(76, 48) scale(1.22)", label: "A3×2" }
  };

  const state = {
    garmentId: cfg.garments[0].id,
    variantId: cfg.printVariants[0].id,
    colorId: COLORS[0].id,
    customDesign: false,
    qty: 1,
    printIdea: ""
  };

  function formatMoney(amount) {
    return `${Math.round(amount).toLocaleString("uk-UA")}\u00A0${cfg.currency}`;
  }

  function getDiscountInfo(qty) {
    const sorted = [...cfg.bulkDiscounts].sort((a, b) => b.minQty - a.minQty);
    const bulkRule = sorted.find((rule) => qty >= rule.minQty);
    const bulkPct = bulkRule ? bulkRule.percent : 0;
    const preorderPct = cfg.mode === "preorder" ? (cfg.preorderDiscountPercent || 0) : 0;

    if (bulkPct >= preorderPct && bulkPct > 0) {
      return { percent: bulkPct, label: `Знижка за тираж (−${bulkPct}%)` };
    }
    if (preorderPct > 0) {
      return { percent: preorderPct, label: `Знижка передзамовлення (−${preorderPct}%)` };
    }
    return { percent: 0, label: "" };
  }

  function calculateTotals() {
    const garment = cfg.garments.find((g) => g.id === state.garmentId) || cfg.garments[0];
    const variant = cfg.printVariants.find((v) => v.id === state.variantId) || cfg.printVariants[0];
    const color = COLORS.find((c) => c.id === state.colorId) || COLORS[0];
    const qty = Math.max(1, Math.min(500, Number(state.qty) || 1));

    const baseVariantPrice = garment.prices[variant.id] || 0;
    const designFee = state.customDesign ? garment.customDesignFee || 0 : 0;
    const unitRaw = baseVariantPrice + designFee;

    const discount = getDiscountInfo(qty);
    const unitFinal = Math.round(unitRaw * (1 - discount.percent / 100));
    const total = unitFinal * qty;

    return { garment, variant, color, qty, designFee, unitRaw, discount, unitFinal, total };
  }

  function buildBotDeepLink(calc) {
    if (!cfg.telegramBotUsername) return "#contact";
    const designFlag = state.customDesign ? 1 : 0;
    const payload = `o--${calc.garment.id}--${calc.variant.id}--${calc.qty}--${designFlag}`;
    return `https://t.me/${cfg.telegramBotUsername}?start=${encodeURIComponent(payload)}`;
  }

  function applyStaticBrandInfo() {
    document.title = `${cfg.brandName} :: CRT_TV`;
    document.querySelectorAll("[data-brand-name]").forEach((el) => {
      el.textContent = cfg.brandName;
    });
    document.querySelectorAll("[data-tagline]").forEach((el) => {
      el.textContent = cfg.tagline;
    });

    const banner = cfg.statusBanner[cfg.mode] || cfg.statusBanner.preorder;
    document.getElementById("status-badge").textContent = banner.badge;
    document.getElementById("status-text").textContent = banner.text;
    document.getElementById("summary-mode-tag").textContent =
      cfg.mode === "preorder" ? `PREORDER −${cfg.preorderDiscountPercent}%` : "ONLINE";

    const faqStatus = document.getElementById("faq-status-answer");
    if (faqStatus) faqStatus.textContent = banner.text;

    const botUrl = `https://t.me/${cfg.telegramBotUsername}`;
    const mgrUrl = `https://t.me/${cfg.telegramManagerUsername}`;
    ["header-bot-link", "hero-bot-link", "footer-bot-link"].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.href = botUrl;
    });

    const mgrEl = document.getElementById("footer-manager-link");
    if (mgrEl) mgrEl.href = mgrUrl;

    ["hero-insta-link", "footer-insta-link", "footer-insta-text"].forEach((id) => {
      const el = document.getElementById(id);
      if (el && cfg.instagramUrl) el.href = cfg.instagramUrl;
    });
    const instaTextEl = document.getElementById("footer-insta-text");
    if (instaTextEl) instaTextEl.textContent = cfg.instagramHandle;
  }

  function renderOptions() {
    const selectedGarment = cfg.garments.find((g) => g.id === state.garmentId) || cfg.garments[0];

    document.getElementById("garment-options").innerHTML = cfg.garments
      .map((g) => {
        const active = g.id === state.garmentId ? "is-active" : "";
        return `
          <button type="button" class="option-btn ${active}" data-garment="${g.id}">
            <span class="option-btn__title">${g.name}</span>
            <span class="option-btn__meta">
              <span>${g.note}</span>
              <span class="option-btn__price">від\u00A0${formatMoney(g.prices.a4_1)}</span>
            </span>
          </button>`;
      })
      .join("");

    document.getElementById("size-options").innerHTML = cfg.printVariants
      .map((v) => {
        const active = v.id === state.variantId ? "is-active" : "";
        const price = selectedGarment.prices[v.id] || 0;
        return `
          <button type="button" class="option-btn ${active}" data-variant="${v.id}">
            <span class="option-btn__title">${v.name}</span>
            <span class="option-btn__meta">
              <span>${v.note}</span>
              <span class="option-btn__price">${formatMoney(price)}</span>
            </span>
          </button>`;
      })
      .join("");

    document.getElementById("color-options").innerHTML = COLORS.map((c) => {
      const active = c.id === state.colorId ? "is-active" : "";
      return `
        <button type="button" class="swatch-btn ${active}" data-color="${c.id}">
          <span class="swatch-dot" style="background:${c.dot}"></span>
          <span>${c.name}</span>
        </button>`;
    }).join("");

    document.getElementById("custom-design-price").textContent = `+${formatMoney(selectedGarment.customDesignFee)}`;
  }

  function updatePreview(calc) {
    const body = document.getElementById("garment-body");
    const hood = document.getElementById("garment-hood");
    const collar = document.getElementById("garment-collar");
    const printZone = document.getElementById("print-zone");
    const label = document.getElementById("svg-print-label");

    body.setAttribute("d", GARMENT_SHAPES[calc.garment.id] || GARMENT_SHAPES.tshirt);
    body.setAttribute("fill", calc.color.fill);
    body.setAttribute("stroke", calc.color.stroke);
    collar.setAttribute("stroke", calc.color.stroke);

    if (hood) {
      const isHoodie = calc.garment.id === "hoodie";
      hood.style.display = isHoodie ? "" : "none";
      hood.setAttribute("fill", calc.color.fill);
      hood.setAttribute("stroke", calc.color.stroke);
      collar.style.display = isHoodie ? "none" : "";
    }

    const pt = PRINT_TRANSFORMS[calc.variant.id] || PRINT_TRANSFORMS.a4_1;
    printZone.setAttribute("transform", pt.transform);
    label.textContent = pt.label;

    const shortFormat = calc.variant.id.includes("a3") ? "A3" : "A4";
    document.getElementById("preview-label").textContent = `${calc.garment.name} · ${shortFormat}`;
    document.getElementById("preview-color-name").textContent = calc.color.name;
    document.getElementById("preview-sides-note").textContent = calc.variant.id.endsWith("_2")
      ? "Друк з двох сторін"
      : "Друк з однієї сторони";
  }

  function updateSummary() {
    const calc = calculateTotals();

    document.getElementById("sum-garment").textContent = calc.garment.name;
    document.getElementById("sum-size").textContent = calc.variant.name;
    document.getElementById("sum-color").textContent = calc.color.name;
    document.getElementById("sum-design").textContent = state.customDesign
      ? `Індивідуальний (+${formatMoney(calc.designFee)})`
      : "Готовий макет";
    document.getElementById("sum-qty").textContent = `${calc.qty}\u00A0шт.`;
    document.getElementById("sum-unit-raw").textContent = formatMoney(calc.unitRaw);
    document.getElementById("sum-total").textContent = formatMoney(calc.total);

    const discountRow = document.getElementById("sum-discount-row");
    if (calc.discount.percent > 0) {
      discountRow.hidden = false;
      document.getElementById("sum-discount-label").textContent = calc.discount.label;
      document.getElementById("sum-discount").textContent = `−${formatMoney(calc.unitRaw * calc.qty - calc.total)}`;
    } else {
      discountRow.hidden = true;
    }

    document.getElementById("calc-bot-cta").href = buildBotDeepLink(calc);
    updatePreview(calc);
  }

  function scrollInsideTv(selector) {
    const container = document.getElementById("tv-scroll");
    const target = document.querySelector(selector);
    if (!container || !target) return;
    const top = target.offsetTop - 12;
    container.scrollTo({ top: Math.max(0, top), behavior: "smooth" });
  }

  function savePrintIdea() {
    const input = document.getElementById("idea-input");
    const msg = document.getElementById("idea-saved-msg");
    const ideaLine = document.getElementById("preview-idea-line");
    const val = (input.value || "").trim();
    if (!val) return;
    state.printIdea = val;
    ideaLine.hidden = false;
    ideaLine.textContent = `Ідея принта: "${val}"`;
    msg.textContent = `[OK] Збережено в заявку: "${val}"`;
    input.value = "";
  }

  function bindEvents() {
    document.querySelectorAll("[data-jump]").forEach((el) => {
      el.addEventListener("click", (e) => {
        e.preventDefault();
        scrollInsideTv(el.dataset.jump);
      });
    });

    document.getElementById("idea-save-btn").addEventListener("click", savePrintIdea);
    document.getElementById("idea-input").addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        savePrintIdea();
      }
    });

    document.getElementById("garment-options").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-garment]");
      if (!btn) return;
      state.garmentId = btn.dataset.garment;
      renderOptions();
      updateSummary();
    });

    document.getElementById("size-options").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-variant]");
      if (!btn) return;
      state.variantId = btn.dataset.variant;
      renderOptions();
      updateSummary();
    });

    document.getElementById("color-options").addEventListener("click", (e) => {
      const btn = e.target.closest("[data-color]");
      if (!btn) return;
      state.colorId = btn.dataset.color;
      renderOptions();
      updateSummary();
    });

    document.getElementById("custom-design-toggle").addEventListener("change", (e) => {
      state.customDesign = e.target.checked;
      updateSummary();
    });

    const qtyInput = document.getElementById("qty-input");
    const setQty = (val) => {
      state.qty = Math.max(1, Math.min(500, Number(val) || 1));
      qtyInput.value = state.qty;
      updateSummary();
    };

    document.getElementById("qty-minus").addEventListener("click", () => setQty(state.qty - 1));
    document.getElementById("qty-plus").addEventListener("click", () => setQty(state.qty + 1));
    qtyInput.addEventListener("input", (e) => setQty(e.target.value));

    document.querySelectorAll("[data-qty]").forEach((chip) => {
      chip.addEventListener("click", () => setQty(chip.dataset.qty));
    });

    document.getElementById("copy-order-btn").addEventListener("click", async () => {
      const c = calculateTotals();
      const lines = [
        `Заявка в ${cfg.brandName}:`,
        `• Виріб: ${c.garment.name}`,
        `• Формат: ${c.variant.name}`,
        `• Колір: ${c.color.name}`,
        `• Дизайн: ${state.customDesign ? "Індивідуальний дизайн" : "Свій макет"}`,
        `• Кількість: ${c.qty} шт.${c.discount.percent ? ` (-${c.discount.percent}%)` : ""}`,
        `• Орієнтовно: ${formatMoney(c.total)}`
      ];
      if (state.printIdea) {
        lines.push(`• Ідея принта: ${state.printIdea}`);
      }
      const text = lines.join("\n");

      const feedback = document.getElementById("copy-feedback");
      try {
        await navigator.clipboard.writeText(text);
        feedback.textContent = "Розрахунок скопійовано — надішліть у Telegram чи Instagram!";
      } catch {
        feedback.textContent = text;
      }
      setTimeout(() => {
        feedback.textContent = "";
      }, 4000);
    });
  }

  applyStaticBrandInfo();
  renderOptions();
  updateSummary();
  bindEvents();
})();
