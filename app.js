(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const tg = window.Telegram?.WebApp;

  function showToast(message) {
    const element = $("toast");
    element.textContent = message;
    element.classList.add("show");
    clearTimeout(showToast.timer);
    showToast.timer = setTimeout(() => element.classList.remove("show"), 2400);
  }

  // Telegram Mini App: Telegram bergan foydalanuvchi ismini ko‘rsatadi.
  if (tg) {
    tg.ready();
    tg.expand();

    const user = tg.initDataUnsafe?.user;
    if (user) {
      $("userName").textContent = user.first_name || "Do‘stim";
      $("userAvatar").textContent = (user.first_name || "N").charAt(0).toUpperCase();
    }
  }

  // Mavzu tanlovi qurilma brauzerida saqlanadi.
  try {
    if (localStorage.getItem("nexar-theme") === "dark") {
      document.body.classList.add("dark");
    }
  } catch (_) {}

  $("themeToggle").addEventListener("click", () => {
    document.body.classList.toggle("dark");
    try {
      localStorage.setItem(
        "nexar-theme",
        document.body.classList.contains("dark") ? "dark" : "light"
      );
    } catch (_) {}
  });

  const modal = $("modalBackdrop");

  function closeModal() {
    modal.hidden = true;
  }

  function openModal({ title, description, symbol = "✦", actionLabel = "Davom etish", showAmount = false, onAction }) {
    $("modalTitle").textContent = title;
    $("modalDescription").textContent = description;
    $("modalSymbol").textContent = symbol;
    $("modalAction").textContent = actionLabel;
    $("amountInput").hidden = !showAmount;
    $("amountInput").value = "";
    $("modalAction").onclick = onAction || closeModal;
    modal.hidden = false;
  }

  $("topUpButton").addEventListener("click", () => {
    openModal({
      title: "Balansni to‘ldirish",
      description: "To‘ldirmoqchi bo‘lgan summangizni kiriting.",
      symbol: "+",
      showAmount: true,
      onAction: () => {
        const amount = Number($("amountInput").value);
        if (!Number.isFinite(amount) || amount < 1000) {
          showToast("Kamida 1 000 so‘m kiriting.");
          return;
        }
        closeModal();
        showToast("To‘lov tizimi backend ulangach faollashadi.");
      }
    });
  });

  $("modalClose").addEventListener("click", closeModal);
  modal.addEventListener("click", (event) => {
    if (event.target === modal) closeModal();
  });

  const services = {
    stars: {
      title: "Telegram Stars",
      description: "Stars miqdorini tanlash va buyurtma berish oynasi keyingi backend bosqichida ulanadi.",
      symbol: "☆"
    },
    premium: {
      title: "Telegram Premium",
      description: "3, 6 yoki 12 oylik Premium tariflarini tanlash oynasi keyingi bosqichda ulanadi.",
      symbol: "◇"
    },
    gift: {
      title: "Telegram Gift",
      description: "Do‘stingizga sovg‘a yuborish xizmati keyingi bosqichda ulanadi.",
      symbol: "♧"
    },
    boost: {
      title: "Telegram Boost",
      description: "Kanal yoki guruh uchun Boost xizmati keyingi bosqichda ulanadi.",
      symbol: "ϟ"
    }
  };

  document.querySelectorAll("[data-service]").forEach((button) => {
    button.addEventListener("click", () => {
      const service = services[button.dataset.service];
      if (!service) return;
      openModal({ ...service, actionLabel: "Tushunarli" });
    });
  });

  const tabMessages = {
    home: "Asosiy sahifa",
    shop: "Do‘kon bo‘limi keyingi bosqichda ulanadi.",
    history: "Buyurtmalar tarixi keyingi bosqichda ulanadi.",
    rating: "Reyting bo‘limi keyingi bosqichda ulanadi.",
    profile: "Profil bo‘limi keyingi bosqichda ulanadi."
  };

  document.querySelectorAll("[data-tab]").forEach((button) => {
    button.addEventListener("click", () => {
      document.querySelectorAll("[data-tab]").forEach((item) => item.classList.remove("active"));
      button.classList.add("active");
      if (button.dataset.tab !== "home") showToast(tabMessages[button.dataset.tab]);
    });
  });
})();
