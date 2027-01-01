/* =========================================================
   GIFT KATAKLARIDA TELEGRAMNING HAQIQIY SOVG‘ALARI
   Animatsiyalar Telegramdan server orqali keladi va qurilmada saqlanadi.
   Server tayyor bo‘lmasa yoki xato bo‘lsa, o‘z rasmlarimiz qoladi.
   Xarid mexanizmiga tegmaydi.
   ========================================================= */
(() => {
  "use strict";

  let scene = null; // ochiq turgan gift oynasi

  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };

  function close() {
    if (!scene) return;
    clearTimeout(scene.timer);
    scene.observers.forEach((observer) => observer.disconnect());
    scene.players.forEach((player) => player.destroy());
    scene.players.clear();
    scene.panel?.remove();
    scene = null;
  }

  // Oyna yopilsa animatsiyalar to‘xtaydi, boshqa oynaga o‘tilsa o‘chiriladi.
  function watch(mine) {
    const removed = new MutationObserver(() => {
      if (!mine.root.isConnected && scene === mine) close();
    });
    removed.observe(mine.root.parentNode, { childList: true });
    mine.observers.push(removed);

    const backdrop = mine.root.closest(".modal-backdrop");
    if (!backdrop) return;
    const hidden = new MutationObserver(() => {
      const method = backdrop.hidden ? "pause" : "play";
      mine.players.forEach((player) => player[method]());
    });
    hidden.observe(backdrop, { attributes: true, attributeFilter: ["hidden"] });
    mine.observers.push(hidden);
  }

  function buildBar(mine, api, info, missing) {
    const bar = el("div", "nxs-admin");
    const status = el("p", "nxs-status");
    const button = el("button", "nxs-button");
    button.type = "button";

    let published = info.published;
    let busy = false;

    function paint(message) {
      let text = published
        ? "Haqiqiy giftlarni hamma ko‘ryapti."
        : "Haqiqiy giftlarni hozircha faqat siz (admin) ko‘ryapsiz.";
      if (missing) text += " " + missing + " ta giftda Telegram ID mos kelmadi.";
      status.textContent = message || text;
      button.textContent = published ? "Yashirish" : "Hammaga ko‘rsatish";
      button.disabled = busy;
    }

    button.addEventListener("click", async () => {
      busy = true;
      paint("Saqlanmoqda…");
      let message = "";
      try {
        const response = await window.NexarSticker.request(api, "/api/admin/gift-stickers", {
          method: "PUT",
          body: JSON.stringify({ published: !published })
        });
        if (!response.ok) throw new Error(String(response.status));
        published = !published;
      } catch (_) {
        message = "Saqlanmadi. Mini App’ni qayta ochib urinib ko‘ring.";
      }
      busy = false;
      paint(message);
    });

    bar.append(status, button);
    mine.root.append(bar);
    mine.panel = bar;
    paint();
  }

  const file = (id) => "/api/gift-stickers/file/" + id;
  const box = (tile) => tile.querySelector(".nxg-art");

  // Katakdagi gift -> Telegramdagi gift ID.
  const telegramIds = (gifts) =>
    new Map((gifts || []).map((g) => [String(g.id), String(g.telegram_id || "").trim()]));

  // Faqat do‘kondagi giftlar saqlanadi.
  const inShop = (items, ids) =>
    Object.fromEntries([...ids.values()].filter((id) => items?.[id]).map((id) => [id, items[id]]));

  function paintTile(mine, tile) {
    const tools = window.NexarSticker;
    const id = mine.ids.get(tile.dataset.id);
    const format = mine.formats.get(tile);
    tools.asset(mine.api, file(id), format, true, true).then(async (data) => {
      await tools.turn();
      if (scene !== mine || mine.players.has(tile) || !mine.formats.has(tile)) return;
      mine.players.set(tile, tools.draw(box(tile), format, data));
    }).catch(() => tools.release(box(tile))); // o‘z rasmimiz qoladi
  }

  // Qaysi katakda haqiqiy gift chiqishini yangilaydi.
  function apply(mine, items) {
    const tools = window.NexarSticker;
    mine.tiles.forEach((tile) => {
      const format = items[mine.ids.get(tile.dataset.id)];
      if (format) {
        if (mine.formats.get(tile) === format) return;
        mine.formats.set(tile, format);
        if (!mine.players.has(tile)) tools.hold(box(tile));
        mine.viewer.observe(tile);
      } else {
        mine.viewer.unobserve(tile);
        mine.formats.delete(tile);
        mine.players.get(tile)?.destroy();
        mine.players.delete(tile);
        tools.restore(box(tile));
      }
    });
    mine.grid.classList.toggle("nxs-grid", mine.formats.size > 0);
  }

  async function show(select, gifts, api) {
    close();
    const root = select?.parentNode?.querySelector(".nxg"); // gift-ui.js chizgan kataklar
    const tools = window.NexarSticker;
    if (!root || !tools || !api?.initData) return;

    const grid = root.querySelector(".nxg-grid");
    const mine = scene = {
      root, api, grid, tiles: [...grid.querySelectorAll(".nxg-tile")], ids: telegramIds(gifts),
      formats: new Map(), players: new Map(), observers: [], panel: null, viewer: null, timer: 0
    };
    watch(mine);

    // Faqat ko‘rinib turgan kataklar chiziladi va harakatlanadi.
    mine.viewer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        const tile = entry.target;
        const player = mine.players.get(tile);
        if (!entry.isIntersecting) return player?.pause();
        if (player) return player.play();
        paintTile(mine, tile);
      });
    }, { root: grid, rootMargin: "30px 0px" });
    mine.observers.push(mine.viewer);

    const giveUp = () => {
      if (scene !== mine) return;
      mine.tiles.filter((tile) => !mine.players.has(tile)).forEach((tile) => tools.release(box(tile)));
    };

    // Oxirgi ma’lum holat darrov qo‘llanadi, javob kutilmaydi.
    const last = tools.recall(api, "gifts");
    if (last) {
      apply(mine, last.items || {});
    } else {
      mine.tiles.forEach((tile) => tools.hold(box(tile)));
      mine.timer = setTimeout(giveUp, tools.WAIT_LIMIT);
    }

    try {
      const fresh = await tools.info(api, "/api/gift-stickers");
      const items = inShop(fresh.items, mine.ids);
      tools.remember(api, "gifts", { items });
      if (scene !== mine) return;
      clearTimeout(mine.timer);
      mine.tiles.filter((tile) => !items[mine.ids.get(tile.dataset.id)]).forEach((tile) => tools.release(box(tile)));
      apply(mine, items);
      if (fresh.admin && mine.tiles.length) {
        buildBar(mine, api, fresh, mine.tiles.length - mine.formats.size);
      }
    } catch (_) {
      if (!last) giveUp(); // xato bo‘lsa o‘z rasmlarimiz qoladi
    }
  }

  // Mini App ochilganda oldindan yuklab qo‘yiladi.
  async function preload(gifts, api) {
    const tools = window.NexarSticker;
    if (!tools || !api?.initData || !gifts?.length) return;
    try {
      const fresh = await tools.info(api, "/api/gift-stickers");
      const items = inShop(fresh.items, telegramIds(gifts));
      tools.remember(api, "gifts", { items });
      await Promise.all(Object.entries(items)
        .map(([id, format]) => tools.asset(api, file(id), format, true).catch(() => {})));
    } catch (_) {
      // oyna ochilganda qayta uriniladi
    }
  }

  window.NexarGiftStickers = { show, preload };
})();
