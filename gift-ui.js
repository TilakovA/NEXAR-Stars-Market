/* =========================================================
   GIFT VA PREMIUM KO‘RINISHI (faqat dizayn)
   Gift va Premium oynasidagi ro‘yxat o‘rniga animatsiyali katakchalar chiqaradi.
   Xarid mexanizmi app.js da qoladi: katakcha bosilganda o‘sha
   yashirin <select> qiymati o‘zgaradi. Rasmlar o‘zimizniki.
   ========================================================= */
(() => {
  "use strict";

  // Telegramdagi oddiy giftlarning ID raqamlari -> bizning rasm.
  const BY_ID = {
    "5170145012310081615": "heart",
    "5170233102089322756": "bear",
    "5170250947678437525": "box",
    "5168103777563050263": "rose",
    "5170144170496491616": "cake",
    "5170314324215857265": "bouquet",
    "5170564780938756245": "rocket",
    "6028601630662853006": "champagne",
    "5168043875654172773": "trophy",
    "5170690322832818290": "ring",
    "5170521118301225164": "gem"
  };

  // ID tanish bo‘lmasa, nomiga qarab tanlanadi. Tartib muhim.
  const BY_NAME = [
    [/ayiq|bear|мишк|медвед/, "bear"],
    [/yurak|heart|серд/, "heart"],
    [/atirgul|rose|роза/, "rose"],
    [/tort|cake|торт/, "cake"],
    [/guldasta|bouquet|букет|gul/, "bouquet"],
    [/raketa|rocket|ракет/, "rocket"],
    [/shampan|champagne|шампан/, "champagne"],
    [/kubok|trophy|кубок/, "trophy"],
    [/uzuk|ring|кольц/, "ring"],
    [/olmos|brilliant|diamond|gem|алмаз|бриллиант/, "gem"]
  ];

  const DEFS = `
<svg width="0" height="0" style="position:absolute" aria-hidden="true" id="nxgDefs">
  <defs>
    <linearGradient id="nxg-pink" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ff9ac2"/><stop offset="1" stop-color="#e2306b"/></linearGradient>
    <linearGradient id="nxg-red" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ff6f73"/><stop offset="1" stop-color="#b91434"/></linearGradient>
    <linearGradient id="nxg-gold" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ffe59a"/><stop offset="1" stop-color="#eb9a12"/></linearGradient>
    <linearGradient id="nxg-yellow" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffd866"/><stop offset="1" stop-color="#f3981a"/></linearGradient>
    <linearGradient id="nxg-fur" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#d99a62"/><stop offset="1" stop-color="#965529"/></linearGradient>
    <linearGradient id="nxg-cream" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffedd2"/><stop offset="1" stop-color="#f2c38e"/></linearGradient>
    <linearGradient id="nxg-green" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#6fd08c"/><stop offset="1" stop-color="#1f7d45"/></linearGradient>
    <linearGradient id="nxg-blue" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#b5ecff"/><stop offset="1" stop-color="#2a80dc"/></linearGradient>
    <linearGradient id="nxg-white" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#bccbe2"/></linearGradient>
    <linearGradient id="nxg-bottle" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#4a9c6a"/><stop offset="1" stop-color="#103b27"/></linearGradient>
    <linearGradient id="nxg-violet" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#bfa6ff"/><stop offset="1" stop-color="#6b45d3"/></linearGradient>
    <clipPath id="nxg-crown"><path d="M16 78 12 28l22 20 16-32 16 32 22-20-4 50Z"/></clipPath>
    <clipPath id="nxg-cup"><path d="M26 14H74V34C74 49 63 60 50 60S26 49 26 34Z"/></clipPath>
  </defs>
</svg>`;

  const spark = (x, y, delay, size = 1, color = "#ffc83d") =>
    `<g transform="translate(${x} ${y}) scale(${size})"><path class="a-twinkle" style="animation-delay:${delay}s" d="M0-7 1.8-1.8 7 0 1.8 1.8 0 7-1.8 1.8-7 0-1.8-1.8Z" fill="${color}"/></g>`;

  const bloom = (x, y, color, delay) =>
    `<g class="a-bob" style="animation-delay:${delay}s">` +
    [[0, -8], [7.6, -2.5], [4.7, 6.5], [-4.7, 6.5], [-7.6, -2.5]]
      .map(([dx, dy]) => `<circle cx="${x + dx}" cy="${y + dy}" r="6.8" fill="${color}"/>`).join("") +
    `<circle cx="${x}" cy="${y}" r="5.2" fill="#ffd34d"/></g>`;

  const giftBox = (body, ribbon) => `
    <g class="a-shake" style="transform-origin:50px 90px">
      <rect x="19" y="46" width="62" height="43" rx="7" fill="url(#${body})"/>
      <rect x="19" y="47" width="62" height="7" fill="#000" opacity=".12"/>
      <rect x="44" y="46" width="12" height="43" fill="url(#${ribbon})"/>
      <g class="a-lid" style="transform-origin:50px 46px">
        <rect x="14" y="33" width="72" height="16" rx="6" fill="url(#${body})"/>
        <rect x="44" y="33" width="12" height="16" fill="url(#${ribbon})"/>
        <path d="M50 33C42 15 25 18 28 28c2 8 13 7 22 5Z" fill="url(#${ribbon})"/>
        <path d="M50 33c8-18 25-15 22-5-2 8-13 7-22 5Z" fill="url(#${ribbon})"/>
        <circle cx="50" cy="32" r="5.5" fill="url(#${ribbon})"/>
      </g>
    </g>
    ${spark(16, 22, 0, .8)}${spark(84, 20, .7, 1)}${spark(88, 62, 1.3, .6)}`;

  const ART = {
    heart: `
    <g class="a-beat" style="transform-origin:50px 52px">
      <path d="M50 87C21 69 9 52 9 36c0-13 10-22 22-22 8 0 15 4 19 11 4-7 11-11 19-11 12 0 22 9 22 22 0 16-12 33-41 51Z" fill="url(#nxg-pink)"/>
      <path d="M21 33c1-7 6-11 12-11" stroke="#fff" stroke-opacity=".65" stroke-width="5" stroke-linecap="round" fill="none"/>
      <path d="M11 47 89 40l-2 11-72 7Z" fill="url(#nxg-gold)"/>
      <g class="a-wiggle" style="transform-origin:36px 49px">
        <path d="M36 49C28 35 14 37 17 47c3 7 11 5 19 2Z" fill="url(#nxg-gold)"/>
        <path d="M36 49c1-15 17-19 18-9 1 8-8 11-18 9Z" fill="url(#nxg-gold)"/>
        <path d="M34 51 26 66l7-3 4 6 3-17Z" fill="url(#nxg-gold)"/>
        <circle cx="36" cy="49" r="5" fill="#e8940f"/>
      </g>
    </g>
    ${spark(86, 16, .2, .9, "#ff7fae")}${spark(12, 72, 1.1, .7, "#ff7fae")}`,

    bear: `
    <ellipse cx="50" cy="93" rx="30" ry="4" fill="#1d3456" opacity=".13"/>
    <g class="a-sway" style="transform-origin:50px 90px">
      <circle cx="29" cy="20" r="11" fill="url(#nxg-fur)"/><circle cx="29" cy="20" r="5.5" fill="url(#nxg-cream)"/>
      <circle cx="71" cy="20" r="11" fill="url(#nxg-fur)"/><circle cx="71" cy="20" r="5.5" fill="url(#nxg-cream)"/>
      <ellipse cx="50" cy="69" rx="23" ry="21" fill="url(#nxg-fur)"/>
      <ellipse cx="50" cy="72" rx="13" ry="13" fill="url(#nxg-cream)"/>
      <ellipse cx="33" cy="83" rx="13" ry="10.5" fill="url(#nxg-fur)"/><ellipse cx="32" cy="84" rx="6.5" ry="5.5" fill="url(#nxg-cream)"/>
      <ellipse cx="67" cy="83" rx="13" ry="10.5" fill="url(#nxg-fur)"/><ellipse cx="68" cy="84" rx="6.5" ry="5.5" fill="url(#nxg-cream)"/>
      <ellipse cx="28" cy="64" rx="8" ry="14" transform="rotate(38 28 64)" fill="url(#nxg-fur)"/>
      <g class="a-wave" style="transform-origin:68px 62px">
        <ellipse cx="77" cy="55" rx="8" ry="14" transform="rotate(48 77 55)" fill="url(#nxg-fur)"/>
        <circle cx="83" cy="49" r="4.2" fill="url(#nxg-cream)"/>
      </g>
      <circle cx="50" cy="36" r="23" fill="url(#nxg-fur)"/>
      <ellipse cx="50" cy="44" rx="12" ry="9.5" fill="url(#nxg-cream)"/>
      <ellipse cx="50" cy="40" rx="4.6" ry="3.3" fill="#48281a"/>
      <path d="M50 43v3.5q-3 3.5-6.5 1M50 46.5q3 3.5 6.5 1" stroke="#48281a" stroke-width="1.7" fill="none" stroke-linecap="round"/>
      <g class="a-blink" style="transform-origin:50px 33px">
        <circle cx="40.5" cy="33" r="3.2" fill="#2a160b"/><circle cx="59.5" cy="33" r="3.2" fill="#2a160b"/>
        <circle cx="41.6" cy="31.8" r="1" fill="#fff"/><circle cx="60.6" cy="31.8" r="1" fill="#fff"/>
      </g>
      <path d="M50 58 38 52v13Zm0 0 12-6v13Z" fill="url(#nxg-yellow)"/><circle cx="50" cy="58.5" r="4" fill="#e8940f"/>
    </g>`,

    box: giftBox("nxg-yellow", "nxg-red"),
    other: giftBox("nxg-violet", "nxg-gold"),

    rose: `
    <g class="a-sway" style="transform-origin:50px 95px">
      <path d="M50 52c-3 15 4 28 0 43" stroke="url(#nxg-green)" stroke-width="5" fill="none" stroke-linecap="round"/>
      <path d="M49 74C38 62 24 64 20 72c8 10 21 11 29 2Z" fill="url(#nxg-green)"/>
      <path d="M51 82c8-13 22-13 29-7-5 11-19 15-29 7Z" fill="url(#nxg-green)"/>
      <path d="M37 50c4 7 9 9 13 9s9-2 13-9l-13-5Z" fill="url(#nxg-green)"/>
      <circle cx="50" cy="33" r="24" fill="url(#nxg-red)"/>
      <path d="M27 29c3 18 13 26 23 26s20-8 23-26c-6 9-14 11-23 7-9 4-17 2-23-7Z" fill="#c1163a"/>
      <path d="M33 22c3 12 10 17 17 17s14-5 17-17c-5 5-11 6-17 3-6 3-12 2-17-3Z" fill="#d92a48"/>
      <path d="M50 17c9 0 13 7 9 12s-14 6-16-1 4-9 9-8 6 5 2 7" stroke="#ff9aa2" stroke-width="2.4" fill="none" stroke-linecap="round"/>
    </g>
    <g class="a-fall"><path d="M70 40c7-3 11 2 9 7-5 2-10 0-9-7Z" fill="url(#nxg-red)"/></g>
    ${spark(16, 24, .5, .7, "#ff8d98")}`,

    cake: `
    <ellipse cx="50" cy="88" rx="41" ry="7" fill="url(#nxg-white)"/>
    <rect x="18" y="62" width="64" height="26" rx="8" fill="url(#nxg-cream)"/>
    <path d="M18 71v-2c0-4 3-7 8-7h48c5 0 8 3 8 7v2c0 6-8 6-8 0 0 11-10 11-10 1 0 5-8 5-8 0 0 12-11 12-11 0 0 6-9 6-9 0 0 9-10 9-10 0 0 5-10 5-10-1Z" fill="url(#nxg-pink)"/>
    <rect x="29" y="43" width="42" height="20" rx="7" fill="url(#nxg-pink)"/>
    <path d="M29 51v-2c0-3 3-6 7-6h28c4 0 7 3 7 6v2c0 5-7 5-7 0 0 8-9 8-9 0 0 4-8 4-8 0 0 7-9 7-9 0 0 5-9 5-9 0Z" fill="#fff" opacity=".9"/>
    <path d="M27 80h5M41 83l4-2M57 80h5M70 82l4-2" stroke="#e2306b" stroke-width="2.4" stroke-linecap="round"/>
    ${[37, 50, 63].map((x, i) => `
      <rect x="${x - 2.5}" y="29" width="5" height="15" rx="1.5" fill="url(#nxg-blue)"/>
      <g class="a-flame" style="transform-origin:${x}px 28px;animation-delay:${-i * .17}s">
        <path d="M${x} 14c5 6 6 14 0 14s-5-8 0-14Z" fill="url(#nxg-yellow)"/>
        <ellipse cx="${x}" cy="24" rx="1.6" ry="3" fill="#fff5c4"/>
      </g>`).join("")}`,

    bouquet: `
    <path d="M50 76 30 36M50 76l2-52M50 76l22-40M50 76 42 48M50 76l12-26" stroke="#2f8a50" stroke-width="3" fill="none" stroke-linecap="round"/>
    <path d="M32 54c-13-2-19-10-19-16 11-1 19 4 22 13ZM68 54c13-2 19-10 19-16-11-1-19 4-22 13Z" fill="url(#nxg-green)"/>
    ${bloom(30, 34, "#ff6fa3", 0)}${bloom(72, 34, "#9a74f0", -.6)}${bloom(51, 21, "#f0455f", -1.1)}${bloom(40, 48, "#ffb02e", -1.6)}${bloom(62, 48, "#ff85b5", -.3)}
    <path d="M24 54c10 12 42 12 52 0L54 94c-2 3-6 3-8 0Z" fill="url(#nxg-violet)"/>
    <path d="M24 54 50 95 41 61Z" fill="#fff" opacity=".22"/>
    <path d="M50 74 38 67v13Zm0 0 12-7v13Z" fill="url(#nxg-gold)"/><circle cx="50" cy="74" r="4" fill="#e8940f"/>`,

    rocket: `
    ${spark(16, 22, 0, .9)}${spark(84, 68, .8, .8)}${spark(20, 66, 1.4, .6)}
    <g class="a-fly">
      <g transform="rotate(38 50 50)">
        <g class="a-flame" style="transform-origin:50px 74px">
          <path d="M41 73c1 11 6 17 9 23 3-6 8-12 9-23Z" fill="url(#nxg-yellow)"/>
          <path d="M45.500 73c0 7 3 10 4.500 14 1.500-4 4.500-7 4.500-14Z" fill="#fff3b0"/>
        </g>
        <path d="M37 52 23 75c0 2 2 3 3 2l13-6ZM63 52l14 23c0 2-2 3-3 2l-13-6Z" fill="url(#nxg-red)"/>
        <path d="M50 4c17 15 19 43 12 70H38C31 47 33 19 50 4Z" fill="url(#nxg-white)"/>
        <path d="M50 4c7 6 11 13 13 21H37c2-8 6-15 13-21Z" fill="url(#nxg-red)"/>
        <circle cx="50" cy="41" r="10" fill="url(#nxg-blue)" stroke="#8ea3c4" stroke-width="3"/>
        <circle cx="47" cy="38" r="2.600" fill="#fff" opacity=".8"/>
        <rect x="38" y="66" width="24" height="5" fill="url(#nxg-red)"/>
      </g>
    </g>`,

    champagne: `
    <g transform="rotate(-13 50 55)">
      <path d="M43 30V15h14v15c0 8 12 12 12 25v34c0 4-3 6-7 6H38c-4 0-7-2-7-6V55c0-13 12-17 12-25Z" fill="url(#nxg-bottle)"/>
      <path d="M43 15h14v14H43Z" fill="url(#nxg-gold)"/>
      <rect x="34" y="60" width="32" height="21" rx="4" fill="url(#nxg-cream)"/>
      <path d="m50 63 2.300 4.800 5.200.700-3.800 3.600.900 5.200L50 74.800l-4.600 2.500.900-5.200-3.800-3.600 5.200-.700Z" fill="url(#nxg-gold)"/>
      <path d="M37 54v34" stroke="#fff" stroke-opacity=".3" stroke-width="3" stroke-linecap="round"/>
      <g class="a-cork" style="transform-origin:50px 10px"><rect x="44" y="5" width="12" height="11" rx="3.500" fill="#c9925a"/></g>
    </g>
    ${[[36, 16, 3.2, 0], [28, 26, 2.2, .7], [46, 8, 2.6, 1.2], [22, 16, 1.8, 1.7]].map(([x, y, r, d]) =>
      `<circle class="a-bubble" style="animation-delay:${d}s" cx="${x}" cy="${y + 14}" r="${r}" fill="#ffd86b"/>`).join("")}
    ${spark(82, 24, .4, .8)}`,

    trophy: `
    <g class="a-hop">
      <path d="M28 21C11 20 12 47 36 49M72 21c17-1 16 26-8 28" stroke="url(#nxg-gold)" stroke-width="6.500" fill="none" stroke-linecap="round"/>
      <path d="M26 14h48v20c0 15-11 26-24 26S26 49 26 34Z" fill="url(#nxg-gold)"/>
      <g clip-path="url(#nxg-cup)"><path class="a-shine" d="M38 8h10L36 66H26Z" fill="#fff" opacity=".55"/></g>
      <rect x="23" y="11" width="54" height="8" rx="4" fill="#ffd35c"/>
      <path d="m50 24 3.400 7 7.600 1-5.500 5.300 1.400 7.600L50 41.300l-6.900 3.600 1.400-7.600L39 32l7.600-1Z" fill="#fff6cf"/>
      <rect x="45" y="58" width="10" height="16" fill="url(#nxg-gold)"/>
      <path d="M36 73h28l5 17H31Z" fill="url(#nxg-fur)"/>
      <rect x="40" y="79" width="20" height="6" rx="2" fill="url(#nxg-gold)"/>
    </g>
    ${spark(14, 12, 0, .9)}${spark(88, 56, .9, .7)}${spark(84, 8, 1.5, .6)}`,

    ring: `
    <ellipse cx="50" cy="94" rx="24" ry="3.500" fill="#1d3456" opacity=".13"/>
    <g class="a-tilt" style="transform-origin:50px 90px">
      <circle cx="50" cy="65" r="24" fill="none" stroke="url(#nxg-gold)" stroke-width="10"/>
      <path d="M31 60a20 20 0 0 1 14-15" stroke="#fff" stroke-opacity=".7" stroke-width="3" fill="none" stroke-linecap="round"/>
      <path d="M39 36h22l-5 10H44Z" fill="url(#nxg-gold)"/>
      <path d="M32 23 41 11h18l9 12-18 19Z" fill="url(#nxg-blue)"/>
      <path d="M32 23h36M41 11l3 12 6-12 6 12 3-12M44 23l6 19 6-19" stroke="#fff" stroke-opacity=".75" stroke-width="1.500" fill="none"/>
    </g>
    ${spark(72, 14, 0, 1.1, "#7fd0ff")}${spark(22, 34, .8, .8, "#7fd0ff")}${spark(84, 52, 1.4, .6)}`,

    gem: `
    <ellipse class="a-shadow" style="transform-origin:50px 93px" cx="50" cy="93" rx="22" ry="3.500" fill="#1d3456" opacity=".16"/>
    <g class="a-float">
      <path d="M17 36 33 17h34l16 19-33 47Z" fill="url(#nxg-blue)"/>
      <path class="a-shimmer" d="M17 36h23l10 47Z" fill="#fff"/>
      <path class="a-shimmer" style="animation-delay:-1s" d="M40 36 50 17l10 19Z" fill="#fff"/>
      <path class="a-shimmer" style="animation-delay:-.5s" d="M83 36H60l7-19Z" fill="#fff"/>
      <path d="M17 36h66M33 17l7 19 10 47M67 17l-7 19-10 47M40 36l10-19 10 19" stroke="#fff" stroke-opacity=".7" stroke-width="1.600" fill="none"/>
    </g>
    ${spark(14, 18, 0, 1, "#7fd0ff")}${spark(86, 62, .9, .8, "#7fd0ff")}${spark(84, 14, 1.5, .7)}`
  };

  // ---------- Premium muddatlari uchun rasmlar ----------
  const PREMIUM_ART = { 1: "medal", 3: "crystal", 6: "crown", 12: "royal" };

  ART.medal = `
    <g class="a-swing" style="transform-origin:50px 6px">
      <path d="M27 6h19l12 40H42Z" fill="url(#nxg-blue)"/>
      <path d="M73 6H54L42 46h16Z" fill="url(#nxg-violet)"/>
      <circle cx="50" cy="65" r="27" fill="url(#nxg-gold)"/>
      <circle cx="50" cy="65" r="20" fill="url(#nxg-white)"/>
      <path d="m50 51 4.200 8.800 9.600 1.200-7 6.700 1.800 9.500L50 72.500l-8.600 4.700 1.800-9.500-7-6.700 9.600-1.200Z" fill="url(#nxg-blue)"/>
    </g>
    ${spark(14, 42, 0, .8)}${spark(87, 76, 1, .7)}`;

  ART.crystal = `
    <ellipse class="a-shadow" style="transform-origin:50px 93px" cx="50" cy="93" rx="28" ry="3.500" fill="#1d3456" opacity=".16"/>
    <g class="a-float">
      <path d="M50 8 66 28v46L50 88 34 74V28Z" fill="url(#nxg-violet)"/>
      <path class="a-shimmer" d="M50 8 34 28v46l16 14Z" fill="#fff"/>
      <path d="M24 44 37 54v26l-11 8-11-10V55Z" fill="url(#nxg-blue)"/>
      <path d="M76 44 63 54v26l11 8 11-10V55Z" fill="url(#nxg-pink)"/>
      <path d="M50 8v80M34 28l16 10 16-10M24 44l2 44M76 44l-2 44" stroke="#fff" stroke-opacity=".55" stroke-width="1.500" fill="none"/>
    </g>
    ${spark(16, 24, 0, 1, "#b79bff")}${spark(85, 28, .9, .9, "#ff8fc0")}${spark(78, 10, 1.4, .5)}`;

  ART.crown = `
    <g class="a-hop">
      <path d="M16 78 12 28l22 20 16-32 16 32 22-20-4 50Z" fill="url(#nxg-gold)"/>
      <circle cx="12" cy="27" r="5" fill="url(#nxg-gold)"/><circle cx="50" cy="15" r="6" fill="url(#nxg-gold)"/><circle cx="88" cy="27" r="5" fill="url(#nxg-gold)"/>
      <rect x="15" y="74" width="70" height="13" rx="5" fill="#eb9a12"/>
      <g clip-path="url(#nxg-crown)"><path class="a-shine" d="M34 10h11L31 90H20Z" fill="#fff" opacity=".45"/></g>
      <circle cx="50" cy="61" r="7" fill="url(#nxg-red)"/><circle cx="30" cy="65" r="4.500" fill="url(#nxg-blue)"/><circle cx="70" cy="65" r="4.500" fill="url(#nxg-blue)"/>
    </g>
    ${spark(22, 12, 0, .8)}${spark(80, 8, 1, .7)}`;

  ART.royal = `
    <g class="a-spin" style="transform-origin:50px 52px">
      ${Array.from({ length: 12 }, (_, i) =>
        `<path d="M50 52 45 2h10Z" fill="#ffc83d" opacity=".28" transform="rotate(${i * 30} 50 52)"/>`).join("")}
    </g>
    <g class="a-hop">
      <path d="M22 68C17 36 35 24 50 24s33 12 28 44Z" fill="url(#nxg-violet)"/>
      <path d="M18 76 13 37l20 17 17-30 17 30 20-17-5 39Z" fill="url(#nxg-gold)"/>
      <path d="M50 8 58 18 50 29 42 18Z" fill="url(#nxg-blue)"/>
      <rect x="17" y="72" width="66" height="15" rx="6" fill="url(#nxg-gold)"/>
      <path d="m50 73 7 6.500-7 6.500-7-6.500Z" fill="url(#nxg-red)"/>
      <circle cx="30" cy="79.500" r="4" fill="url(#nxg-blue)"/><circle cx="70" cy="79.500" r="4" fill="url(#nxg-blue)"/>
      <circle cx="13" cy="36" r="5" fill="url(#nxg-white)"/><circle cx="87" cy="36" r="5" fill="url(#nxg-white)"/>
      <circle cx="50" cy="56" r="7" fill="url(#nxg-pink)"/>
    </g>
    ${spark(16, 16, .2, .9)}${spark(85, 18, 1.1, 1)}${spark(90, 66, .6, .6)}`;

  const artKey = (gift) => {
    const byId = BY_ID[String(gift.telegram_id || "")];
    if (byId) return byId;
    const name = String(gift.name || "").toLowerCase();
    const found = BY_NAME.find(([pattern]) => pattern.test(name));
    if (found) return found[1];
    return /sovg|box|gift|подар/.test(name) ? "box" : "other";
  };

  const money = (value) =>
    Number(value || 0).toLocaleString("ru-RU").replace(/\s/g, " ") + " so‘m";

  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };

  let current = null;

  function teardown() {
    if (!current) return;
    current.observers.forEach((observer) => observer.disconnect());
    current.select.removeEventListener("change", current.onChange);
    current.root.remove();
    current.select.classList.remove("nxg-hidden");
    current.modal.classList.remove("nxg-modal");
    current.desc?.classList.remove("nxg-quiet");
    current = null;
  }

  function burst(tile) {
    const box = el("span", "nxg-burst");
    for (let i = 0; i < 8; i++) {
      const dot = el("i");
      dot.style.setProperty("--a", i * 45 + "deg");
      box.append(dot);
    }
    tile.append(box);
    setTimeout(() => box.remove(), 700);
  }

  function mount(select, config) {
    teardown();

    const modal = select?.closest(".modal");

    // Sotuvda hech narsa bo‘lmasa eski ko‘rinish o‘zicha qoladi.
    if (!modal || !config.items.length) return;

    if (!document.getElementById("nxgDefs")) {
      document.body.insertAdjacentHTML("beforeend", DEFS);
    }

    const button = modal.querySelector("#modalAction");
    const desc = modal.querySelector("#modalDescription");
    const root = el("div", "nxg");
    const grid = el("div", "nxg-grid " + (config.layout || ""));

    root.append(el("span", "nxg-label", config.title), grid);
    grid.setAttribute("role", "radiogroup");
    grid.setAttribute("aria-label", config.title);

    config.items.forEach((item, index) => {
      const tile = el("button", "nxg-tile");
      const art = el("span", "nxg-art");

      tile.type = "button";
      tile.dataset.id = item.id;
      tile.setAttribute("role", "radio");
      tile.setAttribute("aria-checked", "false");
      tile.setAttribute("aria-label", item.aria);
      tile.style.setProperty("--d", (-index * 0.37).toFixed(2) + "s");
      art.innerHTML =
        `<svg viewBox="0 0 100 100" aria-hidden="true">${ART[item.art]}</svg>`;

      tile.append(art);
      if (item.name) tile.append(el("span", "nxg-name", item.name));
      if (item.badge) tile.append(el("span", "nxg-stars", item.badge));
      tile.append(el("span", "nxg-price", money(item.price)));
      if (item.tag) tile.append(el("span", "nxg-tag", item.tag));

      tile.addEventListener("click", () => {
        select.value = tile.dataset.id;
        select.dispatchEvent(new Event("change", { bubbles: true }));
        burst(tile);
      });

      grid.append(tile);
    });

    if (config.balance !== undefined && config.balance !== null) {
      const line = el("div", "nxg-balance");
      line.append(el("span", "", "Balansingiz"), el("b", "", money(config.balance)));
      root.append(line);
    }

    function paint() {
      grid.querySelectorAll(".nxg-tile").forEach((tile) => {
        const on = tile.dataset.id === select.value;
        tile.classList.toggle("on", on);
        tile.setAttribute("aria-checked", String(on));
      });
      label();
    }

    // Tugma yozuvi: app.js uni qayta yozsa ham tanlangan narx ko‘rinadi.
    function label() {
      if (!button || button.disabled || select.hidden) return;
      const item = config.items.find((i) => i.id === select.value);
      const text = item ? config.action + " — " + money(item.price) : "Buyurtma berish";
      if (button.textContent !== text) button.textContent = text;
    }

    // Narx katakchada ko‘rinadi; xatolik matnlari esa yashirilmaydi.
    function quiet() {
      desc?.classList.toggle("nxg-quiet", config.quiet.test(desc.textContent));
    }

    const watch = (target, options, callback) => {
      const observer = new MutationObserver(callback);
      if (target) observer.observe(target, options);
      return observer;
    };

    select.classList.add("nxg-hidden");
    select.after(root);
    modal.classList.add("nxg-modal");

    select.addEventListener("change", paint);

    current = {
      onChange: paint,
      root,
      select,
      modal,
      desc,
      observers: [
        // Boshqa xizmat oynasi ochilsa katakchalar olib tashlanadi.
        watch(select, { attributes: true, attributeFilter: ["hidden"] }, () => {
          if (select.hidden) teardown();
        }),
        watch(button, { attributes: true, attributeFilter: ["disabled"], childList: true }, label),
        watch(desc, { childList: true, characterData: true, subtree: true }, quiet)
      ]
    };

    paint();
    quiet();
  }

  // app.js bilan bir xil saralash, faqat sotuvdagi giftlar.
  function show(select, gifts, balance) {
    mount(select, {
      title: "Sovg‘ani tanlang",
      action: "Sotib olish",
      quiet: /^(Narxi:|Hozircha mavjud emas|Username va sovg)/,
      balance,
      items: (gifts || [])
        .filter((g) => g.active && Number(g.price_uzs) > 0)
        .map((g) => {
          const stars = Number(g.price_stars) || 0;
          return {
            id: String(g.id),
            art: artKey(g),
            price: g.price_uzs,
            badge: stars ? "⭐ " + stars : "",
            aria: g.name + (stars ? ", " + stars + " Stars" : "") + ", " + money(g.price_uzs)
          };
        })
    });
  }

  // Premium balansdan yechilmaydi (buyurtma sifatida ketadi), shuning
  // uchun bu yerda balans ko‘rsatilmaydi.
  function showPremium(select, options) {
    mount(select, {
      title: "Muddatni tanlang",
      layout: "nxg-two",
      action: "Buyurtma berish",
      quiet: /^(Narxi:|Hozircha mavjud emas|Muddatni tanlang|Username va obuna)/,
      items: (options || [])
        .filter((o) => o.available && Number(o.price_uzs) > 0)
        .map((o) => {
          const months = Number(o.duration_months);
          const tag = months === 1 ? "Admin orqali" : "";
          return {
            id: String(months),
            art: PREMIUM_ART[months] || "crown",
            name: months + " oy",
            price: o.price_uzs,
            tag,
            aria: months + " oy, " + money(o.price_uzs) + (tag ? ", " + tag : "")
          };
        })
    });
  }

  window.NexarGiftUI = { show, showPremium };
})();
