/* =========================================================
   PREMIUM KARTALARIDAGI EMOJI
   Emoji Telegramdagi paketdan server orqali keladi. Server tayyor
   bo‘lmasa yoki xato bo‘lsa, gift-ui.js dagi o‘z rasmlarimiz qoladi.
   Xarid mexanizmiga tegmaydi.
   ========================================================= */
(() => {
  "use strict";

  const LOTTIE_URL = "vendor/lottie_light.min.js?v=5.13.0";
  const still = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

  const assets = new Map(); // emoji id -> Promise<{ text } | { url }>
  const waiting = [];
  let running = 0;
  let lottiePromise = null;
  let scene = null; // ochiq turgan premium oynasi

  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };

  function request(api, path, options = {}) {
    return fetch(api.base + path, {
      ...options,
      headers: {
        Authorization: "Bearer " + api.initData,
        ...(options.body ? { "Content-Type": "application/json" } : {})
      }
    });
  }

  // Bir vaqtda ko‘pi bilan 4 ta fayl yuklanadi.
  function queue(task) {
    return new Promise((resolve, reject) => {
      waiting.push(() => task().then(resolve, reject).finally(() => {
        running--;
        next();
      }));
      next();
    });
  }

  function next() {
    while (running < 4 && waiting.length) {
      running++;
      waiting.shift()();
    }
  }

  function loadLottie() {
    if (window.lottie) return Promise.resolve();
    if (!lottiePromise) {
      lottiePromise = new Promise((resolve, reject) => {
        const script = el("script");
        script.src = LOTTIE_URL;
        script.onload = resolve;
        script.onerror = () => {
          lottiePromise = null;
          script.remove();
          reject(new Error("lottie"));
        };
        document.head.append(script);
      });
    }
    return lottiePromise;
  }

  function asset(api, item) {
    if (!assets.has(item.id)) {
      const job = queue(async () => {
        if (item.format === "lottie") await loadLottie();
        const response = await request(api, "/api/premium-emoji/file/" + item.id);
        if (!response.ok) throw new Error(String(response.status));
        if (item.format === "lottie") return { text: await response.text() };
        return { url: URL.createObjectURL(await response.blob()) };
      });
      job.catch(() => assets.delete(item.id));
      assets.set(item.id, job);
    }
    return assets.get(item.id);
  }

  // box ichiga emojini qo‘yadi; qaytgan obyekt bilan to‘xtatiladi.
  function draw(box, format, data) {
    if (format === "lottie") {
      const holder = el("span", "nxe-play");
      // lottie obyektni o‘zgartiradi, shuning uchun har safar yangidan o‘qiladi.
      const animationData = JSON.parse(data.text);
      box.replaceChildren(holder);
      const animation = window.lottie.loadAnimation({
        container: holder, renderer: "svg", loop: true, autoplay: !still, animationData
      });
      return {
        play: () => { if (!still) animation.play(); },
        pause: () => animation.pause(),
        destroy: () => animation.destroy()
      };
    }

    if (format === "video") {
      const video = el("video", "nxe-play");
      video.muted = true;
      video.loop = true;
      video.playsInline = true;
      video.autoplay = !still;
      video.src = data.url;
      box.replaceChildren(video);
      const play = () => { if (!still) video.play().catch(() => {}); };
      play();
      return { play, pause: () => video.pause(), destroy: () => { video.pause(); video.removeAttribute("src"); video.load(); } };
    }

    const image = el("img", "nxe-play");
    image.alt = "";
    image.src = data.url;
    box.replaceChildren(image);
    return { play() {}, pause() {}, destroy() {} };
  }

  function close() {
    if (!scene) return;
    scene.observers.forEach((observer) => observer.disconnect());
    scene.cards.forEach((player) => player.destroy());
    scene.thumbs.forEach((player) => player.destroy());
    scene.thumbs.clear();
    scene.panel?.remove();
    scene = null;
  }

  // Tanlangan emojini hamma premium kartasiga qo‘yadi.
  async function dress(mine, item) {
    mine.wanted = item.id;
    const data = await asset(mine.api, item);
    if (scene !== mine || mine.wanted !== item.id) return;
    mine.cards.forEach((player) => player.destroy());
    mine.cards = [...mine.root.querySelectorAll(".nxg-grid .nxg-art")]
      .map((box) => draw(box, item.format, data));
  }

  function buildPanel(mine, info) {
    const panel = el("div", "nxe-admin");
    const toggle = el("button", "nxe-toggle", "Emoji tanlash (faqat admin ko‘radi)");
    const body = el("div", "nxe-body");
    const list = el("div", "nxe-list");
    const status = el("p", "nxe-status");
    const actions = el("div", "nxe-actions");
    const publish = el("button", "nxe-publish", "Hammaga ko‘rsatish");
    const hide = el("button", "nxe-hide", "Yashirish");
    toggle.type = publish.type = hide.type = "button";

    let saved = info.selected?.id || "";
    let chosen = saved;
    let published = Boolean(info.published && saved);
    let busy = false;

    function paint(message) {
      list.querySelectorAll(".nxe-item").forEach((button) => {
        button.classList.toggle("on", button.dataset.id === chosen);
        button.setAttribute("aria-pressed", String(button.dataset.id === chosen));
      });
      publish.disabled = busy || !chosen || (published && chosen === saved);
      hide.hidden = !published;
      hide.disabled = busy;
      status.textContent = message || (
        published && chosen === saved ? "Hozir hamma foydalanuvchi ko‘ryapti."
          : chosen ? "Bu tanlov hozircha faqat sizda ko‘rinyapti."
            : "Yoqqan emojini bosing."
      );
    }

    async function save(emojiId, visible) {
      busy = true;
      paint("Saqlanmoqda…");
      let message = "";
      try {
        const response = await request(mine.api, "/api/admin/premium-emoji", {
          method: "PUT",
          body: JSON.stringify({ emoji_id: emojiId, published: visible })
        });
        if (!response.ok) throw new Error(String(response.status));
        saved = emojiId;
        published = visible;
      } catch (_) {
        message = "Saqlanmadi. Mini App’ni qayta ochib urinib ko‘ring.";
      }
      busy = false;
      paint(message);
    }

    publish.addEventListener("click", () => save(chosen, true));
    hide.addEventListener("click", () => save(saved, false));

    // Faqat ko‘rinib turgan emojilar chiziladi, telefon qotmasligi uchun.
    const visible = new Set();
    const viewer = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        const button = entry.target;
        if (!entry.isIntersecting) {
          visible.delete(button);
          mine.thumbs.get(button)?.destroy();
          mine.thumbs.delete(button);
          button.replaceChildren();
          return;
        }
        visible.add(button);
        const item = button.nxeItem;
        asset(mine.api, item).then((data) => {
          if (scene !== mine || !visible.has(button) || mine.thumbs.has(button)) return;
          mine.thumbs.set(button, draw(button, item.format, data));
        }).catch(() => {});
      });
    }, { root: list, rootMargin: "40px 0px" });
    mine.observers.push(viewer);

    info.items.forEach((item, index) => {
      const button = el("button", "nxe-item");
      button.type = "button";
      button.dataset.id = item.id;
      button.nxeItem = item;
      button.setAttribute("aria-label", "Emoji " + (index + 1));
      button.addEventListener("click", () => {
        chosen = item.id;
        paint();
        dress(mine, item).catch(() => paint("Bu emoji yuklanmadi."));
      });
      list.append(button);
      viewer.observe(button);
    });

    body.hidden = published;
    toggle.setAttribute("aria-expanded", String(!body.hidden));
    toggle.addEventListener("click", () => {
      body.hidden = !body.hidden;
      toggle.setAttribute("aria-expanded", String(!body.hidden));
    });

    actions.append(publish, hide);
    body.append(list, status, actions);
    panel.append(toggle, body);
    mine.root.append(panel);
    mine.panel = panel;
    paint();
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
      mine.cards.forEach((player) => player[method]());
      mine.thumbs.forEach((player) => player[method]());
    });
    hidden.observe(backdrop, { attributes: true, attributeFilter: ["hidden"] });
    mine.observers.push(hidden);
  }

  async function show(select, api) {
    close();
    const root = select?.parentNode?.querySelector(".nxg"); // gift-ui.js chizgan kartalar
    if (!root || !api?.initData) return;

    const mine = scene = { root, api, cards: [], thumbs: new Map(), observers: [], panel: null, wanted: "" };
    watch(mine);

    try {
      const response = await request(api, "/api/premium-emoji");
      if (!response.ok) return;
      const info = await response.json();
      if (scene !== mine) return;
      if (info.admin && info.items?.length) buildPanel(mine, info);
      if (info.selected) await dress(mine, info.selected);
    } catch (_) {
      // Xato bo‘lsa o‘z rasmlarimiz qoladi.
    }
  }

  window.NexarPremiumEmoji = { show };
})();
