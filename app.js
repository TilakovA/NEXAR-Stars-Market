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

  // ==========================================
  // HELPERS
  // ==========================================

  function setText(id, value) {
    const element = $(id);
    if (element) element.textContent = value ?? "";
  }

  function formatNumber(value) {
    return new Intl.NumberFormat("uz-UZ").format(
      Number(value) || 0
    );
  }

  function formatMoney(value) {
    return formatNumber(value) + " so‘m";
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
        .map((item) => item.msg || "Noto‘g‘ri ma’lumot")
        .join(", ");
    }

    return (
      error?.detail ||
      error?.message ||
      "Kutilmagan xatolik yuz berdi."
    );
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
          ...(options.body
            ? { "Content-Type": "application/json" }
            : {})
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
    const savedTheme = localStorage.getItem("nexar-theme");

    if (savedTheme === "dark") {
      document.body.classList.add("dark");
    }
  } catch (_) {}

  $("themeToggle")?.addEventListener("click", () => {
    document.body.classList.toggle("dark");

    const isDark = document.body.classList.contains("dark");

    try {
      localStorage.setItem(
        "nexar-theme",
        isDark ? "dark" : "light"
      );
    } catch (_) {}

    try {
      if (tg) {
        tg.setHeaderColor(isDark ? "#111c30" : "#ffffff");
        tg.setBackgroundColor(isDark ? "#111c30" : "#ffffff");
      }
    } catch (_) {}
  });

  // ==========================================
  // MODAL ELEMENTS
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

  function closeModal(force = false) {
    // Buyurtma yuborilayotgan paytda modal yopilmasin.
    if (isSubmittingOrder && !force) return;

    if (modal) {
      modal.hidden = true;
    }

    const button = $("modalAction");

    if (button) {
      button.disabled = false;
    }
  }

  function resetModalDescription() {
    if (!modalDescription) return;

    modalDescription.style.whiteSpace = "normal";
    modalDescription.style.textAlign = "";
    modalDescription.style.maxHeight = "";
    modalDescription.style.overflowY = "";
  }

  function openModal({
    title,
    description,
    symbol = "✦",
    actionLabel = "Davom etish",
    showAmount = false,
    onAction = closeModal
  }) {
    setText("modalTitle", title);
    setText("modalDescription", description);
    setText("modalSymbol", symbol);
    setText("modalAction", actionLabel);

    resetModalDescription();

    if (modalDescription) {
      modalDescription.style.whiteSpace = "pre-line";
    }

    if (amountInput) {
      amountInput.hidden = !showAmount;
      amountInput.value = "";
    }

    if (amountLabel) {
      amountLabel.hidden = !showAmount;
    }

    if (targetInput) {
      targetInput.hidden = true;
      targetInput.value = "";
    }

    if (targetLabel) {
      targetLabel.hidden = true;
    }

    if (pricePreview) {
      pricePreview.hidden = true;
      pricePreview.textContent = "";
    }

    const button = $("modalAction");

    if (button) {
      button.disabled = false;
      button.onclick = onAction;
    }

    if (modal) {
      modal.hidden = false;
    }
  }

  $("modalClose")?.addEventListener("click", () => {
    closeModal();
  });

  modal?.addEventListener("click", (event) => {
    if (event.target === modal) {
      closeModal();
    }
  });

  document.addEventListener("keydown", (event) => {
    if (
      event.key === "Escape" &&
      modal &&
      !modal.hidden
    ) {
      closeModal();
    }
  });

  // ==========================================
  // STARS FORM ELEMENTS
  // ==========================================

  function createStarsInputs() {
    if (!amountInput || !amountInput.parentNode) {
      return false;
    }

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
    }

    if (!targetLabel) {
      targetLabel = document.createElement("label");

      targetLabel.htmlFor = "targetInput";
      targetLabel.className = "input-label";
      targetLabel.textContent = "Qabul qiluvchi username";

      parent.insertBefore(targetLabel, targetInput);
    }

    // Maydonlar tartibini to‘g‘rilash:
    // Username label → Username input
    // Stars label → Stars input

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

      amountInput.insertAdjacentElement(
        "afterend",
        pricePreview
      );
    }

    amountInput.type = "number";
    amountInput.min = "50";
    amountInput.max = "100000";
    amountInput.step = "1";
    amountInput.placeholder = "Masalan: 100";
    amountInput.inputMode = "numeric";

    return true;
  }

  // ==========================================
  // STARS PRICE PREVIEW
  // ==========================================

  function updateStarsPrice() {
    if (!amountInput || !pricePreview || !catalog) {
      return;
    }

    const quantity = Number(amountInput.value);
    const rate = Number(catalog.stars_price_uzs);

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
  // LOAD CATALOG
  // ==========================================

  async function loadCatalog() {
    try {
      catalog = await apiRequest("/api/catalog");

      const rate = Number(catalog.stars_price_uzs);

      if (Number.isFinite(rate) && rate > 0) {
        // HTML ichida so‘m / Stars yozuvi mavjud.
        // Bu yerda faqat narx raqamini ko‘rsatamiz.
        setText("starsRate", formatNumber(rate));
      }

      console.log("Catalog loaded:", catalog);

      return catalog;
    } catch (error) {
      console.error("Catalog error:", error);
      showToast("Mahsulotlar ro‘yxatini yuklab bo‘lmadi.");
      return null;
    }
  }

  // ==========================================
  // LOAD STATISTICS
  // ==========================================

  async function loadStats() {
    try {
      const stats = await apiRequest("/api/stats");

      setText(
        "completedCount",
        formatNumber(stats.completed_orders || 0)
      );
    } catch (error) {
      console.error("Statistics error:", error);
    }
  }

  // ==========================================
  // USER INTERFACE
  // ==========================================

  function updateUserInterface() {
    if (!currentUser) return;

    const firstName = currentUser.first_name || "Do‘stim";

    setText("userName", firstName);

    const avatar = $("userAvatar");

    if (avatar) {
      avatar.textContent =
        firstName.trim().charAt(0).toUpperCase() || "N";
    }

    setText(
      "balanceAmount",
      formatMoney(currentUser.balance_uzs)
    );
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
      const result = await apiRequest(
        "/api/auth/telegram",
        {
          method: "POST",
          body: JSON.stringify({
            init_data: tg.initData
          })
        }
      );

      if (!result.authenticated || !result.user) {
        throw new Error(
          "Telegram avtorizatsiyasi tasdiqlanmadi."
        );
      }

      currentUser = result.user;
      isAuthenticated = true;

      updateUserInterface();

      await loadProfile();

      console.log("Telegram authentication successful.");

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

  // ==========================================
  // AUTH HEADERS
  // ==========================================

  function authHeaders() {
    if (!tg?.initData || !isAuthenticated) {
      throw new Error(
        "Avval Mini App'ga Telegram orqali kiring."
      );
    }

    return {
      Authorization: "Bearer " + tg.initData
    };
  }

  // ==========================================
  // LOAD PROFILE
  // ==========================================

  async function loadProfile() {
    if (!isAuthenticated || !tg?.initData) {
      return null;
    }

    try {
      const user = await apiRequest("/api/me", {
        headers: authHeaders()
      });

      currentUser = user;
      updateUserInterface();

      return user;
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
  // CREATE STARS ORDER
  // ==========================================

  async function createStarsOrder() {
    if (isSubmittingOrder) return;

    if (!isAuthenticated) {
      showToast("Avval Telegram orqali tizimga kiring.");
      return;
    }

    if (!targetInput || !amountInput) {
      showToast("Buyurtma formasi topilmadi.");
      return;
    }

    const target = targetInput.value.trim().replace(/^@/, "");
    const quantity = Number(amountInput.value);

    if (!validateTelegramUsername(target)) {
      showToast(
        "To‘g‘ri Telegram username kiriting (5–32 belgi)."
      );

      targetInput.focus();
      return;
    }

    if (
      !Number.isInteger(quantity) ||
      quantity < 50 ||
      quantity > 100000
    ) {
      showToast(
        "Stars miqdori 50 dan 100 000 gacha bo‘lishi kerak."
      );

      amountInput.focus();
      return;
    }

    const button = $("modalAction");

    isSubmittingOrder = true;

    if (button) {
      button.disabled = true;
      button.textContent = "Yuborilmoqda...";
    }

    try {
      const result = await apiRequest(
        "/api/orders",
        {
          method: "POST",
          headers: authHeaders(),
          body: JSON.stringify({
            product: "stars",
            target,
            quantity
          })
        }
      );

      // Buyurtma muvaffaqiyatli yaratildi.
      closeModal(true);

      const total =
        result.amount_uzs ??
        quantity * Number(catalog?.stars_price_uzs || 0);

      showToast(
        "Buyurtma #" + result.id +
        " yaratildi. To‘lov kutilmoqda: " +
        formatMoney(total)
      );

      console.log("Stars order created:", result);

      await Promise.all([
        loadOrders(),
        loadProfile(),
        loadStats()
      ]);

    } catch (error) {
      console.error("Order creation error:", error);
      showToast(getErrorMessage(error));

    } finally {
      isSubmittingOrder = false;

      if (button) {
        button.disabled = false;
        button.textContent = "Buyurtma berish";
      }
    }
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
      actionLabel: "Buyurtma berish",
      showAmount: true,
      onAction: createStarsOrder
    });

    targetInput.hidden = false;
    targetLabel.hidden = false;

    if (amountLabel) {
      amountLabel.hidden = false;
      amountLabel.textContent = "Stars miqdori";
    }

    updateStarsPrice();

    targetInput.focus();
  }

  // ==========================================
  // TOP UP
  // ==========================================

  $("topUpButton")?.addEventListener("click", () => {
    openModal({
      title: "Balansni to‘ldirish",
      description:
        "To‘lov tizimi hali ulanmagan. To‘lov usuli keyingi bosqichda qo‘shiladi.",
      symbol: "+",
      actionLabel: "Tushunarli"
    });
  });

  // ==========================================
  // SERVICES
  // ==========================================

  const services = {
    stars: {
      title: "Telegram Stars",
      description: "Stars buyurtma berish.",
      symbol: "☆"
    },

    premium: {
      title: "Telegram Premium",
      description:
        "Telegram Premium xizmati hozircha ishga tushirilmagan.",
      symbol: "◇"
    },

    gift: {
      title: "Telegram Gift",
      description:
        "Telegram Gift xizmati hozircha ishga tushirilmagan.",
      symbol: "♧"
    },

    boost: {
      title: "Telegram Boost",
      description:
        "Telegram Boost xizmati hozircha ishga tushirilmagan.",
      symbol: "ϟ"
    }
  };

  document.querySelectorAll("[data-service]").forEach((button) => {
    button.addEventListener("click", () => {
      const serviceId = button.dataset.service;
      const service = services[serviceId];

      if (!service) return;

      if (serviceId === "stars") {
        openStarsModal();
        return;
      }

      openModal({
        ...service,
        actionLabel: "Tushunarli"
      });
    });
  });

  // ==========================================
  // ORDER STATUS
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

  // ==========================================
  // PRODUCT NAME
  // ==========================================

  function getProductName(product) {
    const names = {
      stars: "Telegram Stars",
      premium: "Telegram Premium",
      gift: "Telegram Gift",
      boost: "Telegram Boost"
    };

    return names[product] || product || "Mahsulot";
  }

  // ==========================================
  // LOAD ORDERS
  // ==========================================

  async function loadOrders() {
    if (!isAuthenticated) {
      return [];
    }

    try {
      const result = await apiRequest(
        "/api/orders",
        {
          headers: authHeaders()
        }
      );

      orders = Array.isArray(result)
        ? result
        : Array.isArray(result.orders)
          ? result.orders
          : [];

      setText("ordersCount", formatNumber(orders.length));

      return orders;

    } catch (error) {
      console.error("Orders loading error:", error);

      showToast(
        "Buyurtmalar tarixini yuklab bo‘lmadi."
      );

      return null;
    }
  }

  // ==========================================
  // SHOW ORDER HISTORY
  // ==========================================

  async function showOrderHistory() {
    if (!isAuthenticated) {
      showToast(
        "Buyurtmalar tarixini ko‘rish uchun Telegram orqali kiring."
      );

      return;
    }

    try {
      const list = await loadOrders();

      if (list === null) {
        return;
      }

      if (!list.length) {
        openModal({
          title: "Buyurtmalar tarixi",
          description:
            "Hozircha buyurtmalaringiz mavjud emas.",
          symbol: "◷",
          actionLabel: "Yopish"
        });

        return;
      }

      const lines = list.slice(0, 10).map((order, index) => {
        const id = order.id ?? "—";
        const quantity = formatNumber(order.quantity);
        const target = order.target || "—";
        const status = translateOrderStatus(order.status);
        const amount = formatMoney(order.amount_uzs);
        const product = getProductName(order.product);

        return (
          (index + 1) + ". Buyurtma #" + id + "\n" +
          "Mahsulot: " + product + "\n" +
          "Miqdori: " + quantity + "\n" +
          "Username: @" + target + "\n" +
          "Narxi: " + amount + "\n" +
          "Holati: " + status
        );
      });

      openModal({
        title: "Buyurtmalar tarixi",
        description: lines.join("\n\n"),
        symbol: "◷",
        actionLabel: "Yopish"
      });

      if (modalDescription) {
        modalDescription.style.textAlign = "left";
        modalDescription.style.maxHeight = "45vh";
        modalDescription.style.overflowY = "auto";
        modalDescription.style.whiteSpace = "pre-line";
      }

    } catch (error) {
      console.error("History error:", error);
      showToast(getErrorMessage(error));
    }
  }

  // ==========================================
  // BOTTOM NAVIGATION
  // ==========================================

  const tabMessages = {
    home: "Asosiy sahifa",
    shop: "Do‘kon bo‘limi hozircha tayyorlanmoqda.",
    rating: "Reyting bo‘limi hozircha tayyorlanmoqda.",
    profile: "Profil bo‘limi hozircha tayyorlanmoqda."
  };

  document.querySelectorAll("[data-tab]").forEach((button) => {
    button.addEventListener("click", async () => {
      document.querySelectorAll("[data-tab]").forEach((item) => {
        item.classList.remove("active");
      });

      button.classList.add("active");

      const tab = button.dataset.tab;

      if (tab === "home") {
        return;
      }

      if (tab === "history") {
        await showOrderHistory();
        return;
      }

      showToast(
        tabMessages[tab] ||
        "Bu bo‘lim tez orada ishga tushadi."
      );
    });
  });

  // ==========================================
  // APPLICATION START
  // ==========================================

  async function initializeApp() {
    console.log("NEXAR Stars Market starting...");

    await Promise.all([
      loadCatalog(),
      loadStats()
    ]);

    if (tg?.initData) {
      const authenticated = await authenticateTelegram();

      if (authenticated) {
        await loadOrders();
        console.log("NEXAR application is ready.");
      }
    } else {
      console.log(
        "Mini App Telegram ichidan ochilmagan."
      );
    }
  }

  initializeApp();

})();
