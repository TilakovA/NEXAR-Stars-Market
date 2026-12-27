(() => {
  "use strict";

  const API = "https://lefdauuovr.apps.bot-hosting.cloud";
  const tg = window.Telegram?.WebApp;
  const $ = (id) => document.getElementById(id);
  const state = { page: "dashboard", admin: null, orders: [], users: [] };

  if (tg) {
    try {
      tg.ready();
      tg.expand();
      tg.setHeaderColor("#08091b");
      tg.setBackgroundColor("#08091b");
    } catch (_) {}
  }

  function toast(message) {
    const el = $("toast");
    el.textContent = message;
    el.classList.add("show");
    clearTimeout(toast.timer);
    toast.timer = setTimeout(() => el.classList.remove("show"), 2600);
  }

  function escapeHTML(value) {
    return String(value ?? "").replace(/[&<>"']/g, c => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
    })[c]);
  }

  function money(value) {
    return new Intl.NumberFormat("uz-UZ").format(Number(value) || 0) + " so‘m";
  }

  async function request(path, options = {}) {
    const initData = tg?.initData;
    if (!initData) throw new Error("Admin panelni Telegram bot ichidan oching.");
    const response = await fetch(API + path, {
      ...options,
      headers: {
        Authorization: "Bearer " + initData,
        ...(options.body ? { "Content-Type": "application/json" } : {}),
        ...(options.headers || {})
      }
    });
    let data = {};
    try { data = await response.json(); } catch (_) {}
    if (!response.ok) throw new Error(data.detail || "Server xatosi.");
    return data;
  }

  function showPage(page) {
    state.page = page;
    document.querySelectorAll(".page").forEach(el => el.classList.remove("active"));
    document.querySelectorAll(".nav").forEach(el => el.classList.toggle("active", el.dataset.page === page));

    const pageEl = $(page + "Page");
    if (pageEl) pageEl.classList.add("active");
    else {
      $("simplePage").classList.add("active");
      const labels = {
        services: ["Xizmatlar", "Stars, Premium, Gift va Boost sozlamalari", "Xizmatlarni boshqarish"],
        statistics: ["Statistika", "Buyurtmalar va foydalanuvchilar hisoboti", "Hisobotlar"],
        notifications: ["Xabarnomalar", "Foydalanuvchilarga xabar yuborish", "Xabarnoma markazi"],
        security: ["Xavfsizlik", "Admin kirish huquqi va tizim himoyasi", "Xavfsizlik sozlamalari"],
        settings: ["Sozlamalar", "Admin panel va bot sozlamalari", "Tizim sozlamalari"]
      };
      const item = labels[page] || ["Bo‘lim", "", "Tayyorlanmoqda"];
      $("simpleTitle").textContent = item[0];
      $("simpleDescription").textContent = item[1];
      $("comingTitle").textContent = item[2];
    }
    if (page === "orders") loadOrders();
    if (page === "users") loadUsers();
  }

  function statusLabel(status) {
    return ({
      pending: "Kutilmoqda",
      pending_payment: "To‘lov kutilmoqda",
      completed: "Bajarilgan",
      cancelled: "Bekor qilingan"
    })[status] || status;
  }

  function orderRows(rows) {
    if (!rows.length) return '<div class="empty">Buyurtmalar topilmadi.</div>';
    return `<table class="data-table"><thead><tr><th>ID</th><th>Xizmat</th><th>Foydalanuvchi</th><th>Summa</th><th>Holat</th><th>Amal</th></tr></thead><tbody>${rows.map(o => `
      <tr><td>#${o.id}</td><td>${escapeHTML(o.product)}</td><td>${escapeHTML(o.target)}</td><td>${money(o.amount_uzs)}</td>
      <td><span class="status ${escapeHTML(o.status)}">${escapeHTML(statusLabel(o.status))}</span></td>
      <td>${o.status !== "completed" && o.status !== "cancelled" ? `<button class="text-btn" data-complete="${o.id}">Bajarildi</button> <button class="text-btn" data-cancel="${o.id}">Rad etish</button>` : "—"}</td></tr>`).join("")}</tbody></table>`;
  }

  async function loadDashboard() {
    const data = await request("/api/admin/dashboard");
    const s = data.stats;
    $("usersStat").textContent = s.users;
    $("ordersStat").textContent = s.orders;
    $("completedStat").textContent = s.completed;
    $("pendingStat").textContent = s.pending;
    $("connectionText").textContent = "Ishlayapti";
    $("systemStatus").textContent = "API va baza ulangan";
    const rows = await request("/api/admin/orders?limit=8");
    $("recentOrders").innerHTML = orderRows(rows).replace(/<th>Amal<\/th>/, "<th>Holat</th>").replace(/<td>.*?<\/td><\/tr>/g, match => match);
  }

  async function loadOrders() {
    $("ordersList").innerHTML = '<div class="loading">Yuklanmoqda...</div>';
    const status = $("orderFilter").value;
    const rows = await request("/api/admin/orders?limit=100" + (status ? "&status=" + encodeURIComponent(status) : ""));
    state.orders = rows;
    $("ordersList").innerHTML = orderRows(rows);
  }

  async function loadUsers() {
    $("usersList").innerHTML = '<div class="loading">Yuklanmoqda...</div>';
    const q = $("userSearch").value.trim();
    const rows = await request("/api/admin/users?limit=100" + (q ? "&q=" + encodeURIComponent(q) : ""));
    state.users = rows;
    if (!rows.length) {
      $("usersList").innerHTML = '<div class="empty">Foydalanuvchilar topilmadi.</div>';
      return;
    }
    $("usersList").innerHTML = `<table class="data-table"><thead><tr><th>Ism</th><th>Telegram ID</th><th>Username</th><th>Balans</th><th>Ro‘yxatdan o‘tgan</th></tr></thead><tbody>${rows.map(u => `
      <tr><td>${escapeHTML(u.first_name)}</td><td>${u.telegram_id}</td><td>${u.username ? "@" + escapeHTML(u.username) : "—"}</td><td>${money(u.balance_uzs)}</td><td>${u.created_at ? new Date(u.created_at).toLocaleDateString("uz-UZ") : "—"}</td></tr>`).join("")}</tbody></table>`;
  }

  async function changeOrder(id, status) {
    try {
      await request("/api/admin/orders/" + id + "/status", {
        method: "PATCH",
        body: JSON.stringify({ status })
      });
      toast("Buyurtma holati yangilandi.");
      await loadOrders();
      if (state.page === "dashboard") await loadDashboard();
    } catch (error) {
      toast(error.message);
    }
  }

  document.querySelectorAll(".nav").forEach(btn => btn.addEventListener("click", () => showPage(btn.dataset.page)));
  document.querySelectorAll("[data-go]").forEach(btn => btn.addEventListener("click", () => showPage(btn.dataset.go)));
  $("refreshBtn").addEventListener("click", () => loadDashboard().catch(e => toast(e.message)));
  $("ordersRefresh").addEventListener("click", () => loadOrders().catch(e => toast(e.message)));
  $("orderFilter").addEventListener("change", () => loadOrders().catch(e => toast(e.message)));
  $("userSearchBtn").addEventListener("click", () => loadUsers().catch(e => toast(e.message)));
  $("userSearch").addEventListener("keydown", e => { if (e.key === "Enter") loadUsers().catch(err => toast(err.message)); });

  document.addEventListener("click", event => {
    const complete = event.target.closest("[data-complete]");
    const cancel = event.target.closest("[data-cancel]");
    if (complete) changeOrder(complete.dataset.complete, "completed");
    if (cancel && confirm("Ushbu buyurtmani bekor qilasizmi?")) changeOrder(cancel.dataset.cancel, "cancelled");
  });

  async function boot() {
    try {
      const user = tg?.initDataUnsafe?.user;
      const name = user?.first_name || "Admin";
      $("adminName").textContent = name;
      $("welcomeName").textContent = name;
      await loadDashboard();
      const recent = await request("/api/admin/orders?limit=8");
      $("recentOrders").innerHTML = orderRows(recent);
    } catch (error) {
      document.querySelector(".app").innerHTML = `<main style="max-width:440px;margin:15vh auto;padding:25px;text-align:center;color:#fff;font-family:Inter,sans-serif"><div style="font-size:42px">🔒</div><h2>Kirish rad etildi</h2><p style="color:#aaa">${escapeHTML(error.message)}</p><p style="color:#777;font-size:12px">Admin panelga faqat ruxsat berilgan Telegram akkaunt orqali kirish mumkin.</p></main>`;
    }
  }

  boot();
})();
