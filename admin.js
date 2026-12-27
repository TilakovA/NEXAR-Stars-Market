
(() => {
  "use strict";

  const API = "https://lefdauuovr.apps.bot-hosting.cloud";
  const tg = window.Telegram?.WebApp;

  const $ = (id) => document.getElementById(id);

  const state = {
    page: "dashboard",
    orders: [],
    users: []
  };

  // TELEGRAM WEB APP
  if (tg) {
    try {
      tg.ready();
      tg.expand();
      tg.setHeaderColor("#08091b");
      tg.setBackgroundColor("#08091b");
    } catch (_) {}
  }

  // TOAST
  function toast(message) {
    const el = $("toast");
    if (!el) return;

    el.textContent = message;
    el.classList.add("show");

    clearTimeout(toast.timer);

    toast.timer = setTimeout(() => {
      el.classList.remove("show");
    }, 2800);
  }

  // HTML SECURITY
  function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, (char) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;"
    })[char]);
  }

  // MONEY FORMAT
  function money(value) {
    return new Intl.NumberFormat("uz-UZ").format(
      Number(value) || 0
    ) + " so‘m";
  }

  // API REQUEST
  async function request(path, options = {}) {
    const initData = tg?.initData;

    if (!initData) {
      throw new Error(
        "Admin panelni Telegram bot ichidan oching."
      );
    }

    const response = await fetch(API + path, {
      ...options,

      headers: {
        Authorization: "Bearer " + initData,

        ...(options.body
          ? { "Content-Type": "application/json" }
          : {}),

        ...(options.headers || {})
      }
    });

    let data = {};

    try {
      data = await response.json();
    } catch (_) {}

    if (!response.ok) {
      throw new Error(
        data.detail || "Server bilan bog‘lanishda xatolik."
      );
    }

    return data;
  }

  // ORDER STATUS
  function statusLabel(status) {
    return ({
      pending: "Kutilmoqda",
      pending_payment: "To‘lov kutilmoqda",
      completed: "Bajarilgan",
      cancelled: "Bekor qilingan"
    })[status] || status;
  }

  // ORDER TABLE
  function orderRows(rows) {
    if (!Array.isArray(rows) || !rows.length) {
      return '<div class="empty">Buyurtmalar topilmadi.</div>';
    }

    return `
      <table class="data-table">
        <thead>
          <tr>
            <th>ID</th>
            <th>Xizmat</th>
            <th>Foydalanuvchi</th>
            <th>Summa</th>
            <th>Holat</th>
            <th>Amal</th>
          </tr>
        </thead>

        <tbody>
          ${rows.map(order => {
            const id = escapeHTML(order.id);
            const status = escapeHTML(order.status);

            const canChange =
              order.status !== "completed" &&
              order.status !== "cancelled";

            return `
              <tr>
                <td>#${id}</td>

                <td>${escapeHTML(order.product)}</td>

                <td>${escapeHTML(order.target)}</td>

                <td>${money(order.amount_uzs)}</td>

                <td>
                  <span class="status ${status}">
                    ${escapeHTML(statusLabel(order.status))}
                  </span>
                </td>

                <td>
                  ${
                    canChange
                      ? `
                        <button
                          class="text-btn"
                          data-complete="${id}"
                        >
                          Bajarildi
                        </button>

                        <button
                          class="text-btn"
                          data-cancel="${id}"
                        >
                          Rad etish
                        </button>
                      `
                      : "—"
                  }
                </td>
              </tr>
            `;
          }).join("")}
        </tbody>
      </table>
    `;
  }

  // DASHBOARD
  async function loadDashboard() {
    $("refreshBtn").disabled = true;

    try {
      const data = await request("/api/admin/dashboard");
      const stats = data.stats || {};

      $("usersStat").textContent = stats.users ?? 0;
      $("ordersStat").textContent = stats.orders ?? 0;
      $("completedStat").textContent = stats.completed ?? 0;
      $("pendingStat").textContent = stats.pending ?? 0;

      $("connectionText").textContent = "Ishlayapti";
      $("systemStatus").textContent = "API va baza ulangan";

      const recentOrders = await request(
        "/api/admin/orders?limit=8"
      );

      $("recentOrders").innerHTML = orderRows(recentOrders);

    } finally {
      $("refreshBtn").disabled = false;
    }
  }

  // ALL ORDERS
  async function loadOrders() {
    $("ordersList").innerHTML = `
      <div class="loading">Buyurtmalar yuklanmoqda...</div>
    `;

    const status = $("orderFilter").value;

    const url =
      "/api/admin/orders?limit=100" +
      (status
        ? "&status=" + encodeURIComponent(status)
        : "");

    const rows = await request(url);

    state.orders = rows;

    $("ordersList").innerHTML = orderRows(rows);
  }

  // USERS
  async function loadUsers() {
    $("usersList").innerHTML = `
      <div class="loading">Foydalanuvchilar yuklanmoqda...</div>
    `;

    const query = $("userSearch").value.trim();

    const url =
      "/api/admin/users?limit=100" +
      (query
        ? "&q=" + encodeURIComponent(query)
        : "");

    const rows = await request(url);

    state.users = rows;

    if (!Array.isArray(rows) || !rows.length) {
      $("usersList").innerHTML = `
        <div class="empty">
          Foydalanuvchilar topilmadi.
        </div>
      `;
      return;
    }

    $("usersList").innerHTML = `
      <table class="data-table">

        <thead>
          <tr>
            <th>Ism</th>
            <th>Telegram ID</th>
            <th>Username</th>
            <th>Balans</th>
            <th>Ro‘yxatdan o‘tgan</th>
          </tr>
        </thead>

        <tbody>
          ${rows.map(user => `
            <tr>
              <td>${escapeHTML(user.first_name)}</td>

              <td>${escapeHTML(user.telegram_id)}</td>

              <td>
                ${
                  user.username
                    ? "@" + escapeHTML(user.username)
                    : "—"
                }
              </td>

              <td>${money(user.balance_uzs)}</td>

              <td>
                ${
                  user.created_at
                    ? new Date(user.created_at).toLocaleDateString("uz-UZ")
                    : "—"
                }
              </td>
            </tr>
          `).join("")}
        </tbody>

      </table>
    `;
  }

  // CHANGE ORDER STATUS
  async function changeOrder(id, status) {
    try {
      await request(
        "/api/admin/orders/" + encodeURIComponent(id) + "/status",
        {
          method: "PATCH",
          body: JSON.stringify({ status })
        }
      );

      toast("Buyurtma holati yangilandi.");

      if (state.page === "orders") {
        await loadOrders();
      } else {
        await loadDashboard();
      }

    } catch (error) {
      toast(error.message);
    }
  }

  // PAGE NAVIGATION
  function showPage(page) {
    state.page = page;

    document.querySelectorAll(".page").forEach(element => {
      element.classList.remove("active");
    });

    document.querySelectorAll(".nav").forEach(element => {
      element.classList.toggle(
        "active",
        element.dataset.page === page
      );
    });

    const pageElement = $(page + "Page");

    if (pageElement) {
      pageElement.classList.add("active");

    } else {
      $("simplePage").classList.add("active");

      const labels = {
        services: [
          "Xizmatlar",
          "Stars, Premium, Gift va Boost sozlamalari",
          "Xizmatlarni boshqarish"
        ],

        statistics: [
          "Statistika",
          "Buyurtmalar va foydalanuvchilar hisoboti",
          "Hisobotlar"
        ],

        notifications: [
          "Xabarnomalar",
          "Foydalanuvchilarga xabar yuborish",
          "Xabarnoma markazi"
        ],

        security: [
          "Xavfsizlik",
          "Admin kirish huquqi va tizim himoyasi",
          "Xavfsizlik sozlamalari"
        ],

        settings: [
          "Sozlamalar",
          "Admin panel va bot sozlamalari",
          "Tizim sozlamalari"
        ]
      };

      const item = labels[page] || [
        "Bo‘lim",
        "",
        "Tayyorlanmoqda"
      ];

      $("simpleTitle").textContent = item[0];
      $("simpleDescription").textContent = item[1];
      $("comingTitle").textContent = item[2];
    }

    if (page === "orders") {
      loadOrders().catch(error => toast(error.message));
    }

    if (page === "users") {
      loadUsers().catch(error => toast(error.message));
    }
  }

  // NAVIGATION EVENTS
  document.querySelectorAll(".nav").forEach(button => {
    button.addEventListener("click", () => {
      showPage(button.dataset.page);
    });
  });

  document.querySelectorAll("[data-go]").forEach(button => {
    button.addEventListener("click", () => {
      showPage(button.dataset.go);
    });
  });

  // REFRESH
  $("refreshBtn").addEventListener("click", () => {
    loadDashboard().catch(error => toast(error.message));
  });

  $("ordersRefresh").addEventListener("click", () => {
    loadOrders().catch(error => toast(error.message));
  });

  // FILTER
  $("orderFilter").addEventListener("change", () => {
    loadOrders().catch(error => toast(error.message));
  });

  // USER SEARCH
  $("userSearchBtn").addEventListener("click", () => {
    loadUsers().catch(error => toast(error.message));
  });

  $("userSearch").addEventListener("keydown", event => {
    if (event.key === "Enter") {
      loadUsers().catch(error => toast(error.message));
    }
  });

  // ORDER ACTIONS
  document.addEventListener("click", event => {
    const complete = event.target.closest("[data-complete]");
    const cancel = event.target.closest("[data-cancel]");

    if (complete) {
      changeOrder(
        complete.dataset.complete,
        "completed"
      );
    }

    if (cancel) {
      if (confirm("Ushbu buyurtmani bekor qilasizmi?")) {
        changeOrder(
          cancel.dataset.cancel,
          "cancelled"
        );
      }
    }
  });

  // INITIALIZATION
  async function boot() {
    try {
      const user = tg?.initDataUnsafe?.user;
      const name = user?.first_name || "Admin";

      $("adminName").textContent = name;
      $("welcomeName").textContent = name;

      await loadDashboard();

    } catch (error) {
      const app = document.querySelector(".app");

      if (app) {
        app.innerHTML = `
          <main style="
            max-width:440px;
            margin:15vh auto;
            padding:25px;
            text-align:center;
            color:#fff;
            font-family:Inter,sans-serif;
          ">
            <div style="font-size:42px">🔒</div>

            <h2>Kirish rad etildi</h2>

            <p style="color:#aaa">
              ${escapeHTML(error.message)}
            </p>

            <p style="color:#777;font-size:12px">
              Admin panelga faqat ruxsat berilgan
              Telegram akkaunt orqali kirish mumkin.
            </p>
          </main>
        `;
      }
    }
  }

  boot();

})();
