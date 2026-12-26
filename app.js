(() => {
  "use strict";

  // ==========================================
  // NEXAR STARS MARKET — API CONFIGURATION
  // ==========================================

  const API_BASE = "https://lefdauuovr.apps.bot-hosting.cloud";

  const $ = (id) => document.getElementById(id);
  const tg = window.Telegram?.WebApp;

  let currentUser = null;
  let catalog = null;
  let isAuthenticated = false;
  let orders = [];

  // ==========================================
  // HELPERS
  // ==========================================

  function showToast(message) {
    const element = $("toast");

    if (!element) {
      alert(message);
      return;
    }

    element.textContent = message;
    element.classList.add("show");

    clearTimeout(showToast.timer);

    showToast.timer = setTimeout(() => {
      element.classList.remove("show");
    }, 2800);
  }

  function formatMoney(value) {
    return new Intl.NumberFormat("uz-UZ").format(
      Number(value) || 0
    ) + " so‘m";
  }

  async function apiRequest(path, options = {}) {
    const response = await fetch(API_BASE + path, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {})
      }
    });

    let data;

    try {
      data = await response.json();
    } catch (_) {
      data = {};
    }

    if (!response.ok) {
      throw new Error(
        data.detail ||
        data.message ||
        "Server bilan bog‘lanishda xatolik."
      );
    }

    return data;
  }

  function setText(id, value) {
    const element = $(id);

    if (element) {
      element.textContent = value;
    }
  }

  // ==========================================
  // TELEGRAM INITIALIZATION
  // ==========================================

  if (tg) {
    tg.ready();
    tg.expand();

    try {
      tg.setHeaderColor("#ffffff");
      tg.setBackgroundColor("#ffffff");
    } catch (_) {}
  }

  // ==========================================
  // THEME
  // ==========================================

  try {
    if (localStorage.getItem("nexar-theme") === "dark") {
      document.body.classList.add("dark");
    }
  } catch (_) {}

  $("themeToggle")?.addEventListener("click", () => {
    document.body.classList.toggle("dark");

    try {
      localStorage.setItem(
        "nexar-theme",
        document.body.classList.contains("dark")
          ? "dark"
          : "light"
      );
    } catch (_) {}
  });

  // ==========================================
  // MODAL
  // ==========================================

  const modal = $("modalBackdrop");

  function closeModal() {
    if (modal) {
      modal.hidden = true;
    }
  }

  function openModal({
    title,
    description,
    symbol = "✦",
    actionLabel = "Davom etish",
    showAmount = false,
    onAction
  }) {
    setText("modalTitle", title);
    setText("modalDescription", description);
    setText("modalSymbol", symbol);
    setText("modalAction", actionLabel);

    const amountInput = $("amountInput");

    if (amountInput) {
      amountInput.hidden = !showAmount;
      amountInput.value = "";
    }

    const targetInput = $("targetInput");

    if (targetInput) {
      targetInput.hidden = true;
      targetInput.value = "";
    }

    const actionButton = $("modalAction");

    if (actionButton) {
      actionButton.onclick = onAction || closeModal;
    }

    if (modal) {
      modal.hidden = false;
    }
  }

  $("modalClose")?.addEventListener("click", closeModal);

  modal?.addEventListener("click", (event) => {
    if (event.target === modal) {
      closeModal();
    }
  });

  // ==========================================
  // STARS TARGET INPUT
  // ==========================================

  function createTargetInput() {
    if ($("targetInput")) {
      return $("targetInput");
    }

    const amountInput = $("amountInput");

    if (!amountInput) {
      return null;
    }

    const input = document.createElement("input");

    input.id = "targetInput";
    input.type = "text";
    input.placeholder = "Telegram username (@username)";
    input.autocomplete = "off";
    input.className = amountInput.className;
    input.hidden = true;

    input.style.width = "100%";
    input.style.marginBottom = "12px";
    input.style.boxSizing = "border-box";

    amountInput.parentNode.insertBefore(input, amountInput);

    return input;
  }

  // ==========================================
  // LOAD CATALOG
  // ==========================================

  async function loadCatalog() {
    try {
      catalog = await apiRequest("/api/catalog");

      const stars = catalog.stars_price_uzs;

      if (stars !== undefined && stars !== null) {
        setText("starsRate", formatMoney(stars));
      }

      return catalog;
    } catch (error) {
      console.error("Catalog error:", error);
      showToast("Mahsulotlarni yuklashda xatolik.");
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
        new Intl.NumberFormat("uz-UZ").format(
          stats.completed_orders || 0
        )
      );
    } catch (error) {
      console.error("Stats error:", error);
    }
  }

  // ==========================================
  // TELEGRAM AUTHENTICATION
  // ==========================================

  async function authenticateTelegram() {
    if (!tg || !tg.initData) {
      showToast("Mini App'ni Telegram ichidan oching.");
      return false;
    }

    try {
      const result = await apiRequest("/api/auth/telegram", {
        method: "POST",
        body: JSON.stringify({
          init_data: tg.initData
        })
      });

      currentUser = result.user;
      isAuthenticated = true;

      updateUserInterface();

      await loadProfile();

      return true;
    } catch (error) {
      console.error("Authentication error:", error);
      showToast("Telegram orqali tekshirish amalga oshmadi.");
      return false;
    }
  }

  // ==========================================
  // USER PROFILE
  // ==========================================

  function updateUserInterface() {
    if (!currentUser) return;

    const firstName =
      currentUser.first_name || "Do‘stim";

    setText("userName", firstName);

    const avatar = $("userAvatar");

    if (avatar) {
      avatar.textContent = firstName
        .charAt(0)
        .toUpperCase();
    }

    setText(
      "balanceAmount",
      formatMoney(currentUser.balance_uzs)
    );
  }

  async function loadProfile() {
    if (!tg?.initData) return;

    try {
      const user = await apiRequest("/api/me", {
        headers: {
          Authorization: "Bearer " + tg.initData
        }
      });

      currentUser = user;
      updateUserInterface();
    } catch (error) {
      console.error("Profile error:", error);
    }
  }

  // ==========================================
  // AUTHORIZATION HEADER
  // ==========================================

  function authHeaders() {
    if (!tg?.initData || !isAuthenticated) {
      throw new Error(
        "Avval Telegram orqali tizimga kiring."
      );
    }

    return {
      Authorization: "Bearer " + tg.initData
    };
  }

  // ==========================================
  // STARS ORDER
  // ==========================================

  async function createStarsOrder() {
    try {
      const targetInput = createTargetInput();
      const amountInput = $("amountInput");

      const target = targetInput?.value.trim() || "";
      const quantity = Number(amountInput?.value);

      if (!target) {
        showToast("Telegram username kiriting.");
        targetInput?.focus();
        return;
      }

      if (!Number.isInteger(quantity) || quantity < 50) {
        showToast("Kamida 50 ta Stars kiriting.");
        amountInput?.focus();
        return;
      }

      if (!isAuthenticated) {
        showToast("Telegram orqali tizimga kiring.");
        return;
      }

      const button = $("modalAction");

      if (button) {
        button.disabled = true;
        button.textContent = "Yuborilmoqda...";
      }

      const result = await apiRequest("/api/orders", {
        method: "POST",
        headers: authHeaders(),
        body: JSON.stringify({
          product: "stars",
          target: target,
          quantity: quantity
        })
      });

      closeModal();

      showToast(
        "Buyurtma yaratildi. To‘lov kutilmoqda."
      );

      console.log("Created order:", result);

      await loadOrders();
      await loadProfile();

    } catch (error) {
      console.error("Order error:", error);
      showToast(error.message || "Buyurtma yaratilmadi.");
    } finally {
      const button = $("modalAction");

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
    const targetInput = createTargetInput();

    openModal({
      title: "Telegram Stars",
      description:
        "Stars miqdorini va qabul qiluvchi Telegram username'ini kiriting.",
      symbol: "☆",
      actionLabel: "Buyurtma berish",
      showAmount: true,
      onAction: createStarsOrder
    });

    const amountInput = $("amountInput");

    if (amountInput) {
      amountInput.type = "number";
      amountInput.min = "50";
      amountInput.step = "1";
      amountInput.placeholder = "Stars miqdori";
    }

    if (targetInput) {
      targetInput.hidden = false;
    }
  }

  // ==========================================
  // TOP UP
  // ==========================================

  $("topUpButton")?.addEventListener("click", () => {
    openModal({
      title: "Balansni to‘ldirish",
      description:
        "To‘lov tizimi hali ulanmagan. Bu funksiya keyingi bosqichda faollashtiriladi.",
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
        "Telegram Premium hozircha mavjud emas.",
      symbol: "◇"
    },
    gift: {
      title: "Telegram Gift",
      description:
        "Telegram Gift xizmati hozircha mavjud emas.",
      symbol: "♧"
    },
    boost: {
      title: "Telegram Boost",
      description:
        "Telegram Boost xizmati hozircha mavjud emas.",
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
  // ORDER HISTORY
  // ==========================================

  async function loadOrders() {
    if (!isAuthenticated) return [];

    try {
      const result = await apiRequest("/api/orders", {
        headers: authHeaders()
      });

      orders = Array.isArray(result)
        ? result
        : result.orders || [];

      setText("ordersCount", orders.length);

      return orders;
    } catch (error) {
      console.error("Orders error:", error);
      return [];
    }
  }

  function showOrderHistory() {
    if (!isAuthenticated) {
      showToast("Buyurtmalarni ko‘rish uchun Telegram orqali kiring.");
      return;
    }

    loadOrders().then((list) => {
      if (!list.length) {
        openModal({
          title: "Buyurtmalar tarixi",
          description: "Hozircha buyurtmalaringiz mavjud emas.",
          symbol: "◷",
          actionLabel: "Yopish"
        });

        return;
      }

      const lines = list.slice(0, 10).map((order, index) => {
        const status = order.status || "unknown";
        const quantity = order.quantity || 0;
        const target = order.target || "—";

        return (
          (index + 1) + ". " +
          quantity + " Stars\n" +
          "Username: " + target + "\n" +
          "Holat: " + status
        );
      });

      openModal({
        title: "Buyurtmalar tarixi",
        description: lines.join("\n\n"),
        symbol: "◷",
        actionLabel: "Yopish"
      });
    });
  }

  // ==========================================
  // BOTTOM NAVIGATION
  // ==========================================

  const tabMessages = {
    home: "Asosiy sahifa",
    shop: "Do‘kon bo‘limi",
    history: "Buyurtmalar tarixi",
    rating: "Reyting bo‘limi",
    profile: "Profil bo‘limi"
  };

  document.querySelectorAll("[data-tab]").forEach((button) => {
    button.addEventListener("click", () => {
      document.querySelectorAll("[data-tab]").forEach((item) => {
        item.classList.remove("active");
      });

      button.classList.add("active");

      const tab = button.dataset.tab;

      if (tab === "home") return;

      if (tab === "history") {
        showOrderHistory();
        return;
      }

      showToast(
        tabMessages[tab] || "Bu bo‘lim tez orada ishga tushadi."
      );
    });
  });

  // ==========================================
  // START APPLICATION
  // ==========================================

  async function initializeApp() {
    await Promise.all([
      loadCatalog(),
      loadStats()
    ]);

    if (tg?.initData) {
      const authenticated = await authenticateTelegram();

      if (authenticated) {
        await loadOrders();
      }
    } else {
      console.log(
        "NEXAR: Telegram WebApp initData mavjud emas."
      );
    }
  }

  initializeApp();

})();
