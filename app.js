
(() => {
  "use strict";

  // ==========================================
  // NEXAR STARS MARKET
  // FRONTEND APPLICATION
  // ==========================================

  const API_BASE = "https://lefdauuovr.apps.bot-hosting.cloud";

  const $ = (id) => document.getElementById(id);
  const tg = window.Telegram?.WebApp;

  let currentUser = null;
  let catalog = null;
  let orders = [];
  let isAuthenticated = false;
  let isSubmittingOrder = false;
  let activeTab = "home";

  // ==========================================
  // HELPERS
  // ==========================================

  function setText(id, value) {
    const element = $(id);
    if (element) element.textContent = value ?? "";
  }

  function formatNumber(value) {
    return new Intl.NumberFormat("uz-UZ").format(Number(value) || 0);
  }

  function formatMoney(value) {
    return formatNumber(value) + " so‘m";
  }

  function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#039;"
    })[char]);
  }

  function showToast(message) {
    const element = $("toast");

    if (!element) {
      console.log("[NEXAR]", message);
      return;
    }

    element.textContent = message;
    element.classList.add("show");

    clearTimeout(showToast.timer);

    showToast.timer = setTimeout(() => {
      element.classList.remove("show");
    }, 2800);
  }

  function getErrorMessage(error) {
    if (Array.isArray(error?.detail)) {
      return error.detail
        .map((item) =>
          (item.msg || "Noto‘g‘ri ma’lumot").replace(/^Value error, /, "")
        )
        .join(", ");
    }

    return error?.detail || error?.message ||
      "Kutilmagan xatolik yuz berdi.";
  }

  // ==========================================
  // TELEGRAM USER DATA
  // ==========================================

  function getTelegramUser() {
    return tg?.initDataUnsafe?.user || {};
  }

  function getTelegramProfileData(apiUser = {}) {
    const telegramUser = getTelegramUser();

    const sameUser =
      telegramUser.id &&
      String(telegramUser.id) === String(apiUser.telegram_id);

    return {
      ...apiUser,
      first_name: sameUser
        ? telegramUser.first_name || apiUser.first_name || ""
        : apiUser.first_name || "",
      last_name: sameUser
        ? telegramUser.last_name || apiUser.last_name || ""
        : apiUser.last_name || "",
      username: sameUser
        ? telegramUser.username || apiUser.username || ""
        : apiUser.username || "",
      photo_url: sameUser
        ? telegramUser.photo_url || apiUser.photo_url || ""
        : apiUser.photo_url || ""
    };
  }

  function getUserFullName(user = currentUser) {
    if (!user) return "Foydalanuvchi";

    return [
      user.first_name || "",
      user.last_name || ""
    ].filter(Boolean).join(" ") || "Foydalanuvchi";
  }

  function createProfileImage(user, className = "") {
    const wrapper = document.createElement("div");
    wrapper.className = className;

    const firstName = user?.first_name || "N";
    const initial = firstName.trim().charAt(0).toUpperCase() || "N";

    wrapper.textContent = initial;

    if (user?.photo_url && /^https:\/\//i.test(user.photo_url)) {
      const image = document.createElement("img");

      image.src = user.photo_url;
      image.alt = "Telegram profile";
      image.referrerPolicy = "no-referrer";

      image.style.width = "100%";
      image.style.height = "100%";
      image.style.objectFit = "cover";
      image.style.borderRadius = "inherit";

      image.onerror = () => {
        image.remove();
        wrapper.textContent = initial;
      };

      wrapper.replaceChildren(image);
    }

    return wrapper;
  }

  // ==========================================
  // API REQUEST
  // ==========================================

  async function apiRequest(path, options = {}) {
    let response;

    try {
      response = await fetch(API_BASE + path, {
        ...options,
        headers: {
          ...(options.headers || {}),
          ...(options.body ? { "Content-Type": "application/json" } : {})
        }
      });
    } catch (_) {
      throw new Error(
        "Server bilan bog‘lanib bo‘lmadi. Internetni tekshiring."
      );
    }

    let data = {};

    try {
      data = await response.json();
    } catch (_) {
      data = {};
    }

    if (!response.ok) {
      throw new Error(getErrorMessage(data));
    }

    return data;
  }

  // ==========================================
  // TELEGRAM INITIALIZATION
  // ==========================================

  if (tg) {
    try {
      tg.ready();
      tg.expand();
      tg.setHeaderColor("#ffffff");
      tg.setBackgroundColor("#ffffff");
    } catch (error) {
      console.warn("Telegram initialization:", error);
    }
  }

  // ==========================================
  // THEME
  // ==========================================

  try {
    if (localStorage.getItem("nexar-theme") === "dark") {
      document.body.classList.add("dark");
      // Ilova qayta ochilganda Telegram tepasi ham qorong‘u bo‘lsin.
      tg?.setHeaderColor("#111c30");
      tg?.setBackgroundColor("#111c30");
    }
  } catch (_) {}

  function toggleTheme() {
    const isDark = document.body.classList.toggle("dark");

    try {
      localStorage.setItem("nexar-theme", isDark ? "dark" : "light");
    } catch (_) {}

    try {
      if (tg) {
        tg.setHeaderColor(isDark ? "#111c30" : "#ffffff");
        tg.setBackgroundColor(isDark ? "#111c30" : "#ffffff");
      }
    } catch (_) {}
  }

  let themeSwitches = 0;

  $("themeToggle")?.addEventListener("click", () => {
    const root = document.documentElement;

    // Kartalar alohida kechikmasin: hammasi bir vaqtda almashadi.
    root.classList.add("theme-switching");
    themeSwitches += 1;

    const finish = () => {
      themeSwitches -= 1;
      if (!themeSwitches) root.classList.remove("theme-switching");
    };

    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    if (document.startViewTransition && !calm) {
      // Eski ko‘rinish yangisiga silliq singib o‘tadi.
      const transition = document.startViewTransition(toggleTheme);
      transition.ready.catch(() => {});
      transition.finished.then(finish, finish);
    } else {
      toggleTheme();
      requestAnimationFrame(() => requestAnimationFrame(finish));
    }
  });

  // ==========================================
  // MODAL
  // ==========================================

  const modal = $("modalBackdrop");
  const amountInput = $("amountInput");
  const modalDescription = $("modalDescription");

  const amountLabel = document.querySelector(
    'label[for="amountInput"]'
  );

  let targetInput = null;
  let targetLabel = null;
  let pricePreview = null;
  let orderProfile = null;
  let recipientProfile = null;
  let recipientTimer = null;
  let recipientRequest = 0;
  let currentService = null;
  let modalService = null; // ochiq turgan xizmat oynasi
  let catalogRefresh = null; // ketayotgan katalog so‘rovi
  let authRequest = null; // ketayotgan kirish so‘rovi
  let durationLabel = null;
  let durationSelect = null;
  let giftLabel = null;
  let giftInput = null;

  // Select mavjud input uslubida chiziladi. Birinchi qoida kerak, chunki
  // style.css'dagi .input-label{display:block} hidden atributini bekor qiladi.
  const serviceStyle = document.createElement("style");
  serviceStyle.id = "nexarServiceStyles";
  serviceStyle.textContent = `
    .modal-symbol svg {
      width: 26px;
      height: 26px;
    }

    .modal .input-label[hidden] {
      display: none;
    }

    .modal select {
      width: 100%;
      height: 48px;
      border: 1px solid #d8e2f1;
      border-radius: 13px;
      padding: 0 13px;
      background: #fff;
      color: #17233b;
      font: 500 14px Inter, sans-serif;
      outline: none;
    }

    .modal select:focus {
      border-color: #6e91bd;
    }

    body.dark .modal select {
      background: #172943;
      color: #fff;
      border-color: #405575;
    }

    /* Past ekranda (yoki klaviatura ochilganda) oyna ichida aylantiriladi. */
    .modal {
      max-height: calc(100vh - 40px);
      overflow-y: auto;
    }

    /* Uzun xabarlar ekran chetidan kesilmasin. */
    .toast {
      width: max-content;
      max-width: calc(100% - 32px);
      white-space: normal;
      text-align: center;
    }

    .balance-presets {
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 9px;
      margin: 10px 0 12px;
    }

    .balance-presets[hidden] {
      display: none !important;
    }

    .balance-preset {
      min-height: 43px;
      border: 1px solid #d8e2f1;
      border-radius: 12px;
      background: #fff;
      color: #203858;
      font: 600 12px Inter, sans-serif;
      cursor: pointer;
    }

    .balance-preset.selected {
      border-color: #559cff;
      background: #e7f1ff;
      color: #174b83;
      box-shadow: 0 0 0 2px #559cff33;
    }

    body.dark .balance-preset {
      background: #172943;
      color: #eaf2ff;
      border-color: #405575;
    }

    body.dark .balance-preset.selected {
      background: #29476b;
      border-color: #79b2ff;
    }
`;
  document.head.appendChild(serviceStyle);

  function closeModal(force = false) {
    if (isSubmittingOrder && !force) return;

    if (modal) modal.hidden = true;

    const button = $("modalAction");
    if (button) button.disabled = false;
  }

  function resetModalDescription() {
    if (!modalDescription) return;

    modalDescription.style.whiteSpace = "normal";
    modalDescription.style.textAlign = "";
    modalDescription.style.maxHeight = "";
    modalDescription.style.overflowY = "";
  }

  // Xizmat oynasi tepasida bosh sahifadagi kartaning ikonkasi turadi.
  function setModalSymbol(symbol, serviceId) {
    const element = $("modalSymbol");
    const icon = serviceId
      ? document.querySelector(`[data-service="${serviceId}"] .service-icon svg`)
      : null;

    if (element && icon) {
      element.replaceChildren(icon.cloneNode(true));
      return;
    }

    setText("modalSymbol", symbol);
  }

  function openModal({
    title,
    description,
    symbol = "✦",
    serviceId = "",
    actionLabel = "Davom etish",
    showAmount = false,
    compactHeader = false,
    onAction = closeModal
  }) {
    modalService = null;
    setText("modalTitle", title);
    setText("modalDescription", description);
    setModalSymbol(symbol, serviceId);
    setText("modalAction", actionLabel);

    const modalTitleElement = $("modalTitle");
    const modalSymbolElement = $("modalSymbol");

    if (modalTitleElement) {
      modalTitleElement.style.display = compactHeader ? "none" : "";
    }
    if (modalSymbolElement) {
      modalSymbolElement.style.display = compactHeader ? "none" : "";
    }
    if (modal && compactHeader) {
      modal.setAttribute("aria-label", "Balansni to‘ldirish");
    } else if (modal) {
      modal.removeAttribute("aria-label");
    }

    resetModalDescription();

    if (modalDescription) {
      modalDescription.style.whiteSpace = "pre-line";
    }

    if (amountInput) {
      amountInput.hidden = !showAmount;
      amountInput.value = "";
    }
    const balancePresets = document.getElementById("balancePresets");
    if (balancePresets) balancePresets.hidden = true;

    if (amountLabel) {
      amountLabel.hidden = !showAmount;
    }

    if (targetInput) {
      targetInput.hidden = true;
      targetInput.value = "";
    }

    if (targetLabel) targetLabel.hidden = true;

    if (pricePreview) {
      pricePreview.hidden = true;
      pricePreview.textContent = "";
    }

    currentService = null;

    [durationLabel, durationSelect, giftLabel, giftInput].forEach((field) => {
      if (field) field.hidden = true;
    });

    if (durationSelect) durationSelect.value = "3";
    if (giftInput) giftInput.value = "";
    [durationSelect, giftInput].forEach(el => el?._nexarPicker?.sync([], false));

    resetRecipient();

    const footnote = modal?.querySelector(".modal-footnote");
    if (footnote) footnote.hidden = false;

    // Premium 1 oylik tarif izohini boshqa xizmatlarda yashirish.
    const premiumManualInfo = document.getElementById("premiumManualInfo");
    if (premiumManualInfo) {
      premiumManualInfo.hidden = true;
      premiumManualInfo.textContent = "";
    }

    const button = $("modalAction");

    if (button) {
      button.disabled = false;
      button.onclick = onAction;
    }

    if (modal) modal.hidden = false;
  }

  $("modalClose")?.addEventListener("click", () => closeModal());

  modal?.addEventListener("click", (event) => {
    if (event.target === modal) closeModal();
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && modal && !modal.hidden) {
      closeModal();
    }
  });

  // ==========================================
  // ORDER PROFILE DISPLAY
  // ==========================================

  function renderOrderProfile() {
    if (!orderProfile) return;

    orderProfile.replaceChildren();

    if (!recipientProfile) {
      orderProfile.hidden = true;
      return;
    }

    // Rasm bo'lmasa bosh harf: emoji yoki bezakli ism bo'lsa username'dan.
    const initialSource =
      recipientProfile.name.match(/^[A-Za-z\u00C0-\u04FF]/)?.[0] ||
      recipientProfile.username;

    const avatar = createProfileImage(
      {
        first_name: initialSource,
        photo_url: recipientProfile.photo_url
      },
      "nexar-order-profile-avatar"
    );

    const details = document.createElement("div");
    details.className = "nexar-order-profile-details";

    const name = document.createElement("strong");
    name.textContent = recipientProfile.name;

    const username = document.createElement("span");
    username.textContent = "@" + recipientProfile.username;

    const label = document.createElement("small");
    label.textContent = "Qabul qiluvchi";

    details.append(label, name, username);
    orderProfile.append(avatar, details);

    orderProfile.hidden = false;
  }

  // ==========================================
  // RECIPIENT PROFILE LOOKUP
  // ==========================================

  function resetRecipient() {
    clearTimeout(recipientTimer);
    recipientRequest += 1;
    recipientProfile = null;
    renderOrderProfile();
  }

  function onRecipientInput() {
    resetRecipient();

    // Boost'da bu maydonga havola yoziladi, profil qidirilmaydi.
    if (currentService === "boost") return;

    const username = targetInput.value.trim().replace(/^@/, "");

    if (!validateTelegramUsername(username)) return;

    const requestId = recipientRequest;

    // Yozib bo'lishini kutamiz, har bir harfga so'rov yubormaymiz.
    recipientTimer = setTimeout(async () => {
      try {
        const profile = await apiRequest(
          "/api/telegram-profile?username=" + encodeURIComponent(username),
          { headers: authHeaders() }
        );

        // Javob kelguncha username o'zgargan bo'lsa, tashlab yuboramiz.
        if (requestId !== recipientRequest) return;

        recipientProfile = profile;
        renderOrderProfile();
      } catch (error) {
        console.warn("Recipient profile:", error);
      }
    }, 600);
  }

  // ==========================================
  // STARS FORM
  // ==========================================

  function createStarsInputs() {
    if (!amountInput || !amountInput.parentNode) return false;

    const parent = amountInput.parentNode;

    if (!targetInput) {
      targetInput = $("targetInput");

      if (!targetInput) {
        targetInput = document.createElement("input");
        targetInput.id = "targetInput";
        targetInput.type = "text";
        targetInput.placeholder = "Telegram username";
        targetInput.autocomplete = "off";
        targetInput.autocapitalize = "none";
        targetInput.spellcheck = false;
        targetInput.className = amountInput.className;
        targetInput.style.marginBottom = "10px";

        parent.insertBefore(targetInput, amountInput);
      }

      targetInput.addEventListener("input", onRecipientInput);
    }

    if (!targetLabel) {
      targetLabel = document.createElement("label");
      targetLabel.htmlFor = "targetInput";
      targetLabel.className = "input-label";
      targetLabel.textContent = "Qabul qiluvchi username";

      parent.insertBefore(targetLabel, targetInput);
    }

    if (!orderProfile) {
      orderProfile = document.createElement("div");
      orderProfile.id = "nexarOrderProfile";
      orderProfile.hidden = true;

      orderProfile.style.alignItems = "center";
      orderProfile.style.gap = "12px";
      orderProfile.style.padding = "12px";
      orderProfile.style.margin = "0 0 14px";
      orderProfile.style.borderRadius = "14px";
      orderProfile.style.background = "var(--panel, #f3f6fb)";
      orderProfile.style.border = "1px solid rgba(128, 145, 170, 0.18)";

      parent.insertBefore(orderProfile, amountInput);

      const style = document.createElement("style");
      style.id = "nexarOrderProfileStyles";

      style.textContent = `
        #nexarOrderProfile {
          display: flex;
        }

        #nexarOrderProfile[hidden] {
          display: none;
        }

        .nexar-order-profile-avatar {
          width: 48px;
          height: 48px;
          min-width: 48px;
          border-radius: 50%;
          overflow: hidden;
          display: flex;
          align-items: center;
          justify-content: center;
          background: #dce8fb;
          color: #315b9a;
          font-weight: 800;
          font-size: 18px;
        }

        .nexar-order-profile-details {
          display: flex;
          flex-direction: column;
          gap: 3px;
          min-width: 0;
        }

        .nexar-order-profile-details strong {
          font-size: 14px;
          color: var(--ink, #17243a);
          overflow-wrap: anywhere;
        }

        .nexar-order-profile-details span {
          font-size: 12px;
          color: var(--muted, #718096);
        }

        .nexar-order-profile-details small {
          font-size: 10px;
          color: var(--muted, #718096);
        }
      `;

      document.head.appendChild(style);
    }

    if (amountLabel) {
      amountLabel.textContent = "Stars miqdori";
      parent.insertBefore(amountLabel, amountInput);
    }

    if (!pricePreview) {
      pricePreview = document.createElement("p");
      pricePreview.id = "starsPricePreview";
      pricePreview.hidden = true;
      pricePreview.style.textAlign = "left";
      pricePreview.style.fontWeight = "700";
      pricePreview.style.marginTop = "10px";

      amountInput.insertAdjacentElement("afterend", pricePreview);
    }

    amountInput.type = "number";
    amountInput.min = "50";
    amountInput.max = "100000";
    amountInput.step = "1";
    amountInput.placeholder = "Masalan: 100";
    amountInput.inputMode = "numeric";

    renderOrderProfile();

    return true;
  }

  function updateStarsPrice() {
    if (!amountInput || !pricePreview || !catalog) return;

    // amountInput Boost'da ham ishlatiladi: narxi bo'lsa u ham hisoblanadi.
    if (currentService !== "stars" && currentService !== "boost") {
      pricePreview.hidden = true;
      return;
    }

    const quantity = Number(amountInput.value);
    const rate = Number(
      currentService === "boost"
        ? catalog.boost_price_uzs
        : catalog.stars_price_uzs
    );

    if (
      !Number.isInteger(quantity) ||
      quantity < 1 ||
      !Number.isFinite(rate) ||
      rate <= 0
    ) {
      pricePreview.hidden = true;
      return;
    }

    pricePreview.textContent =
      "Jami: " + formatMoney(quantity * rate);

    pricePreview.hidden = false;
  }

  amountInput?.addEventListener("input", updateStarsPrice);

  // ==========================================
  // PREMIUM AND GIFT FIELDS
  // ==========================================

  function createServiceInputs() {
    // Username maydoni, profil kartasi va miqdor maydoni Stars bilan umumiy.
    if (!createStarsInputs()) return false;

    const parent = amountInput.parentNode;
    const anchor = amountLabel || amountInput;

    if (!durationSelect) {
      durationLabel = document.createElement("label");
      durationLabel.htmlFor = "durationSelect";
      durationLabel.className = "input-label";
      durationLabel.textContent = "Obuna muddati";
      durationLabel.hidden = true;

      durationSelect = document.createElement("select");
      durationSelect.id = "durationSelect";
      durationSelect.hidden = true;

      [1, 3, 6, 12].forEach((months) => {
        durationSelect.add(new Option(months + " oy", String(months)));
      });

      parent.insertBefore(durationLabel, anchor);
      parent.insertBefore(durationSelect, anchor);
    }

    if (!giftInput) {
      giftLabel = document.createElement("label");
      giftLabel.htmlFor = "giftInput";
      giftLabel.className = "input-label";
      giftLabel.textContent = "Sovg‘a turi";
      giftLabel.hidden = true;

      giftInput = document.createElement("select");
      giftInput.id = "giftInput";



      giftInput.maxLength = 80;
      giftInput.hidden = true;

      parent.insertBefore(giftLabel, anchor);
      parent.insertBefore(giftInput, anchor);
    }

    return true;
  }

  function showTargetField(label, placeholder, inputMode = "text") {
    targetLabel.textContent = label;
    targetInput.placeholder = placeholder;
    targetInput.inputMode = inputMode;
    targetLabel.hidden = false;
    targetInput.hidden = false;
  }

  // ==========================================
  // CATALOG
  // ==========================================

  async function loadCatalog() {
    try {
      catalog = await apiRequest("/api/catalog?t=" + Date.now());

      const rate = Number(catalog.stars_price_uzs);

      if (Number.isFinite(rate) && rate > 0) {
        setText("starsRate", formatNumber(rate));
      }

      const publicSettings = catalog.public_settings || {};
      const maintenance = String(publicSettings.maintenance_notice || "").trim();
      const maintenanceMode = publicSettings.maintenance_mode === true;
      const support = String(publicSettings.support_username || "")
        .trim().replace(/^@/, "");
      const panelTitle = String(publicSettings.panel_title || "").trim();

      if (maintenanceMode) {
        setText("noticeTitle", "⛔ Texnik xizmat");
        setText(
          "noticeMessage",
          maintenance || "Market vaqtincha texnik xizmatda. Xizmatlar tez orada qayta ishga tushadi."
        );
      } else if (maintenance) {
        setText("noticeTitle", "📢 Muhim xabar");
        setText("noticeMessage", maintenance);
      } else {
        setText("noticeTitle", "Tez va ishonchli xizmat");
        setText(
          "noticeMessage",
          "Buyurtmalaringiz holatini istalgan vaqtda kuzatib boring."
        );
      }

      const supportLink = $("supportLink");
      if (supportLink) {
        if (/^[A-Za-z][A-Za-z0-9_]{4,31}$/.test(support)) {
          supportLink.href = "https://t.me/" + support;
          supportLink.textContent = "🎧 Qo‘llab-quvvatlash";
          supportLink.hidden = false;
        } else {
          supportLink.hidden = true;
          supportLink.removeAttribute("href");
        }
      }

      if (panelTitle) {
        document.title = panelTitle;
      }

      return catalog;
    } catch (error) {
      console.error("Catalog error:", error);
      showToast("Mahsulotlar ro‘yxatini yuklab bo‘lmadi.");
      return null;
    }
  }

  // ==========================================
  // STATISTICS
  // ==========================================

  async function loadStats() {
    try {
      const stats = await apiRequest("/api/stats");

      setText(
        "completedCount",
        formatNumber(stats.completed_orders || 0)
      );

      return stats;
    } catch (error) {
      console.error("Statistics error:", error);
      return null;
    }
  }

  // ==========================================
  // USER INTERFACE
  // ==========================================

  function updateUserInterface() {
    if (!currentUser) return;

    const firstName = currentUser.first_name || "Do‘stim";
    const fullName = getUserFullName();

    setText("userName", fullName);

    const avatar = $("userAvatar");

    if (avatar) {
      const profileAvatar = createProfileImage(currentUser);
      avatar.replaceChildren(...profileAvatar.childNodes);

      if (currentUser.photo_url) {
        const image = document.createElement("img");

        image.src = currentUser.photo_url;
        image.alt = "Telegram profile";
        image.referrerPolicy = "no-referrer";

        image.onerror = () => {
          image.remove();
          avatar.textContent =
            firstName.trim().charAt(0).toUpperCase() || "N";
        };

        avatar.replaceChildren(image);
      } else {
        avatar.textContent =
          firstName.trim().charAt(0).toUpperCase() || "N";
      }
    }

    setText("balanceAmount", formatMoney(currentUser.balance_uzs));

    renderOrderProfile();
  }

  // ==========================================
  // TELEGRAM AUTHENTICATION
  // ==========================================

  async function authenticateTelegram() {
    if (!tg?.initData) {
      isAuthenticated = false;
      console.warn("Telegram initData is missing.");
      return false;
    }

    try {
      const result = await apiRequest("/api/auth/telegram", {
        method: "POST",
        body: JSON.stringify({ init_data: tg.initData })
      });

      if (!result.authenticated || !result.user) {
        throw new Error("Telegram avtorizatsiyasi tasdiqlanmadi.");
      }

      currentUser = getTelegramProfileData(result.user);
      isAuthenticated = true;

      updateUserInterface();
      await loadProfile();

      return true;
    } catch (error) {
      isAuthenticated = false;
      console.error("Authentication error:", error);

      showToast(
        "Telegram orqali kirishda xatolik: " +
        getErrorMessage(error)
      );

      return false;
    }
  }

  function authHeaders() {
    if (!tg?.initData || !isAuthenticated) {
      throw new Error("Avval Mini App'ga Telegram orqali kiring.");
    }

    return {
      Authorization: "Bearer " + tg.initData
    };
  }

  // ==========================================
  // PROFILE
  // ==========================================

  async function loadProfile() {
    if (!isAuthenticated || !tg?.initData) return null;

    try {
      const user = await apiRequest("/api/me", {
        headers: authHeaders()
      });

      currentUser = getTelegramProfileData({
        ...user,
        photo_url: currentUser?.photo_url || user.photo_url || "",
        last_name: currentUser?.last_name || user.last_name || ""
      });

      updateUserInterface();

      return currentUser;
    } catch (error) {
      console.error("Profile error:", error);
      return null;
    }
  }

  // ==========================================
  // USERNAME VALIDATION
  // ==========================================

  function validateTelegramUsername(value) {
    const username = value.trim().replace(/^@/, "");
    const pattern = /^[A-Za-z][A-Za-z0-9_]{4,31}$/;

    return pattern.test(username);
  }

  // ==========================================
  // ORDER SUBMISSION
  // ==========================================

  function canSubmitOrder() {
    if (isSubmittingOrder) return false;

    if (!isAuthenticated) {
      showToast("Avval Telegram orqali tizimga kiring.");
      return false;
    }

    return true;
  }

  // Username to'g'ri bo'lsa qaytaradi, aks holda xabar chiqarib "" qaytaradi.
  function readUsernameTarget() {
    const target = targetInput?.value?.trim().replace(/^@/, "") || "";

    if (!target) {
      showToast("Qabul qiluvchi Telegram username'ini kiriting.");
      targetInput?.focus();
      return "";
    }

    if (!validateTelegramUsername(target)) {
      showToast("To‘g‘ri Telegram username kiriting (5–32 belgi).");
      targetInput?.focus();
      return "";
    }

    return target;
  }

  // "t.me/kanal" -> "https://t.me/kanal". Havola noto'g'ri bo'lsa "".
  function normalizeBoostLink(value) {
    let link = value.trim();

    if (!link || /\s/.test(link)) return "";

    if (/^(www\.)?(t\.me|telegram\.me)\//i.test(link)) {
      link = "https://" + link;
    }

    let url;

    try {
      url = new URL(link);
    } catch (_) {
      return "";
    }

    const hosts = ["t.me", "www.t.me", "telegram.me", "www.telegram.me"];
    const path = url.pathname.replace(/^\/+|\/+$/g, "");

    if (
      !/^https?:$/.test(url.protocol) ||
      !hosts.includes(url.hostname) ||
      !path ||
      path.length > 100
    ) {
      return "";
    }

    // "?boost" kabi qism saqlanadi. Bazadagi ustun 128 belgilik.
    const result = "https://" + url.hostname + url.pathname + url.search;

    return result.length <= 128 ? result : "";
  }

  async function submitOrder(payload, successMessage, onError = showToast) {
    const button = $("modalAction");
    let created = false;

    isSubmittingOrder = true;

    if (button) {
      button.disabled = true;
      button.textContent = "Yuborilmoqda...";
    }

    try {
      const result = await apiRequest("/api/orders", {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify(payload)
      });

      created = true;
      closeModal(true);
      showToast(successMessage(result));
    } catch (error) {
      console.error("Order creation error:", error);
      onError(getErrorMessage(error));
    } finally {
      isSubmittingOrder = false;

      if (button) {
        button.disabled = false;
        button.textContent = "Buyurtma berish";
      }
    }

    if (!created) return;

    await Promise.all([
      loadOrders(),
      loadProfile(),
      loadStats()
    ]);

    if (activeTab === "history") {
      renderHistoryPage();
    }
  }

  function pendingOrderMessage(result) {
    return "Buyurtma #" + result.id + " yuborildi. Admin tekshiradi.";
  }

  // ==========================================
  // CREATE STARS ORDER
  // ==========================================

  async function createStarsOrder() {
    await catalogRefresh; // narx yangilanib bo‘lsin
    if (paidConfirmOpen || !canSubmitOrder()) return;

    // MUHIM: target va quantity avval olinadi.
    const target = readUsernameTarget();
    if (!target) return;

    const quantity = Number(amountInput?.value);

    if (
      !Number.isInteger(quantity) ||
      quantity < 50 ||
      quantity > 100000
    ) {
      showToast("Stars miqdori 50 dan 100 000 gacha bo‘lishi kerak.");
      amountInput?.focus();
      return;
    }

    // Faqat server balansdan yechadigan bo'lsa so'raladi.
    if (catalog?.stars_payment === "balance") {
      const total = quantity * Number(catalog.stars_price_uzs || 0);
      const confirmed = await confirmPayment([
        "Telegram Stars: " + formatNumber(quantity) + " ⭐",
        "Narxi: " + formatMoney(total),
        "Qabul qiluvchi: @" + target
      ]);

      if (!confirmed) return;

      await submitOrder(
        {
          product: "stars",
          target,
          quantity,
          request_id: paidRequestId("stars|" + target.toLowerCase() + "|" + quantity)
        },
        paidResultMessage
      );
      return;
    }

    await submitOrder(
      { product: "stars", target, quantity },
      (result) => {
        const total = result.amount_uzs ??
          quantity * Number(catalog?.stars_price_uzs || 0);

        return "Buyurtma #" + result.id +
          " yaratildi. To‘lov kutilmoqda: " +
          formatMoney(total);
      }
    );
  }

  // ==========================================
  // CREATE PREMIUM, GIFT, BOOST ORDERS
  // ==========================================

  // Premium, Stars va Boost balansdan yechiladi, shuning uchun giftdagi
  // kabi bitta xarid bitta so'rov raqami bilan ketadi.
  let paidRequest = { key: "", id: "" };
  let paidConfirmOpen = false;

  function paidRequestId(key) {
    if (paidRequest.key !== key) {
      paidRequest = {
        key,
        id: Date.now().toString(36) + "-" +
          Math.random().toString(36).slice(2, 10)
      };
    }

    return paidRequest.id;
  }

  // Pul yechishdan oldin narxni ko'rsatib tasdiq so'raydi.
  async function confirmPayment(lines) {
    paidConfirmOpen = true;
    const confirmed = await confirmAction(
      lines.join("\n") +
      "\n\nNarx balansingizdan yechiladi. Davom etasizmi?"
    );
    paidConfirmOpen = false;
    return confirmed;
  }

  function paidResultMessage(result) {
    paidRequest = { key: "", id: "" };

    if (result.product === "premium" && result.status === "completed") {
      return "🌟 Premium yuborildi! Buyurtma #" + result.id;
    }

    return pendingOrderMessage(result);
  }

  async function createPremiumOrder() {
    await catalogRefresh; // narx yangilanib bo‘lsin
    if (paidConfirmOpen || !canSubmitOrder()) return;

    const target = readUsernameTarget();
    if (!target) return;

    const durationMonths = Number(durationSelect?.value);

    const option = (catalog?.premium_options || []).find(x => Number(x.duration_months) === durationMonths && x.available && Number(x.price_uzs) > 0);

    if (!option) {
      showToast("Obuna muddatini tanlang.");
      return;
    }

    // Faqat server balansdan yechadigan bo'lsa so'raladi.
    if (catalog?.premium_payment === "balance") {
      const confirmed = await confirmPayment([
        "Telegram Premium: " + durationMonths + " oy",
        "Narxi: " + formatMoney(option.price_uzs),
        "Qabul qiluvchi: @" + target
      ]);

      if (!confirmed) return;
    }

    await submitOrder(
      {
        product: "premium",
        target,
        quantity: 1,
        duration_months: durationMonths,
        request_id: paidRequestId("premium|" + target.toLowerCase() + "|" + durationMonths)
      },
      paidResultMessage
    );
  }

  // Bitta xarid bitta so'rov raqami bilan ketadi: javob yo'qolib qayta
  // bosilsa, server pulni ikkinchi marta yechmaydi.
  let giftRequest = { key: "", id: "" };
  let giftConfirmOpen = false;

  function giftRequestId(key) {
    if (giftRequest.key !== key) {
      giftRequest = {
        key,
        id: Date.now().toString(36) + "-" +
          Math.random().toString(36).slice(2, 10)
      };
    }

    return giftRequest.id;
  }

  function confirmAction(text) {
    return new Promise((resolve) => {
      try {
        if (tg?.showConfirm && tg.isVersionAtLeast?.("6.2")) {
          tg.showConfirm(text, (ok) => resolve(Boolean(ok)));
          return;
        }
      } catch (error) {
        console.warn("showConfirm:", error);
      }

      resolve(window.confirm(text));
    });
  }

  function giftResultMessage(result) {
    giftRequest = { key: "", id: "" };

    if (result.status === "completed") {
      return "🎁 Sovg‘a yuborildi! Buyurtma #" + result.id;
    }

    if (result.status === "cancelled") {
      return "Sovg‘a yuborilmadi, pul qaytarildi.";
    }

    return "Buyurtma #" + result.id + ": sovg‘a tekshirilmoqda.";
  }

  async function createGiftOrder() {
    await catalogRefresh; // narx yangilanib bo‘lsin
    if (giftConfirmOpen || !canSubmitOrder()) return;

    const target = readUsernameTarget();
    if (!target) return;

    const giftType = giftInput?.value?.trim() || "";
    const gift = (catalog?.gifts || []).find(x => String(x.id) === giftType && x.active && Number(x.price_uzs) > 0);

    if (!gift) {
      showToast("Sovg‘a turini tanlang.");
      giftInput?.focus();
      return;
    }

    // Profil topilgan bo'lsa ismi ham ko'rsatiladi, adashib ketmaslik uchun.
    const recipient =
      recipientProfile?.username?.toLowerCase() === target.toLowerCase()
        ? recipientProfile.name + " (@" + target + ")"
        : "@" + target;

    giftConfirmOpen = true;
    const confirmed = await confirmAction(
      "Sovg‘a: " + gift.name +
      "\nNarxi: " + formatMoney(gift.price_uzs) +
      "\nQabul qiluvchi: " + recipient +
      "\n\nYuborilsinmi?"
    );
    giftConfirmOpen = false;

    if (!confirmed) return;

    await submitOrder(
      {
        product: "gift",
        target,
        quantity: 1,
        gift_type: giftType,
        request_id: giftRequestId(target.toLowerCase() + "|" + giftType)
      },
      giftResultMessage,
      // Uzun izoh qisqa xabarchaga sig'maydi, oynaning o'zida ko'rsatamiz.
      (message) => setText("modalDescription", message)
    );
  }

  async function createBoostOrder() {
    await catalogRefresh; // narx yangilanib bo‘lsin
    if (paidConfirmOpen || !canSubmitOrder()) return;

    const target = normalizeBoostLink(targetInput?.value || "");

    if (!target) {
      showToast("To‘g‘ri t.me havolasini kiriting.");
      targetInput?.focus();
      return;
    }

    const quantity = Number(amountInput?.value);

    if (!Number.isInteger(quantity) || quantity < 1 || quantity > 100) {
      showToast("Boost miqdori 1 dan 100 gacha bo‘lsin.");
      amountInput?.focus();
      return;
    }

    // Boost narxi admin panelda kiritilgan bo'lsa, balansdan yechiladi.
    if (catalog?.boost_payment === "balance") {
      const confirmed = await confirmPayment([
        "Telegram Boost: " + quantity + " ta",
        "Narxi: " + formatMoney(quantity * Number(catalog.boost_price_uzs || 0)),
        "Havola: " + target
      ]);

      if (!confirmed) return;

      await submitOrder(
        {
          product: "boost",
          target,
          quantity,
          request_id: paidRequestId("boost|" + target + "|" + quantity)
        },
        paidResultMessage
      );
      return;
    }

    await submitOrder(
      { product: "boost", target, quantity },
      pendingOrderMessage
    );
  }

  // Pul yechiladigan xizmatda "demo rejimida" degan eslatma noto'g'ri.
  function hideDemoNote(serviceId) {
    if (catalog?.[serviceId + "_payment"] !== "balance") return;

    const footnote = modal?.querySelector(".modal-footnote");
    if (footnote) footnote.hidden = true;
  }

  // ==========================================
  // OPEN STARS MODAL
  // ==========================================

  function openStarsModal() {
    if (!isAuthenticated) {
      showToast(
        "Stars buyurtma berish uchun Mini App'ni Telegram ichidan oching."
      );
      return;
    }

    if (!createStarsInputs()) {
      showToast("Buyurtma formasi yuklanmadi.");
      return;
    }

    openModal({
      title: "Telegram Stars",
      description:
        "Qabul qiluvchi username va Stars miqdorini kiriting.",
      symbol: "☆",
      serviceId: "stars",
      actionLabel: "Buyurtma berish",
      showAmount: true,
      onAction: createStarsOrder
    });

    currentService = "stars";
    hideDemoNote("stars");
    showTargetField("Qabul qiluvchi username", "Telegram username");

    if (amountLabel) {
      amountLabel.hidden = false;
      amountLabel.textContent = "Stars miqdori";
    }

    updateStarsPrice();
  }

  // ==========================================
  // OPEN PREMIUM, GIFT, BOOST MODALS
  // ==========================================

  const NO_PRICE_NOTE =
    "Narx hali belgilanmagan, hozircha to‘lov olinmaydi.";

  function boostPriceNote() {
    const price = Number(catalog?.boost_price_uzs || 0);

    return catalog?.boost_payment === "balance" && price > 0
      ? "1 ta Boost narxi: " + formatMoney(price)
      : NO_PRICE_NOTE;
  }

  function openOrderForm(serviceId, description, onAction, showAmount = false) {
    if (!isAuthenticated) {
      showToast("Buyurtma uchun Mini App'ni Telegram ichidan oching.");
      return false;
    }

    if (!createServiceInputs()) {
      showToast("Buyurtma formasi yuklanmadi.");
      return false;
    }

    openModal({
      title: services[serviceId].title,
      description: serviceId === "boost" ? description + "\n" + boostPriceNote() : description,
      symbol: services[serviceId].symbol,
      serviceId,
      actionLabel: "Buyurtma berish",
      showAmount,
      onAction
    });

    currentService = serviceId;
    hideDemoNote(serviceId);

    return true;
  }


  // Android native select: mobil qurilmada tabiiy scroll va tanlash.
  function installCatalogPicker(select, placeholder) {
    select.classList.remove("nexar-native-hidden");

    select._nexarPicker = {
      sync(_items, visible) {
        select.hidden = !visible;
        select.disabled = !visible;
      }
    };

    return select._nexarPicker;
  }

  function fillCatalog(select, items, placeholder, update, autoSelect = true) {
    select.replaceChildren();
    select.add(new Option(placeholder, ""));
    items.forEach(item => {
      const opt = new Option(item.label, item.id);
      opt.dataset.price = item.price;
      select.add(opt);
    });
    select.onchange = update;
    if (items.length && autoSelect) select.selectedIndex = 1;
    update();
    installCatalogPicker(select, placeholder).sync(items, true);
  }
  function updatePremiumManualInfo() {
    if (!durationSelect) return;

    let info = document.getElementById("premiumManualInfo");

    if (!info) {
      info = document.createElement("p");
      info.id = "premiumManualInfo";
      info.style.fontSize = "12px";
      info.style.lineHeight = "1.5";
      info.style.marginTop = "8px";
      info.style.color = "var(--muted, #718096)";
      durationSelect.insertAdjacentElement("afterend", info);
    }

    const isManual = Number(durationSelect.value) === 1;
    info.hidden = !isManual;
    info.textContent = isManual
      ? "ℹ️ Ushbu 1 oylik tarif admin tomonidan qo‘lda olib beriladi. Buyurtmadan so‘ng admin Siz bilan bog‘lanadi."
      : "";
  }

  function catalogPrice(select) {
    const price = Number(select.selectedOptions[0]?.dataset.price || 0);
    const desc = document.getElementById("modalDescription");

    if (!desc) return;

    if (currentService === "premium" && select === durationSelect) {
      updatePremiumManualInfo();

      if (!select.value) {
        desc.textContent = "Muddatni tanlang.";
        return;
      }
    }

    const priceText = price
      ? "Narxi: " + price.toLocaleString("uz-UZ") + " UZS"
      : "Hozircha mavjud emas";

    if (
      currentService === "premium" &&
      select === durationSelect &&
      Number(select.value) === 1
    ) {
      desc.textContent =
        priceText +
        " • Ushbu tarif admin tomonidan olib beriladi.";
    } else {
      desc.textContent = priceText;
    }
  }
  function openPremiumModal() {
    if (!openOrderForm(
      "premium",
      "Username va obuna muddatini tanlang.",
      createPremiumOrder
    )) return;

    showTargetField("Qabul qiluvchi username", "Telegram username");
    durationLabel.hidden = false;
    durationSelect.hidden = false;
    fillCatalog(durationSelect, (catalog?.premium_options || []).filter(x => x.available && Number(x.price_uzs)>0).map(x => ({id:String(x.duration_months),label:x.duration_months+" oy — "+Number(x.price_uzs).toLocaleString("uz-UZ")+" UZS",price:x.price_uzs})), "Muddatni tanlang", () => catalogPrice(durationSelect), false);
    updatePremiumManualInfo();
    // Animatsiyali kartalar (gift-ui.js), faqat ko‘rinish.
    window.NexarGiftUI?.showPremium(durationSelect, catalog?.premium_options);
    window.NexarPremiumEmoji?.show(durationSelect, { base: API_BASE, initData: tg?.initData });
  }

  function openGiftModal() {
    if (!openOrderForm(
      "gift",
      "Username va sovg‘a turini kiriting.",
      createGiftOrder
    )) return;

    // Gift haqiqiy xarid, "demo rejimida" degan eslatma bu yerda noto'g'ri.
    const footnote = modal?.querySelector(".modal-footnote");
    if (footnote) footnote.hidden = true;

    showTargetField("Qabul qiluvchi username", "Telegram username");
    giftLabel.hidden = false;
    giftInput.hidden = false;
    fillCatalog(giftInput, (catalog?.gifts || []).filter(x => x.active && Number(x.price_uzs)>0).map(x => ({id:String(x.id),label:x.name+" — "+Number(x.price_uzs).toLocaleString("uz-UZ")+" UZS"+(Number(x.price_stars)>0?" ("+Number(x.price_stars)+" ⭐)":""),price:x.price_uzs})), "Sovg‘ani tanlang", () => catalogPrice(giftInput), false);
    // Animatsiyali katakchalar (gift-ui.js), faqat ko‘rinish.
    window.NexarGiftUI?.show(giftInput, catalog?.gifts, currentUser?.balance_uzs);
    window.NexarGiftStickers?.show(giftInput, catalog?.gifts, { base: API_BASE, initData: tg?.initData });
  }

  function openBoostModal() {
    if (!openOrderForm(
      "boost",
      "Kanal yoki guruh havolasi va Boost miqdorini kiriting.",
      createBoostOrder,
      true
    )) return;

    showTargetField(
      "Kanal yoki guruh havolasi",
      "https://t.me/kanal",
      "url"
    );

    if (amountLabel) {
      amountLabel.textContent = "Boost miqdori (1–100)";
    }

    amountInput.min = "1";
    amountInput.max = "100";
    amountInput.placeholder = "Masalan: 10";
  }

  // ==========================================
  // BALANCE TOP UP
  // ==========================================

  // ==========================================
  // BALANCE TOP UP
  // ==========================================

  function prepareBalancePresets() {
    if (!amountInput || !amountLabel) return null;

    let wrap = document.getElementById("balancePresets");

    if (!wrap) {
      wrap = document.createElement("div");
      wrap.id = "balancePresets";
      wrap.className = "balance-presets";
      wrap.hidden = true;

      [10000, 25000, 50000, 100000, 200000].forEach((amount) => {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "balance-preset";
        button.dataset.amount = String(amount);
        button.textContent = formatNumber(amount) + " so‘m";

        button.addEventListener("click", () => {
          amountInput.value = String(amount);
          wrap.querySelectorAll(".balance-preset").forEach((item) => {
            item.classList.toggle("selected", item === button);
          });
        });

        wrap.appendChild(button);
      });

      amountLabel.insertAdjacentElement("afterend", wrap);

      amountInput.addEventListener("input", () => {
        wrap.querySelectorAll(".balance-preset").forEach((item) => {
          item.classList.toggle(
            "selected",
            Number(item.dataset.amount) === Number(amountInput.value)
          );
        });
      });
    }

    return wrap;
  }

  async function continueBalanceTopUp() {
    const amount = Number(amountInput?.value);

    if (!Number.isInteger(amount) || amount < 1000 || amount > 1000000000) {
      showToast("Summani 1 000 so‘mdan 1 milliard so‘mgacha kiriting.");
      amountInput?.focus();
      return;
    }

    // To'lov tizimi ulangach server to'lov sahifasining manzilini qaytaradi.
    if (isAuthenticated) {
      try {
        const result = await apiRequest("/api/topups", {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({ amount })
        });
        const url = String(result?.payment_url || "");

        if (result?.available && url.startsWith("https://")) {
          closeModal(true);

          if (tg?.openLink) tg.openLink(url);
          else window.open(url, "_blank", "noopener,noreferrer");
          return;
        }
      } catch (error) {
        console.warn("Top-up:", error);
      }
    }

    setText(
      "modalDescription",
      "Tanlangan summa: " + formatMoney(amount) +
      ". To‘lov tizimi ulanmagani uchun hozircha balansga mablag‘ qo‘shilmadi."
    );

    showToast("Summa tanlandi. To‘lov tizimi hali ulanmagan.");
  }

  $("topUpButton")?.addEventListener("click", () => {
    openModal({
      title: "",
      description: "Balansingizga qancha mablag‘ qo‘shmoqchisiz?",
      symbol: "",
      actionLabel: "Davom etish",
      showAmount: true,
      compactHeader: true,
      onAction: continueBalanceTopUp
    });

    if (amountLabel) {
      amountLabel.textContent = "To‘ldirish summasi (UZS)";
      amountLabel.hidden = false;
    }

    if (amountInput) {
      amountInput.type = "number";
      amountInput.min = "1000";
      amountInput.max = "1000000000";
      amountInput.step = "1000";
      amountInput.inputMode = "numeric";
      amountInput.placeholder = "Masalan: 50 000";
      amountInput.hidden = false;
    }

    const presets = prepareBalancePresets();
    if (presets) presets.hidden = false;
  });

  // ==========================================
  // SERVICES
  // ==========================================

  const services = {
    stars: { title: "Telegram Stars", symbol: "☆" },
    premium: { title: "Telegram Premium", symbol: "◇" },
    gift: { title: "Telegram Gift", symbol: "♧" },
    boost: { title: "Telegram Boost", symbol: "ϟ" }
  };

  const serviceOpeners = {
    stars: openStarsModal,
    premium: openPremiumModal,
    gift: openGiftModal,
    boost: openBoostModal
  };

  function isServiceAvailable(serviceId) {
    return Boolean(
      catalog?.products?.some(
        (product) => product.id === serviceId && product.available
      )
    );
  }

  // Bir vaqtda bitta katalog so‘rovi ketadi.
  function refreshCatalog() {
    if (!catalogRefresh) {
      catalogRefresh = loadCatalog().finally(() => { catalogRefresh = null; });
    }
    return catalogRefresh;
  }

  function showService(serviceId) {
    const service = services[serviceId];

    // Katalog yuklanmasa formani to'smaymiz: yakuniy tekshiruv serverda.
    if (catalog && !isServiceAvailable(serviceId)) {
      openModal({
        title: service.title,
        description: service.title + " xizmati hozircha ishga tushirilmagan.",
        symbol: service.symbol,
        serviceId,
        actionLabel: "Tushunarli"
      });
    } else {
      serviceOpeners[serviceId]();
    }

    if (modal && !modal.hidden) modalService = serviceId;
  }

  // Oynada ko‘rinadigan narsalar: o‘zgargan bo‘lsagina qayta chiziladi.
  function serviceSnapshot(serviceId) {
    return JSON.stringify([
      isServiceAvailable(serviceId),
      serviceId === "premium" ? catalog?.premium_options : null,
      serviceId === "gift" ? catalog?.gifts : null,
      serviceId === "boost" ? boostPriceNote() : null,
      catalog?.[serviceId + "_payment"] || null
    ]);
  }

  // Yozilgan va tanlangan qiymatlarni saqlab, oynani yangilaydi.
  function redrawService(serviceId) {
    if (!modal || modal.hidden || modalService !== serviceId || isSubmittingOrder) return;

    const fields = [
      [targetInput, "input"],
      [amountInput, "input"],
      [durationSelect, "change"],
      [giftInput, "change"]
    ].map(([field, event]) => [field, event, field && !field.hidden ? field.value : ""]);

    showService(serviceId);

    fields.forEach(([field, event, value]) => {
      if (!field || field.hidden || !value) return;
      field.value = value;
      field.dispatchEvent(new Event(event, { bubbles: true }));
    });
  }

  // Oyna oxirgi ma’lum katalog bilan darrov ochiladi, yangisi orqada olinadi.
  async function openService(serviceId) {
    if (!services[serviceId]) return;

    // Ilova endi ochilgan bo‘lsa, xato chiqarmay kirishni kutamiz.
    if (!isAuthenticated && authRequest) await authRequest;

    const first = isAuthenticated && !catalog;
    if (first && !(await refreshCatalog())) return;

    showService(serviceId);

    if (!isAuthenticated || first) return;

    const shown = serviceSnapshot(serviceId);

    if (await refreshCatalog()) {
      if (serviceSnapshot(serviceId) !== shown) redrawService(serviceId);
      else updateStarsPrice();
    }
  }

  document.querySelectorAll("[data-service]").forEach((button) => {
    button.addEventListener("click", () => {
      openService(button.dataset.service);
    });
  });

  // ==========================================
  // ORDER HELPERS
  // ==========================================

  function translateOrderStatus(status) {
    const statuses = {
      pending: "Kutilmoqda",
      pending_payment: "To‘lov kutilmoqda",
      paid: "To‘langan",
      processing: "Jarayonda",
      completed: "Bajarilgan",
      cancelled: "Bekor qilingan",
      failed: "Xatolik"
    };

    return statuses[status] || status || "Noma’lum";
  }

  function getProductName(product) {
    const names = {
      stars: "Telegram Stars",
      premium: "Telegram Premium",
      gift: "Telegram Gift",
      boost: "Telegram Boost"
    };

    return names[product] || product || "Mahsulot";
  }

  // Server tarixda muddat va sovg'a turini faqat "note" matnida qaytaradi.
  function getOrderDetailText(order) {
    if (order.product === "premium") {
      const months = order.duration_months ||
        /(\d+)\s*oy\b/.exec(order.note || "")?.[1];

      return "Muddat: " + (months ? months + " oy" : "—");
    }

    if (order.product === "gift") {
      const giftType = order.gift_type ||
        /^Gift turi:\s*([\s\S]*)\.$/.exec(order.note || "")?.[1];

      return "Sovg‘a turi: " + (giftType || "—");
    }

    if (order.product === "boost") {
      return "Boost miqdori: " + formatNumber(order.quantity);
    }

    return "Miqdor: " + formatNumber(order.quantity);
  }

  function getOrderPriceText(order) {
    // Premium, Gift va Boost narxi hali belgilanmagan (serverda 0).
    if (order.product !== "stars" && !Number(order.amount_uzs)) {
      return "Narxi: belgilanmagan";
    }

    return "Narxi: " + formatMoney(order.amount_uzs);
  }

  function getOrderTargetText(order) {
    if (order.product === "boost") {
      return "Havola: " + (order.target || "—");
    }

    return "Qabul qiluvchi: @" + (order.target || "—");
  }

  // ==========================================
  // LOAD ORDERS
  // ==========================================

  async function loadOrders() {
    if (!isAuthenticated) return [];

    try {
      const result = await apiRequest("/api/orders", {
        headers: authHeaders()
      });

      orders = Array.isArray(result)
        ? result
        : Array.isArray(result.orders)
          ? result.orders
          : [];

      setText("ordersCount", formatNumber(orders.length));

      return orders;
    } catch (error) {
      console.error("Orders loading error:", error);
      showToast("Buyurtmalar tarixini yuklab bo‘lmadi.");
      return null;
    }
  }

  // ==========================================
  // HOME PAGE
  // ==========================================

  const homeSections = [
    document.querySelector(".greeting"),
    document.querySelector(".balance-card"),
    document.querySelector("#services"),
    document.querySelector(".stats-grid"),
    document.querySelector(".notice-card")
  ].filter(Boolean);

  let tabContent = $("tabContent");

  if (!tabContent) {
    tabContent = document.createElement("section");
    tabContent.id = "tabContent";
    tabContent.className = "tab-content";
    tabContent.hidden = true;

    const nav = document.querySelector(".bottom-nav");

    if (nav) {
      nav.parentNode.insertBefore(tabContent, nav);
    } else {
      document.querySelector(".app-shell")?.appendChild(tabContent);
    }
  }

  function showHomePage() {
    homeSections.forEach((section) => {
      section.style.display = "";
    });

    tabContent.hidden = true;
    tabContent.innerHTML = "";
  }

  // ==========================================
  // SHOP PAGE
  // ==========================================

  function renderShopPage() {
    const products = [
      {
        id: "stars",
        title: "Telegram Stars",
        description: "Telegram akkauntingizga Stars"
      },
      {
        id: "premium",
        title: "Telegram Premium",
        description: "Premium obuna xizmati"
      },
      {
        id: "gift",
        title: "Telegram Gift",
        description: "Do‘stingizga sovg‘a yuborish"
      },
      {
        id: "boost",
        title: "Telegram Boost",
        description: "Kanal va guruhlar uchun Boost"
      }
    ];

    tabContent.innerHTML = `
      <div class="tab-heading">
        <h2>Do‘kon</h2>
        <p>Kerakli xizmatni tanlang</p>
      </div>

      <div class="tab-product-grid">
        ${products.map((product) => {
          const available = isServiceAvailable(product.id);
          const status = !catalog
            ? "Holati noma’lum"
            : available ? "Buyurtma berish" : "Tez orada";

          return `
            <button class="tab-product-card" data-tab-service="${product.id}">
              <span class="tab-product-icon">${document.querySelector(`[data-service="${product.id}"] .service-icon`)?.innerHTML || ""}</span>
              <strong>${product.title}</strong>
              <small>${product.description}</small>
              <span class="tab-product-status">
                ${status}
              </span>
            </button>
          `;
        }).join("")}
      </div>
    `;

    tabContent.querySelectorAll("[data-tab-service]").forEach((button) => {
      button.addEventListener("click", () => {
        openService(button.dataset.tabService);
      });
    });
  }

  // ==========================================
  // HISTORY PAGE
  // ==========================================

  async function renderHistoryPage() {
    if (!isAuthenticated) {
      tabContent.innerHTML = `
        <div class="tab-heading">
          <h2>Buyurtmalar tarixi</h2>
          <p>Tarixni ko‘rish uchun Mini App'ni Telegram ichidan oching.</p>
        </div>
      `;
      return;
    }

    tabContent.innerHTML = `
      <div class="tab-heading">
        <h2>Buyurtmalar tarixi</h2>
        <p>Oxirgi buyurtmalaringiz</p>
      </div>
      <div class="tab-loading">Yuklanmoqda...</div>
    `;

    const list = await loadOrders();

    if (list === null) {
      tabContent.innerHTML = `
        <div class="tab-empty">
          <span>!</span>
          <strong>Yuklashda xatolik</strong>
          <p>Buyurtmalarni hozircha yuklab bo‘lmadi.</p>
          <button class="tab-retry-button" id="historyRetry">Qayta urinish</button>
        </div>
      `;

      $("historyRetry")?.addEventListener("click", renderHistoryPage);
      return;
    }

    if (!list.length) {
      tabContent.innerHTML = `
        <div class="tab-heading">
          <h2>Buyurtmalar tarixi</h2>
          <p>Buyurtmalaringiz shu yerda ko‘rinadi.</p>
        </div>
        <div class="tab-empty">
          <span>◷</span>
          <strong>Hozircha buyurtmalar yo‘q</strong>
          <p>Do‘kondan birinchi buyurtmangizni berishingiz mumkin.</p>
          <button class="tab-retry-button" id="goToShop">Do‘konga o‘tish</button>
        </div>
      `;

      $("goToShop")?.addEventListener("click", () => showTabPage("shop"));
      return;
    }

    tabContent.innerHTML = `
      <div class="tab-heading">
        <h2>Buyurtmalar tarixi</h2>
        <p>Jami ${formatNumber(list.length)} ta buyurtma</p>
      </div>

      <div class="tab-order-list">
        ${list.map((order) => `
          <article class="tab-order-card">
            <div class="tab-order-top">
              <strong>Buyurtma #${escapeHTML(order.id)}</strong>
              <span>${escapeHTML(translateOrderStatus(order.status))}</span>
            </div>
            <p>${escapeHTML(getProductName(order.product))}</p>
            <div class="tab-order-details" style="overflow-wrap:anywhere">
              <span>${escapeHTML(getOrderDetailText(order))}</span>
              <span>${escapeHTML(getOrderPriceText(order))}</span>
            </div>
            <small style="overflow-wrap:anywhere">${escapeHTML(getOrderTargetText(order))}</small>
          </article>
        `).join("")}
      </div>
    `;
  }

  // ==========================================
  // RATING PAGE
  // ==========================================

  async function renderRatingPage() {
    tabContent.innerHTML = `
      <div class="tab-heading">
        <h2>Reyting</h2>
        <p>NEXAR Stars Market statistikasi</p>
      </div>
      <div class="tab-loading">Statistika yuklanmoqda...</div>
    `;

    let stats = null;

    try {
      stats = await apiRequest("/api/stats");
    } catch (error) {
      console.error("Rating stats error:", error);
    }

    const completed = stats?.completed_orders ?? 0;

    tabContent.innerHTML = `
      <div class="tab-heading">
        <h2>Reyting</h2>
        <p>NEXAR Stars Market statistikasi</p>
      </div>

      <div class="tab-stat-card">
        <span class="tab-stat-icon">✦</span>
        <strong>${formatNumber(completed)}</strong>
        <p>Bajarilgan buyurtmalar</p>
      </div>

      <div class="tab-info-card">
        <strong>Foydalanuvchilar reytingi</strong>
        <p>
          Reyting jadvali hali ishlab chiqilmoqda.
          U tayyor bo‘lgach, foydalanuvchilar natijalari shu yerda ko‘rsatiladi.
        </p>
      </div>
    `;
  }

  // ==========================================
  // PROFILE PAGE
  // ==========================================

  async function renderProfilePage() {
    if (!isAuthenticated) {
      tabContent.innerHTML = `
        <div class="tab-heading">
          <h2>Profil</h2>
          <p>Profil ma’lumotlarini ko‘rish uchun Mini App'ni Telegram ichidan oching.</p>
        </div>
      `;
      return;
    }

    tabContent.innerHTML = `
      <div class="tab-heading">
        <h2>Mening profilim</h2>
        <p>Hisobingiz haqidagi ma’lumotlar</p>
      </div>
      <div class="tab-loading">Profil yuklanmoqda...</div>
    `;

    const [user] = await Promise.all([
      loadProfile(),
      loadOrders()
    ]);

    if (!user) {
      tabContent.innerHTML = `
        <div class="tab-empty">
          <strong>Profilni yuklab bo‘lmadi</strong>
          <p>Internet aloqasini tekshirib, qayta urinib ko‘ring.</p>
          <button class="tab-retry-button" id="profileRetry">Qayta urinish</button>
        </div>
      `;

      $("profileRetry")?.addEventListener("click", renderProfilePage);
      return;
    }

    tabContent.innerHTML = `
      <div class="tab-heading">
        <div class="tab-profile-title">
          <h2>Mening profilim</h2>
          <button type="button" class="tab-profile-open" id="profileOpen"
            aria-label="Profilni ko‘rish"></button>
        </div>
        <p>Shaxsiy ma’lumotlaringiz</p>
      </div>

      <div class="tab-info-card">
        <div class="tab-info-row">
          <span>Telegram ID</span>
          <strong>${escapeHTML(user.telegram_id || "—")}</strong>
        </div>
        <div class="tab-info-row">
          <span>Balans</span>
          <strong>${formatMoney(user.balance_uzs)}</strong>
        </div>
        <div class="tab-info-row">
          <span>Buyurtmalarim</span>
          <strong>${formatNumber(orders.length)}</strong>
        </div>
      </div>
    `;

    const profileButton = $("profileOpen");

    profileButton?.append(createProfileImage(user, "tab-profile-avatar"));
    profileButton?.addEventListener("click", () => openProfileSheet(user));
  }

  // ==========================================
  // PROFILE MINI PAGE
  // ==========================================

  function closeProfileSheet() {
    $("profileSheet")?.remove();
  }

  function openProfileSheet(user) {
    closeProfileSheet();

    const backdrop = document.createElement("div");
    backdrop.className = "modal-backdrop";
    backdrop.id = "profileSheet";

    const sheet = document.createElement("div");
    sheet.className = "modal profile-sheet";
    sheet.setAttribute("role", "dialog");
    sheet.setAttribute("aria-modal", "true");
    sheet.setAttribute("aria-label", "Profil");

    const closeButton = document.createElement("button");
    closeButton.type = "button";
    closeButton.className = "modal-close";
    closeButton.setAttribute("aria-label", "Yopish");
    closeButton.textContent = "×";

    const name = document.createElement("h2");
    name.textContent = getUserFullName(user);

    const username = document.createElement("p");
    username.textContent = user.username
      ? "@" + user.username
      : "Username kiritilmagan";

    sheet.append(
      closeButton,
      createProfileImage(user, "tab-profile-avatar"),
      name,
      username
    );
    backdrop.append(sheet);

    closeButton.addEventListener("click", closeProfileSheet);
    backdrop.addEventListener("click", (event) => {
      if (event.target === backdrop) closeProfileSheet();
    });

    document.body.append(backdrop);
  }

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") closeProfileSheet();
  });

  // ==========================================
  // TAB NAVIGATION
  // ==========================================

  async function showTabPage(tab) {
    const allowedTabs = ["home", "shop", "history", "rating", "profile"];

    if (!allowedTabs.includes(tab)) return;

    activeTab = tab;

    document.querySelectorAll("[data-tab]").forEach((button) => {
      button.classList.toggle("active", button.dataset.tab === tab);
    });

    if (tab === "home") {
      showHomePage();
      return;
    }

    homeSections.forEach((section) => {
      section.style.display = "none";
    });

    tabContent.hidden = false;
    tabContent.innerHTML = "";

    if (tab === "shop") {
      renderShopPage();

      if (!catalog) {
        await refreshCatalog();
        if (activeTab === "shop" && catalog) renderShopPage();
      }
    } else if (tab === "history") {
      await renderHistoryPage();
    } else if (tab === "rating") {
      await renderRatingPage();
    } else if (tab === "profile") {
      await renderProfilePage();
    }

    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  document.querySelectorAll("[data-tab]").forEach((button) => {
    button.addEventListener("click", () => {
      showTabPage(button.dataset.tab);
    });
  });

  // ==========================================
  // APPLICATION START
  // ==========================================

  async function initializeApp() {
    console.log("NEXAR Stars Market starting...");

    const market = Promise.all([
      refreshCatalog(),
      loadStats()
    ]);

    if (tg?.initData) {
      // Kirish katalogni kutmaydi: ikkalasi birga ketadi.
      authRequest = authenticateTelegram();
      const authenticated = await authRequest;

      if (authenticated) {
        await loadOrders();
        console.log("NEXAR application is ready.");
      }

      // Emoji va giftlar asosiy ma’lumotdan keyin yuklanadi,
      // ilova ochilishini sekinlashtirmaydi.
      await market;
      const media = { base: API_BASE, initData: tg.initData };
      window.NexarPremiumEmoji?.preload(media);
      window.NexarGiftStickers?.preload(catalog?.gifts, media);
    } else {
      console.log("Mini App Telegram ichidan ochilmagan.");
    }
  }

  initializeApp();

})();
