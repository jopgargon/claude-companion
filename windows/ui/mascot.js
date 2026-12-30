/* 16-Bit Pixel OS Full-Width CRT Diorama & Canonical 4-Legged Pixel Clawd Renderer (60 FPS).
 * Renders onto a native 368x176 integer pixel buffer (exact 4x of 92x44 macro-pixel room — zero black side margins!)
 * with a compact 6x7 bold 16-bit arcade pixel font HUD status badge in the top-left corner.
 */

window.MascotRenderer = (() => {
  const PIXEL_FONT_COMPACT = {
    " ": ["000","000","000","000","000","000","000"],
    ".": ["00","00","00","00","00","11","11"],
    ":": ["00","11","11","00","11","11","00"],
    "·": ["00","00","00","11","11","00","00"],
    "-": ["0000","0000","0000","1111","0000","0000","0000"],
    "!": ["11","11","11","11","00","11","11"],
    "?": ["011110","110011","000110","001100","000000","001100","001100"],
    "/": ["000011","000110","001100","001100","011000","110000","000000"],
    "%": ["110011","110110","001100","001100","011011","110011","000000"],
    "(": ["0110","1100","1100","1100","1100","1100","0110"],
    ")": ["0110","0011","0011","0011","0011","0011","0110"],
    "0": ["011110","110011","110111","111011","110011","110011","011110"],
    "1": ["001100","011100","001100","001100","001100","001100","011110"],
    "2": ["011110","110011","000011","001110","011000","110000","111111"],
    "3": ["111110","000011","000011","011110","000011","000011","111110"],
    "4": ["000110","001110","011010","110010","111111","000110","000110"],
    "5": ["111111","110000","111110","000011","000011","110011","011110"],
    "6": ["011110","110000","111110","110011","110011","110011","011110"],
    "7": ["111111","000011","000110","001100","011000","011000","011000"],
    "8": ["011110","110011","110011","011110","110011","110011","011110"],
    "9": ["011110","110011","110011","011111","000011","000011","011110"],
    "A": ["011110","110011","110011","111111","110011","110011","110011"],
    "B": ["111110","110011","110011","111110","110011","110011","111110"],
    "C": ["011110","110011","110000","110000","110000","110011","011110"],
    "D": ["111100","110110","110011","110011","110011","110110","111100"],
    "E": ["111111","110000","110000","111110","110000","110000","111111"],
    "F": ["111111","110000","110000","111110","110000","110000","110000"],
    "G": ["011110","110011","110000","110111","110011","110011","011111"],
    "H": ["110011","110011","110011","111111","110011","110011","110011"],
    "I": ["011110","001100","001100","001100","001100","001100","011110"],
    "J": ["000111","000011","000011","000011","110011","110011","011110"],
    "K": ["110011","110110","111100","111000","111100","110110","110011"],
    "L": ["110000","110000","110000","110000","110000","110000","111111"],
    "M": ["1100011","1110111","1111111","1101011","1100011","1100011","1100011"],
    "N": ["110011","111011","111111","110111","110011","110011","110011"],
    "O": ["011110","110011","110011","110011","110011","110011","011110"],
    "P": ["111110","110011","110011","111110","110000","110000","110000"],
    "Q": ["011110","110011","110011","110011","110111","110010","011101"],
    "R": ["111110","110011","110011","111110","110110","110011","110011"],
    "S": ["011111","110000","110000","011110","000011","000011","111110"],
    "T": ["111111","001100","001100","001100","001100","001100","001100"],
    "U": ["110011","110011","110011","110011","110011","110011","011110"],
    "V": ["110011","110011","110011","110011","110011","011110","001100"],
    "W": ["1100011","1100011","1100011","1101011","1111111","1110111","1100011"],
    "X": ["110011","110011","011110","001100","011110","110011","110011"],
    "Y": ["110011","110011","011110","001100","001100","001100","001100"],
    "Z": ["111111","000011","000110","001100","011000","110000","111111"],
    "А": ["011110","110011","110011","111111","110011","110011","110011"],
    "Б": ["111111","110000","110000","111110","110011","110011","111110"],
    "В": ["111110","110011","110011","111110","110011","110011","111110"],
    "Г": ["111111","110000","110000","110000","110000","110000","110000"],
    "Д": ["0011110","0110011","0110011","0110011","0110011","1111111","1100011"],
    "Е": ["111111","110000","110000","111110","110000","110000","111111"],
    "Ё": ["011011","000000","111111","110000","111110","110000","111111"],
    "Ж": ["1101011","1101011","0111110","0011100","0111110","1101011","1101011"],
    "З": ["011110","110011","000011","001110","000011","110011","011110"],
    "И": ["110011","110011","110111","111111","111011","110011","110011"],
    "Й": ["011110","000000","110011","110111","111111","111011","110011"],
    "К": ["110011","110110","111100","111000","111100","110110","110011"],
    "Л": ["001111","011011","110011","110011","110011","110011","110011"],
    "М": ["1100011","1110111","1111111","1101011","1100011","1100011","1100011"],
    "Н": ["110011","110011","110011","111111","110011","110011","110011"],
    "О": ["011110","110011","110011","110011","110011","110011","011110"],
    "П": ["111111","110011","110011","110011","110011","110011","110011"],
    "Р": ["111110","110011","110011","111110","110000","110000","110000"],
    "С": ["011110","110011","110000","110000","110000","110011","011110"],
    "Т": ["111111","001100","001100","001100","001100","001100","001100"],
    "У": ["110011","110011","110011","011111","000011","110011","011110"],
    "Ф": ["0011100","0111110","1101011","1101011","0111110","0011100","0001000"],
    "Х": ["110011","110011","011110","001100","011110","110011","110011"],
    "Ц": ["1100110","1100110","1100110","1100110","1100110","1111111","0000011"],
    "Ч": ["110011","110011","110011","011111","000011","000011","000011"],
    "Ш": ["1101011","1101011","1101011","1101011","1101011","1101011","1111111"],
    "Щ": ["1101011","1101011","1101011","1101011","1101011","1111111","0000011"],
    "Ъ": ["1110000","0110000","0110000","0111110","0110011","0110011","0111110"],
    "Ы": ["1100011","1100011","1100011","1111011","1101011","1101011","1111011"],
    "Ь": ["110000","110000","110000","111110","110011","110011","111110"],
    "Э": ["011110","110011","000011","001111","000011","110011","011110"],
    "Ю": ["1100110","1101011","1101011","1111011","1101011","1101011","1100110"],
    "Я": ["011111","110011","110011","011111","001111","011011","110011"],
  };

  const HUD_META = {
    active: { text: "CLAUDE В СЕТИ", col: "#72F5A5", bars: 4 },
    sleeping: { text: "CLAUDE СПИТ", col: "#CFC7BA", bars: 0 },
    need_proxy: { text: "НУЖЕН ПРОКСИ!", col: "#FF7A73", bars: 1 },
    ask_clean: { text: "ПРОВЕРКА СЛЕДОВ", col: "#FFC14D", bars: 2 },
    cleaning: { text: "ЧИСТКА ХВОСТОВ", col: "#63C7FF", bars: -1 },
    cleaned_ready: { text: "ПРОФИЛЬ ЧИСТ", col: "#72F5A5", bars: 3 },
    searching: { text: "ПОИСК CLAUDE...", col: "#FF9E7E", bars: -1 },
    missing_claude: { text: "НЕ УСТАНОВЛЕН", col: "#FFC14D", bars: 1 },
    installing: { text: "УСТАНОВКА...", col: "#63C7FF", bars: -1 },
    waking: { text: "ПОДКЛЮЧЕНИЕ...", col: "#FF9E7E", bars: -1 },
    claude_closed: { text: "CLAUDE ЗАКРЫТ", col: "#FFC14D", bars: 3 },
  };

  let canvasEl = null;
  let destCtx = null;
  let animStarted = false;
  let currentState = "sleeping";
  let currentMeta = {};

  let targetMouseX = 0;
  let targetMouseY = 0;
  let mouseNormX = 0;
  let mouseNormY = 0;

  window.addEventListener("mousemove", (e) => {
    targetMouseX = (e.clientX / Math.max(1, window.innerWidth)) * 2 - 1;
    targetMouseY = (e.clientY / Math.max(1, window.innerHeight)) * 2 - 1;
  });

  // Native 368x176 integer pixel buffer (= 92x44 macro-pixel room at exact 4x scale)
  const offBuf = document.createElement("canvas");
  offBuf.width = 368;
  offBuf.height = 176;
  const pw = offBuf.getContext("2d");

  function mpx(x, y, w, h, col) {
    pw.fillStyle = col;
    pw.fillRect((x * 4) | 0, (y * 4) | 0, (w * 4) | 0, (h * 4) | 0);
  }

  function measurePixelText(text) {
    const up = String(text || "").toUpperCase();
    let w = 0;
    for (let i = 0; i < up.length; i++) {
      const g = PIXEL_FONT_COMPACT[up[i]] || PIXEL_FONT_COMPACT["?"];
      w += g[0].length + (i < up.length - 1 ? 1 : 0);
    }
    return w;
  }

  function drawPixelText1x(text, x, y, color, shadowColor = "#08070C") {
    const up = String(text || "").toUpperCase();
    let curX = x | 0;
    const baseY = y | 0;
    for (let i = 0; i < up.length; i++) {
      const g = PIXEL_FONT_COMPACT[up[i]] || PIXEL_FONT_COMPACT["?"];
      const gw = g[0].length;
      for (let r = 0; r < g.length; r++) {
        const row = g[r];
        for (let c = 0; c < gw; c++) {
          if (row[c] === "1") {
            if (shadowColor) {
              pw.fillStyle = shadowColor;
              pw.fillRect(curX + c + 1, baseY + r + 1, 1, 1);
            }
            pw.fillStyle = color;
            pw.fillRect(curX + c, baseY + r, 1, 1);
          }
        }
      }
      curX += gw + 1;
    }
  }

  function drawBit(x, y, bit, col) {
    if (bit) {
      mpx(x + 1, y, 1, 5, col);
      mpx(x, y + 1, 1, 1, col);
    } else {
      mpx(x, y, 3, 1, col);
      mpx(x, y + 4, 3, 1, col);
      mpx(x, y + 1, 1, 3, col);
      mpx(x + 2, y + 1, 1, 3, col);
    }
  }

  function drawFirewallPylon(sx, sy, st, t) {
    mpx(sx - 1, sy + 12, 12, 2, "rgba(6,5,5,0.72)");
    mpx(sx + 1, sy, 8, 13, "#171413");
    mpx(sx, sy + 1, 10, 11, "#171413");
    mpx(sx + 1, sy + 1, 8, 11, "#2E323B");
    mpx(sx + 1, sy + 1, 8, 1, "#49505E");

    let shCol = "#65B883";
    if (st === "need_proxy") {
      shCol = "#E06C65";
    } else if (currentMeta.rulesNeedRefresh || st === "claude_closed" || st === "ask_clean") {
      shCol = "#FFC14D";
    } else if (st === "sleeping" && !currentMeta.fwEnabled) {
      shCol = "#656A75";
    }

    const pulse = st !== "sleeping" && (Math.floor(t * 3) % 2 === 0);
    mpx(sx + 3, sy + 3, 4, 3, shCol);
    mpx(sx + 4, sy + 6, 2, 2, shCol);
    if (pulse) {
      mpx(sx + 4, sy + 4, 2, 1, "#DDFCE8");
    }
    mpx(sx + 2, sy + 10, 6, 1, "#1A1C21");
  }

  function drawPixelServerRack(sx, sy, ledMode, t) {
    mpx(sx - 1, sy + 13, 13, 2, "rgba(6,5,5,0.72)");
    mpx(sx + 1, sy, 9, 14, "#181514");
    mpx(sx, sy + 1, 11, 12, "#181514");

    for (let u = 0; u < 3; u++) {
      const uy = sy + 1 + u * 4;
      mpx(sx + 1, uy, 9, 3, "#353840");
      mpx(sx + 1, uy, 9, 1, "#4D525E");
      mpx(sx + 2, uy + 1, 3, 1, "#1D1F24");

      let led1 = "#4A4E58";
      let led2 = "#4A4E58";
      if (ledMode === "active") {
        const blink = ((Math.floor(t * 5) + u) % 3) !== 0;
        led1 = "#65B883";
        led2 = blink ? "#72F5A5" : "#2D6342";
      } else if (ledMode === "waking") {
        const activeBlade = Math.floor(t * 6) % 3 === u;
        led1 = activeBlade ? "#55B8FF" : "#284B6B";
        led2 = "#E5A93C";
      } else if (ledMode === "alert") {
        const blink = Math.floor(t * 4) % 2 === 0;
        led1 = blink ? "#FFBE4D" : "#6B4E1B";
        led2 = "#E06C65";
      } else if (ledMode === "err") {
        const blink = Math.floor(t * 3) % 2 === 0;
        led1 = blink ? "#FF7A73" : "#4A201E";
        led2 = "#26282E";
      } else if (ledMode === "sleep") {
        led1 = u === 0 ? "#7D6536" : "#26282E";
      }
      mpx(sx + 7, uy + 1, 1, 1, led1);
      mpx(sx + 9, uy + 1, 1, 1, led2);
    }
  }

  function drawStandingPixelClawd(bx, by, opts) {
    const outline = "#1B120E";
    const bodyMain = opts.dim ? "#B86448" : "#E07A58";
    const bodyHi = opts.dim ? "#CE7B5F" : "#F49E80";
    const bodyShine = opts.dim ? "#E29B82" : "#FFD2C2";
    const bodyShade = opts.dim ? "#934A33" : "#C05B3B";

    mpx(bx + 1, by, 22, 17, outline);
    mpx(bx, by + 1, 24, 15, outline);
    mpx(bx + 1, by + 1, 22, 15, bodyMain);
    mpx(bx + 2, by + 1, 20, 1, bodyHi);
    mpx(bx + 1, by + 15, 22, 1, bodyShade);
    mpx(bx + 1, by + 2, 1, 13, bodyShade);
    mpx(bx + 17, by + 2, 4, 1, bodyShine);
    mpx(bx + 20, by + 3, 2, 3, bodyShine);

    const legOffsets = [2, 7, 14, 19];
    const legLen = opts.tucked ? 4 : 6;
    for (let i = 0; i < 4; i++) {
      const lx = bx + legOffsets[i];
      const stepLift = opts.walkPhase
        ? ((i === 0 || i === 2) ? (opts.walkPhase > 0 ? -1 : 0) : (opts.walkPhase < 0 ? -1 : 0))
        : 0;
      const lh = legLen + stepLift;
      const ly = by + 16;
      mpx(lx - 1, ly, 4, lh + 1, outline);
      mpx(lx, ly - 1, 2, lh + 1, i % 2 === 0 ? bodyMain : bodyShade);
    }

    if (opts.leftArm === "down") {
      mpx(bx - 4, by + 7, 4, 4, outline);
      mpx(bx - 4, by + 9, 3, 6, outline);
      mpx(bx - 3, by + 8, 4, 2, bodyMain);
      mpx(bx - 3, by + 10, 2, 4, bodyShade);
    } else if (opts.leftArm === "up") {
      mpx(bx - 4, by + 6, 4, 4, outline);
      mpx(bx - 5, by + 2, 4, 7, outline);
      mpx(bx - 3, by + 7, 4, 2, bodyMain);
      mpx(bx - 4, by + 3, 2, 5, bodyHi);
    } else {
      mpx(bx - 4, by + 7, 4, 5, outline);
      mpx(bx - 3, by + 8, 4, 3, bodyMain);
      mpx(bx - 3, by + 8, 3, 1, bodyHi);
    }

    if (opts.rightArm === "up") {
      mpx(bx + 24, by + 6, 4, 4, outline);
      mpx(bx + 25, by + 2, 4, 7, outline);
      mpx(bx + 23, by + 7, 4, 2, bodyMain);
      mpx(bx + 26, by + 3, 2, 5, bodyHi);
    } else if (opts.rightArm === "reach") {
      mpx(bx + 24, by + 7, 5, 4, outline);
      mpx(bx + 23, by + 8, 5, 2, bodyMain);
    } else {
      mpx(bx + 24, by + 7, 4, 5, outline);
      mpx(bx + 23, by + 8, 4, 3, bodyMain);
      mpx(bx + 24, by + 8, 3, 1, bodyHi);
    }

    const lookX = Math.round(mouseNormX * 1.4);
    const lookY = Math.round(mouseNormY * 1.0);
    const exL = bx + 6 + lookX;
    const exR = bx + 16 + lookX;
    const ey = by + 6 + lookY;

    if (opts.face === "sleep") {
      mpx(bx + 5, by + 8, 4, 1, outline);
      mpx(bx + 15, by + 8, 4, 1, outline);
      mpx(bx + 4, by + 7, 1, 1, outline);
      mpx(bx + 9, by + 7, 1, 1, outline);
      mpx(bx + 14, by + 7, 1, 1, outline);
      mpx(bx + 19, by + 7, 1, 1, outline);
    } else if (opts.face === "happy") {
      for (const ox of [bx + 5, bx + 15]) {
        mpx(ox + 1, by + 6, 2, 1, outline);
        mpx(ox, by + 7, 1, 1, outline);
        mpx(ox + 3, by + 7, 1, 1, outline);
      }
      mpx(bx + 10, by + 11, 4, 1, "#8C3B23");
      mpx(bx + 9, by + 10, 1, 1, "#8C3B23");
      mpx(bx + 14, by + 10, 1, 1, "#8C3B23");
    } else if (opts.face === "fierce") {
      mpx(bx + 5, by + 7, 3, 3, outline);
      mpx(bx + 16, by + 7, 3, 3, outline);
      mpx(bx + 4, by + 4, 2, 1, outline);
      mpx(bx + 6, by + 5, 2, 1, outline);
      mpx(bx + 18, by + 4, 2, 1, outline);
      mpx(bx + 16, by + 5, 2, 1, outline);
    } else if (opts.face === "surprised") {
      mpx(exL, ey, 2, 4, outline);
      mpx(exR, ey, 2, 4, outline);
      mpx(bx + 11, by + 11, 2, 3, outline);
    } else {
      mpx(exL, ey, 2, 4, outline);
      mpx(exR, ey, 2, 4, outline);
      if (opts.smile) {
        mpx(bx + 10, by + 12, 4, 1, "#934027");
        mpx(bx + 9, by + 11, 1, 1, "#934027");
        mpx(bx + 14, by + 11, 1, 1, "#934027");
      }
    }

    if (opts.headphones) {
      mpx(bx + 2, by - 2, 20, 1, "#2A5699");
      mpx(bx + 1, by - 1, 2, 2, "#2A5699");
      mpx(bx + 21, by - 1, 2, 2, "#2A5699");
      mpx(bx - 2, by + 3, 3, 7, "#16243B");
      mpx(bx - 1, by + 4, 2, 5, "#3B78CC");
      mpx(bx - 1, by + 5, 1, 3, "#70C8FF");
      mpx(bx + 23, by + 3, 3, 7, "#16243B");
      mpx(bx + 23, by + 4, 2, 5, "#3B78CC");
      mpx(bx + 24, by + 5, 1, 3, "#70C8FF");
    }

    if (opts.detective) {
      mpx(bx - 2, by - 1, 28, 2, "#171615");
      mpx(bx + 3, by - 6, 18, 5, "#242220");
      mpx(bx + 5, by - 7, 14, 1, "#242220");
      mpx(bx + 3, by - 2, 18, 1, "#9C643B");

      const mx = bx + 27;
      const my = by + 4;
      mpx(mx + 1, my, 5, 1, "#2B4C7E");
      mpx(mx + 1, my + 6, 5, 1, "#2B4C7E");
      mpx(mx, my + 1, 1, 5, "#2B4C7E");
      mpx(mx + 6, my + 1, 1, 5, "#2B4C7E");
      mpx(mx + 1, my + 1, 5, 5, "rgba(130, 215, 255, 0.42)");
      mpx(mx + 2, my + 2, 2, 1, "#FFFFFF");
      mpx(mx + 6, my + 6, 2, 2, "#1A1916");
      mpx(mx + 7, my + 7, 2, 2, "#8C583A");
    }

    if (opts.scroll) {
      const sx = bx + 26;
      const sy = by - 3;
      mpx(sx, sy, 7, 9, "#1B140E");
      mpx(sx + 1, sy + 1, 5, 7, "#F5E2A8");
      mpx(sx, sy + 1, 1, 2, "#D6B872");
      mpx(sx + 6, sy + 6, 1, 2, "#D6B872");
      mpx(sx + 2, sy + 3, 3, 1, "#8A6632");
      mpx(sx + 2, sy + 5, 2, 1, "#8A6632");
    }
  }

  function drawFrame(t) {
    if (!canvasEl || !destCtx) return;
    const st = currentState || "sleeping";
    pw.clearRect(0, 0, 368, 176);

    // 1. Full-Bleed 92x44 Room Background & Floor
    mpx(0, 0, 92, 44, "#121118");
    for (let gx = 6; gx < 88; gx += 12) {
      for (let gy = 10; gy < 35; gy += 9) {
        mpx(gx, gy, 1, 1, "#1D1B27");
      }
    }
    mpx(0, 38, 92, 6, "#1B1821");
    mpx(0, 38, 92, 1, "#2E2733");

    // 2. Floor Data Cable between Firewall Pylon (x=16) and Server Rack (x=74)
    mpx(16, 36, 58, 2, "#25232E");
    const cableActive = st === "active" || st === "waking" || st === "cleaning" || st === "installing" || st === "searching";
    if (cableActive) {
      const pktCol = st === "cleaning" || st === "installing"
        ? "#63C7FF"
        : st === "waking" || st === "searching"
        ? "#FF9E7E"
        : "#72F5A5";
      for (let k = 0; k < 3; k++) {
        const pxPos = 17 + Math.floor((t * 24 + k * 19) % 55);
        mpx(pxPos, 36, 2, 1, pktCol);
      }
    }

    // 3. Left Firewall Shield Pylon & Right 3U Server Rack
    drawFirewallPylon(6, 26, st, t);

    let srvMode = "sleep";
    if (st === "active" || st === "cleaned_ready") srvMode = "active";
    else if (st === "waking" || st === "searching" || st === "cleaning" || st === "installing") srvMode = "waking";
    else if (st === "claude_closed" || st === "ask_clean" || st === "missing_claude") srvMode = "alert";
    else if (st === "need_proxy") srvMode = "err";
    drawPixelServerRack(75, 25, srvMode, t);

    // 4. State-Specific Pixel Clawd Diorama
    if (st === "active") {
      const bounce = Math.sin(t * 5.2) > 0.25 ? -1 : 0;
      const blinkHappy = (t % 4.2) > 3.9;
      mpx(32, 38, 26, 2, "rgba(6,5,5,0.75)");
      drawStandingPixelClawd(33, 15 + bounce, {
        headphones: true,
        leftArm: "down",
        rightArm: "stub",
        face: blinkHappy ? "happy" : "normal",
        smile: true,
      });
      for (let i = 0; i < 3; i++) {
        const prog = (t * 0.9 + i * 0.33) % 1;
        const by = Math.round(29 - prog * 16);
        const bx = 64 + (i % 2) * 4;
        if (prog < 0.85) {
          drawBit(bx, by, (i + Math.floor(t * 2)) % 2, prog > 0.6 ? "rgba(101,184,131,0.45)" : "#65B883");
        }
      }
      const ny = 10 + (Math.floor(t * 3) % 2);
      mpx(25, ny, 3, 1, "#72F5A5");
      mpx(27, ny + 1, 1, 3, "#72F5A5");
      mpx(25, ny + 3, 2, 2, "#72F5A5");

    } else if (st === "cleaned_ready") {
      const bounce = Math.sin(t * 6.0) > 0 ? -1 : 0;
      mpx(32, 38, 26, 2, "rgba(6,5,5,0.75)");
      drawStandingPixelClawd(33, 15 + bounce, {
        leftArm: "down",
        rightArm: "up",
        face: "happy",
      });
      const spY = 10 + (Math.floor(t * 4) % 2);
      mpx(24, spY, 3, 1, "#72F5A5");
      mpx(25, spY - 1, 1, 3, "#72F5A5");
      mpx(63, spY + 1, 3, 1, "#72F5A5");
      mpx(64, spY, 1, 3, "#72F5A5");

    } else if (st === "waking" || st === "searching") {
      const step = Math.sin(t * 9) > 0 ? 1 : -1;
      mpx(31, 38, 26, 2, "rgba(6,5,5,0.75)");
      drawStandingPixelClawd(31, 15, {
        detective: true,
        rightArm: "reach",
        walkPhase: step,
        face: "normal",
      });
      for (let i = 0; i < 4; i++) {
        const prog = (t * 1.4 + i * 0.25) % 1;
        const by = Math.round(33 - prog * 19);
        drawBit(65 + (i % 2) * 3, by, i % 2, "#63C7FF");
      }

    } else if (st === "cleaning") {
      const shiftX = Math.round(Math.sin(t * 10) * 2);
      const step = Math.sin(t * 14) > 0 ? 1 : -1;
      mpx(30 + shiftX, 38, 28, 2, "rgba(6,5,5,0.75)");
      drawStandingPixelClawd(31 + shiftX, 15, {
        face: "fierce",
        walkPhase: step,
        leftArm: "down",
        rightArm: "reach",
      });
      const brX = 57 + shiftX;
      mpx(brX, 18, 2, 13, "#D8D0C5");
      mpx(brX - 2, 31, 6, 2, "#1B120E");
      mpx(brX - 2, 33, 6, 4, "#E5A93C");
      mpx(brX - 1, 35, 1, 2, "#B87D1E");
      mpx(brX + 2, 35, 1, 2, "#B87D1E");

      for (const dir of [-1, 1]) {
        const puff = (t * 2.6 + (dir > 0 ? 0.5 : 0)) % 1;
        const dx = Math.round(43 + dir * (15 + puff * 8));
        const dy = Math.round(35 - puff * 6);
        if (puff < 0.85) {
          mpx(dx, dy, 3, 3, "rgba(180, 172, 158, 0.75)");
          mpx(dx + dir * 2, dy + 1, 2, 2, "rgba(140, 132, 120, 0.55)");
        }
      }
      const spY = 10 + (Math.floor(t * 4) % 3);
      mpx(23, spY, 3, 1, "#72F5A5");
      mpx(24, spY - 1, 1, 3, "#72F5A5");
      mpx(65, spY + 2, 3, 1, "#63C7FF");
      mpx(66, spY + 1, 1, 3, "#63C7FF");

    } else if (st === "ask_clean") {
      const bob = Math.sin(t * 3.2) > 0 ? -1 : 0;
      mpx(31, 38, 26, 2, "rgba(6,5,5,0.75)");
      drawStandingPixelClawd(31, 15 + bob, {
        face: "normal",
        smile: true,
        leftArm: "down",
        rightArm: "reach",
      });
      mpx(58, 18, 2, 13, "#D8D0C5");
      mpx(56, 31, 6, 2, "#1B120E");
      mpx(56, 33, 6, 4, "#E5A93C");

    } else if (st === "installing") {
      const bounce = Math.sin(t * 6.5) > 0 ? -1 : 0;
      mpx(32, 38, 26, 2, "rgba(6,5,5,0.75)");
      drawStandingPixelClawd(32, 15 + bounce, {
        leftArm: "down",
        rightArm: "up",
        face: "normal",
        smile: true,
      });
      const dropY = 11 + Math.floor((t * 10) % 9);
      mpx(64, dropY, 2, 5, "#63C7FF");
      mpx(62, dropY + 4, 6, 1, "#63C7FF");
      mpx(63, dropY + 5, 4, 1, "#63C7FF");
      mpx(64, dropY + 6, 2, 1, "#72F5A5");

    } else if (st === "missing_claude") {
      const bob = Math.sin(t * 3.5) > 0 ? -1 : 0;
      mpx(32, 38, 26, 2, "rgba(6,5,5,0.75)");
      drawStandingPixelClawd(33, 15 + bob, {
        leftArm: "up",
        rightArm: "up",
        face: "surprised",
      });
      const qy = 9 + (Math.floor(t * 3) % 2);
      mpx(62, qy, 4, 1, "#FFC14D");
      mpx(65, qy + 1, 1, 2, "#FFC14D");
      mpx(63, qy + 3, 2, 1, "#FFC14D");
      mpx(63, qy + 4, 1, 1, "#FFC14D");
      mpx(63, qy + 6, 1, 1, "#FFC14D");

    } else if (st === "claude_closed") {
      const bob = Math.sin(t * 3.5) > 0 ? -1 : 0;
      mpx(31, 38, 26, 2, "rgba(6,5,5,0.75)");
      drawStandingPixelClawd(32, 15 + bob, {
        face: "fierce",
        leftArm: "down",
        rightArm: "up",
        scroll: true,
      });

    } else if (st === "need_proxy") {
      mpx(30, 40, 32, 2, "rgba(6,5,5,0.8)");
      mpx(33, 29, 24, 9, "#1B120E");
      mpx(32, 30, 26, 7, "#1B120E");
      mpx(33, 30, 24, 5, "#D97757");
      mpx(33, 35, 24, 2, "#9E492E");
      for (const lx of [35, 40, 46, 51]) {
        mpx(lx, 37, 4, 4, "#1B120E");
        mpx(lx + 1, 36, 2, 4, "#C05B3B");
      }
      for (const ex of [38, 48]) {
        mpx(ex, 31, 1, 1, "#1B120E");
        mpx(ex + 2, 31, 1, 1, "#1B120E");
        mpx(ex + 1, 32, 1, 1, "#1B120E");
        mpx(ex, 33, 1, 1, "#1B120E");
        mpx(ex + 2, 33, 1, 1, "#1B120E");
      }

      const gy = Math.round(7 + Math.sin(t * 2.8) * 1.2);
      for (let row = 0; row < 3; row++) {
        const bitY = gy + 14 + row * 3 - (Math.floor(t * 6) % 3);
        for (let col = 0; col < 3; col++) {
          mpx(40 + col * 4 + (row % 2), bitY, 1, 2, row === 2 ? "rgba(115,215,255,0.35)" : "rgba(115,215,255,0.78)");
        }
      }
      mpx(37, gy, 18, 12, "rgba(190, 238, 255, 0.25)");
      mpx(38, gy - 1, 16, 13, "rgba(225, 248, 255, 0.80)");
      mpx(34, gy + 4, 4, 4, "rgba(225, 248, 255, 0.72)");
      mpx(54, gy + 4, 4, 4, "rgba(225, 248, 255, 0.72)");
      const wave = Math.floor(t * 5) % 2;
      mpx(39 + wave, gy + 12, 2, 3, "rgba(165, 228, 255, 0.65)");
      mpx(45, gy + 12, 3, 4, "rgba(165, 228, 255, 0.65)");
      mpx(50 - wave, gy + 12, 2, 3, "rgba(165, 228, 255, 0.65)");
      mpx(41, gy + 3, 3, 4, "#2B4659");
      mpx(48, gy + 3, 3, 4, "#2B4659");

    } else {
      const breathe = Math.sin(t * 1.8) > 0 ? 1 : 0;
      mpx(32, 38, 26, 2, "rgba(6,5,5,0.75)");
      drawStandingPixelClawd(33, 17 + breathe, {
        dim: true,
        tucked: true,
        face: "sleep",
      });
      for (let i = 0; i < 3; i++) {
        const prog = (t * 0.45 + i * 0.33) % 1;
        const zx = Math.round(58 + prog * 6 + (i % 2) * 2);
        const zy = Math.round(17 - prog * 10);
        const col = prog > 0.7 ? "rgba(155,149,137,0.4)" : "#D97757";
        mpx(zx, zy, 3, 1, col);
        mpx(zx + 1, zy + 1, 1, 1, col);
        mpx(zx, zy + 2, 3, 1, col);
      }
    }

    // 5. Compact 16-Bit Status HUD Badge on Top-Left + Signal Bars on Top-Right
    const meta = HUD_META[st] || HUD_META.sleeping;
    const hudCol = meta.col;
    const hudLabel = currentMeta.hudText || meta.text;
    const textW = measurePixelText(hudLabel);
    const plateW = textW + 17;

    pw.fillStyle = "#09080D";
    pw.fillRect(8, 8, plateW, 13);
    pw.fillStyle = "#2E293E";
    pw.fillRect(8, 6, plateW - 2, 13);
    pw.fillRect(7, 7, plateW, 11);
    pw.fillStyle = "#181622";
    pw.fillRect(8, 7, plateW - 2, 11);

    const ledBlink = st === "sleeping" || st === "active" || (Math.floor(t * 4) % 2 === 0);
    pw.fillStyle = ledBlink ? hudCol : "#38344A";
    pw.fillRect(11, 11, 3, 3);

    drawPixelText1x(hudLabel, 17, 9, hudCol, "#08070C");

    const activeBars = meta.bars < 0 ? (Math.floor(t * 5) % 4) + 1 : meta.bars;
    for (let b = 0; b < 4; b++) {
      const bh = 4 + b * 2;
      pw.fillStyle = b < activeBars ? hudCol : "#282534";
      pw.fillRect(341 + b * 5, 18 - bh, 3, bh);
    }

    destCtx.clearRect(0, 0, canvasEl.width, canvasEl.height);
    destCtx.imageSmoothingEnabled = false;
    destCtx.drawImage(offBuf, 0, 0, canvasEl.width, canvasEl.height);
  }

  function ensureLoopStarted() {
    if (animStarted) return;
    animStarted = true;
    const t0 = performance.now();
    function loop(now) {
      const t = (now - t0) / 1000;
      mouseNormX += (targetMouseX - mouseNormX) * 0.12;
      mouseNormY += (targetMouseY - mouseNormY) * 0.12;
      drawFrame(t);
      requestAnimationFrame(loop);
    }
    requestAnimationFrame(loop);
  }

  function render(stageEl, state, meta = {}) {
    currentState = state || "sleeping";
    currentMeta = meta || {};

    if (!canvasEl || !stageEl.contains(canvasEl)) {
      stageEl.innerHTML = "";
      canvasEl = document.createElement("canvas");
      canvasEl.className = "crt-canvas";
      canvasEl.width = 368;
      canvasEl.height = 176;
      stageEl.appendChild(canvasEl);
      destCtx = canvasEl.getContext("2d");
      destCtx.imageSmoothingEnabled = false;
    }

    ensureLoopStarted();
  }

  return { render };
})();
