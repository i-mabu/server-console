# 🎨 Web画面スクリプト（ターミナル）
# 💡 serverportal.web が連結して配信する。単体では完結しない断片

from __future__ import annotations

INDEX_SCRIPT_TERMINAL = r"""// 📌 ターミナル
let termId = null, termSince = 0, termTimer = null, termPolling = false;
let termLines = [[]], termRow = 0, termCol = 0, termStyle = "";
let termRows = 24, termCols = 80, termPending = "";
let termSaved = {row: 0, col: 0, style: ""};
const ANSI_COLORS = ["#484f58", "#ff7b72", "#3fb950", "#d29922",
  "#58a6ff", "#bc8cff", "#39c5cf", "#e6edf3"];
function focusTerminal() {
  const el = document.getElementById("term-screen");
  if (el) el.focus();
}
function initTerminal() {
  document.getElementById("terminal-body").innerHTML =
    '<div class="row toolbar"><button type="button" id="term-start">セッション開始</button>' +
    '<button type="button" class="sub" id="term-close" disabled>終了</button>' +
    '<button type="button" class="sub" data-ctrl="\u0003">Ctrl-C</button>' +
    '<button type="button" class="sub" data-ctrl="\u0004">Ctrl-D</button>' +
    '<button type="button" class="sub" data-ctrl="\u001a">Ctrl-Z</button>' +
    '<span class="muted" id="term-status">未接続。開始後に画面をクリックして入力できます。</span></div>' +
    '<div class="term" id="term-screen" tabindex="0" role="textbox" aria-label="ターミナル画面"></div>' +
    '<div class="row term-input"><input type="text" id="term-line" placeholder="モバイル用: コマンドを入力して送信" aria-label="コマンド入力" style="flex:1">' +
    '<button type="button" id="term-send">送信</button></div>';
  document.getElementById("term-start").addEventListener("click", startTerminal);
  document.getElementById("term-close").addEventListener("click", closeTerminal);
  document.querySelectorAll("[data-ctrl]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      sendTerminal(btn.dataset.ctrl);
    });
  });
  const screen = document.getElementById("term-screen");
  screen.addEventListener("keydown", termKeydown);
  screen.addEventListener("paste", function (e) {
    e.preventDefault();
    sendTerminal((e.clipboardData || window.clipboardData)
      .getData("text"));
  });
  document.getElementById("term-send").addEventListener("click", function () {
    const input = document.getElementById("term-line");
    sendTerminal(input.value + "\r");
    input.value = "";
    focusTerminal();
  });
  window.addEventListener("resize", function () {
    if (termId) resizeTerminal();
  });
}
function termSize() {
  const el = document.getElementById("term-screen");
  const cols = Math.max(40, Math.min(240,
    Math.floor((el.clientWidth - 20) / 7.2)));
  const rows = Math.max(10, Math.min(80,
    Math.floor((el.clientHeight - 20) / 16)));
  return {cols: cols, rows: rows};
}
async function startTerminal() {
  try {
    const size = termSize();
    const data = await apiJson("/api/v1/terminal/sessions", size);
    termId = data.id; termSince = 0;
    termLines = [[]]; termRow = 0; termCol = 0; termStyle = "";
    termRows = size.rows; termCols = size.cols; termPending = "";
    termSaved = {row: 0, col: 0, style: ""};
    document.getElementById("term-close").disabled = false;
    document.getElementById("term-start").disabled = true;
    document.getElementById("term-status").textContent = "接続中";
    pollTerminal();
    termTimer = setInterval(pollTerminal, 300);
    focusTerminal();
  } catch (e) { alert("開始できません: " + e.message); }
}
async function closeTerminal() {
  if (!termId) return;
  const id = termId;
  stopTerminalPolling();
  try { await apiJson("/api/v1/terminal/sessions/" + id + "/close", {}); }
  catch (e) { /* 💡 終了済みでも画面は閉じる */ }
  termStatus("終了しました");
}
function stopTerminalPolling() {
  if (termTimer) clearInterval(termTimer);
  termTimer = null; termId = null;
  const close = document.getElementById("term-close");
  const start = document.getElementById("term-start");
  if (close) close.disabled = true;
  if (start) start.disabled = false;
}
function termStatus(text) {
  const el = document.getElementById("term-status");
  if (el) el.textContent = text;
}
async function pollTerminal() {
  if (!termId || termPolling) return;
  termPolling = true;
  try {
    const data = await api("/api/v1/terminal/sessions/" + termId +
      "/output?since=" + termSince);
    termSince = data.next;
    if (data.data_b64) {
      const raw = atob(data.data_b64);
      const bytesArr = new Uint8Array(raw.length);
      for (let i = 0; i < raw.length; i += 1) {
        bytesArr[i] = raw.charCodeAt(i);
      }
      termFeed(new TextDecoder("utf-8").decode(bytesArr));
    }
    if (!data.alive) {
      stopTerminalPolling();
      termStatus("セッション終了（終了コード " +
        (data.exit_code == null ? "?" : data.exit_code) + "）");
    }
  } catch (e) {
    stopTerminalPolling();
    termStatus("切断されました");
  } finally {
    termPolling = false;
  }
}
async function sendTerminal(text) {
  if (!termId || !text) return;
  try {
    await apiJson("/api/v1/terminal/sessions/" + termId + "/input",
      {data: text});
    pollTerminal();
  } catch (e) { termStatus("送信失敗: " + e.message); }
}
async function resizeTerminal() {
  if (!termId) return;
  const size = termSize();
  termRows = size.rows; termCols = size.cols;
  try {
    await apiJson("/api/v1/terminal/sessions/" + termId + "/resize",
      size);
  } catch (e) { /* 💡 次回ポーリングで切断検知 */ }
}
function termKeydown(e) {
  if (!termId) return;
  const keys = {Enter: "\r", Backspace: "\u007f", Tab: "\t",
    Escape: "\u001b", ArrowUp: "\u001b[A", ArrowDown: "\u001b[B",
    ArrowRight: "\u001b[C", ArrowLeft: "\u001b[D",
    Home: "\u001b[H", End: "\u001b[F", Delete: "\u001b[3~",
    PageUp: "\u001b[5~", PageDown: "\u001b[6~"};
  if (keys[e.key]) {
    e.preventDefault(); sendTerminal(keys[e.key]); return;
  }
  if (e.ctrlKey && e.key.length === 1) {
    e.preventDefault();
    sendTerminal(String.fromCharCode(
      e.key.toUpperCase().charCodeAt(0) - 64));
    return;
  }
  if (e.altKey && e.key.length === 1) {
    e.preventDefault(); sendTerminal("\u001b" + e.key); return;
  }
  if (e.key.length === 1 && !e.metaKey) {
    e.preventDefault(); sendTerminal(e.key);
  }
}
// 📌 文字幅（全角・結合文字の近似）
function termCharWidth(ch) {
  const cp = ch.codePointAt(0);
  if (cp === 0x200d || (cp >= 0x300 && cp <= 0x36f) ||
      (cp >= 0xfe00 && cp <= 0xfe0f)) return 0;
  if ((cp >= 0x1100 && cp <= 0x115f) ||
      (cp >= 0x2e80 && cp <= 0xa4cf) ||
      (cp >= 0xac00 && cp <= 0xd7a3) ||
      (cp >= 0xf900 && cp <= 0xfaff) ||
      (cp >= 0xfe30 && cp <= 0xfe4f) ||
      (cp >= 0xff00 && cp <= 0xff60) ||
      (cp >= 0xffe0 && cp <= 0xffe6) ||
      (cp >= 0x1f300 && cp <= 0x1f64f) ||
      (cp >= 0x20000 && cp <= 0x3fffd)) return 2;
  return 1;
}
function termPutChar(ch) {
  const width = termCharWidth(ch);
  if (width === 0) {
    // 📌 結合文字は直前のセルへ付ける
    const line = termLines[termRow];
    if (line && termCol > 0 && line[termCol - 1]) {
      line[termCol - 1].ch += ch;
    }
    return;
  }
  if (termCol + width > termCols) { termRow += 1; termCol = 0; }
  while (termLines.length <= termRow) termLines.push([]);
  const line = termLines[termRow];
  while (line.length < termCol) line.push({ch: " ", style: ""});
  line[termCol] = {ch: ch, style: termStyle};
  if (width === 2) line[termCol + 1] = {ch: "", style: termStyle};
  termCol += width;
}
function termSgr(params) {
  const codes = params === "" ? [0] : params.split(";").map(Number);
  let style = termStyle;
  codes.forEach(function (code) {
    if (code === 0) style = "";
    else if (code === 1) style += "font-weight:700;";
    else if (code === 2) style += "opacity:.65;";
    else if (code === 4) style += "text-decoration:underline;";
    else if (code >= 30 && code <= 37) {
      style += "color:" + ANSI_COLORS[code - 30] + ";";
    } else if (code >= 90 && code <= 97) {
      style += "color:" + ANSI_COLORS[code - 90] + ";";
    } else if (code >= 40 && code <= 47) {
      style += "background:" + ANSI_COLORS[code - 40] + ";";
    } else if (code >= 100 && code <= 107) {
      style += "background:" + ANSI_COLORS[code - 100] + ";";
    }
  });
  termStyle = style;
}
// 🚃 カーソル位置報告（DSR応答）
function termCursorReport(privateMode) {
  const top = Math.max(0, termLines.length - termRows);
  const row = Math.max(1, Math.min(termRows, termRow - top + 1));
  const col = Math.max(1, Math.min(termCols, termCol + 1));
  return "\u001b[" + (privateMode ? "?" : "") + row + ";" + col +
    (privateMode ? ";1" : "") + "R";
}
// 📌 CSI問い合わせへの応答
function termCsiReply(prefix, params, intermediate, cmd) {
  const nums = params.split(";")
    .map(function (v) { return parseInt(v, 10) || 0; });
  const n = nums[0] || 0;
  if (cmd === "n" && intermediate === "") {
    if (prefix === "" && n === 5) return "\u001b[0n";
    if (prefix === "" && n === 6) return termCursorReport(false);
    if (prefix === "?" && n === 6) return termCursorReport(true);
    if (prefix === "?" && n === 15) return "\u001b[?13n";
    if (prefix === "?" && n === 25) return "\u001b[?20n";
    if (prefix === "?" && n === 26) return "\u001b[?27;1;0;0n";
    return "";
  }
  if (cmd === "c" && intermediate === "") {
    if (prefix === "") return "\u001b[?62;22c";
    if (prefix === ">") return "\u001b[>0;0;0c";
    if (prefix === "=") return "\u001bP!|00000000\u001b\\";
    return "";
  }
  if (cmd === "q" && prefix === ">" && intermediate === "") {
    return "\u001bP>|ServerPortal\u001b\\";
  }
  if (cmd === "u" && prefix === "?" && intermediate === "") {
    return "\u001b[?0u";
  }
  if (cmd === "p" && intermediate === "$") {
    // 📌 DECRQM: 未対応モードとして応答
    return "\u001b[" + prefix + n + ";0$y";
  }
  if (cmd === "t" && prefix === "" && intermediate === "") {
    if (n === 11) return "\u001b[1t";
    if (n === 13) return "\u001b[3;0;0t";
    if (n === 14) {
      return "\u001b[4;" + (termRows * 16) + ";" +
        (termCols * 7) + "t";
    }
    if (n === 15) {
      return "\u001b[5;" + (termRows * 16) + ";" +
        (termCols * 7) + "t";
    }
    if (n === 18 || n === 19) {
      return "\u001b[8;" + termRows + ";" + termCols + "t";
    }
    if (n === 20) return "\u001b]LServerPortal\u0007";
    if (n === 21) return "\u001b]lServerPortal\u0007";
  }
  return "";
}
// 📌 OSC問い合わせへの応答
function termOscReply(body, terminator) {
  const parts = body.split(";");
  const code = parts[0];
  const query = parts[parts.length - 1] === "?";
  if (!query) return "";
  const colors = {"10": "rgb:e6e6/eded/f3f3",
    "11": "rgb:0d0d/1111/1717", "12": "rgb:e6e6/eded/f3f3"};
  if (colors[code]) {
    return "\u001b]" + code + ";" + colors[code] + terminator;
  }
  if (code === "4" && parts.length >= 3) {
    return "\u001b]4;" + parts[1] + ";rgb:e6e6/eded/f3f3" +
      terminator;
  }
  if (code === "52") {
    // 📌 クリップボード内容は返さない（空で応答）
    return "\u001b]52;" + (parts[1] || "c") + ";" + terminator;
  }
  return "";
}
// 📌 DCS問い合わせへの応答
function termDcsReply(body) {
  if (body.indexOf("+q") === 0) return "\u001bP0+r\u001b\\";
  if (body.indexOf("$q") === 0) return "\u001bP0$r\u001b\\";
  return "";
}
// 🎨 CSIの画面操作
function termCsiApply(prefix, params, intermediate, cmd) {
  const nums = params.split(";")
    .map(function (v) { return parseInt(v, 10) || 0; });
  const n = nums[0] || 0;
  const count = n || 1;
  if (cmd === "m" && prefix === "") termSgr(params);
  else if (cmd === "H" || cmd === "f") {
    termRow = Math.max(0, (nums[0] || 1) - 1);
    termCol = Math.max(0, (nums[1] || 1) - 1);
  } else if (cmd === "A") termRow = Math.max(0, termRow - count);
  else if (cmd === "B" || cmd === "e") termRow += count;
  else if (cmd === "C" || cmd === "a") {
    termCol = Math.min(termCols - 1, termCol + count);
  } else if (cmd === "D") termCol = Math.max(0, termCol - count);
  else if (cmd === "E") { termRow += count; termCol = 0; }
  else if (cmd === "F") {
    termRow = Math.max(0, termRow - count); termCol = 0;
  } else if (cmd === "G" || cmd === "`") {
    termCol = Math.max(0, (n || 1) - 1);
  } else if (cmd === "d") termRow = Math.max(0, (n || 1) - 1);
  else if (cmd === "J") {
    if (n >= 2) { termLines = [[]]; termRow = 0; termCol = 0; }
    else if (n === 1) {
      for (let r = 0; r < termRow; r += 1) termLines[r] = [];
      if (termLines[termRow]) {
        for (let c = 0; c <= termCol; c += 1) {
          termLines[termRow][c] = {ch: " ", style: ""};
        }
      }
    } else if (termLines[termRow]) {
      termLines.length = termRow + 1;
      termLines[termRow].length = termCol;
    }
  } else if (cmd === "K" && termLines[termRow]) {
    if (n === 0) termLines[termRow].length = termCol;
    else if (n === 1) {
      for (let c = 0; c <= termCol; c += 1) {
        termLines[termRow][c] = {ch: " ", style: ""};
      }
    } else if (n === 2) termLines[termRow] = [];
  } else if (cmd === "X" && termLines[termRow]) {
    for (let c = termCol; c < termCol + count; c += 1) {
      if (termLines[termRow][c]) {
        termLines[termRow][c] = {ch: " ", style: ""};
      }
    }
  } else if (cmd === "P" && termLines[termRow]) {
    termLines[termRow].splice(termCol, count);
  } else if (cmd === "@" && termLines[termRow]) {
    for (let c = 0; c < count; c += 1) {
      termLines[termRow].splice(termCol, 0, {ch: " ", style: ""});
    }
  } else if (cmd === "L") {
    for (let r = 0; r < count; r += 1) {
      termLines.splice(termRow, 0, []);
    }
  } else if (cmd === "M") termLines.splice(termRow, count);
  else if (cmd === "S") {
    termLines.splice(0, Math.min(count, termLines.length - 1));
    termRow = Math.max(0, termRow - count);
  } else if (cmd === "s" && prefix === "") {
    termSaved = {row: termRow, col: termCol, style: termStyle};
  } else if (cmd === "u" && prefix === "") {
    termRow = termSaved.row; termCol = termSaved.col;
    termStyle = termSaved.style;
  }
}
// 📌 出力の解釈と問い合わせ応答
function termFeed(text) {
  text = termPending + text;
  termPending = "";
  let replies = "";
  let i = 0;
  while (i < text.length) {
    const ch = text[i];
    if (ch === "\u001b") {
      const rest = text.slice(i);
      if (rest.length === 1) { termPending = rest; break; }
      const kind = rest[1];
      if (kind === "[") {
        const m = rest.match(
          /^\u001b\[([0-9:;<=>?]*)([ -/]*)([@-~])/);
        if (!m) {
          if (/^\u001b\[[0-9:;<=>?]*[ -/]*$/.test(rest)) {
            termPending = rest; break;
          }
          i += 2; continue;
        }
        const raw = m[1];
        const prefixMatch = raw.match(/^[<=>?]/);
        const prefix = prefixMatch ? prefixMatch[0] : "";
        const params = prefix ? raw.slice(1) : raw;
        replies += termCsiReply(prefix, params, m[2], m[3]);
        termCsiApply(prefix, params, m[2], m[3]);
        i += m[0].length; continue;
      }
      if (kind === "]" || kind === "P" || kind === "X" ||
          kind === "^" || kind === "_") {
        const isOsc = kind === "]";
        let end = -1, termLen = 0, terminator = "\u0007";
        for (let j = 2; j < rest.length; j += 1) {
          if (isOsc && rest[j] === "\u0007") {
            end = j; termLen = 1; terminator = "\u0007"; break;
          }
          if (rest[j] === "\u001b" && rest[j + 1] === "\\") {
            end = j; termLen = 2; terminator = "\u001b\\"; break;
          }
        }
        if (end < 0) {
          if (rest.length <= 65536) { termPending = rest; break; }
          i = text.length; break;
        }
        const body = rest.slice(2, end);
        if (isOsc) replies += termOscReply(body, terminator);
        else if (kind === "P") replies += termDcsReply(body);
        i += end + termLen; continue;
      }
      if ("()*+#%".indexOf(kind) >= 0) {
        if (rest.length < 3) { termPending = rest; break; }
        i += 3; continue;
      }
      if (kind === "7") {
        termSaved = {row: termRow, col: termCol, style: termStyle};
      } else if (kind === "8") {
        termRow = termSaved.row; termCol = termSaved.col;
        termStyle = termSaved.style;
      } else if (kind === "D") termRow += 1;
      else if (kind === "E") { termRow += 1; termCol = 0; }
      else if (kind === "M") termRow = Math.max(0, termRow - 1);
      else if (kind === "c") {
        termLines = [[]]; termRow = 0; termCol = 0; termStyle = "";
      } else if (kind === "Z") replies += "\u001b[?62;22c";
      i += 2; continue;
    }
    if (ch === "\n") { termRow += 1; termCol = 0; }
    else if (ch === "\r") termCol = 0;
    else if (ch === "\u0008") termCol = Math.max(0, termCol - 1);
    else if (ch === "\t") {
      termCol = Math.min(termCols - 1, termCol + 8 - (termCol % 8));
    } else if (ch >= " ") {
      // 📌 サロゲートペアは1文字として扱う
      const cp = text.codePointAt(i);
      const full = String.fromCodePoint(cp);
      termPutChar(full);
      i += full.length - 1;
    }
    i += 1;
  }
  if (termLines.length > 2000) {
    const drop = termLines.length - 2000;
    termLines.splice(0, drop);
    termRow = Math.max(0, termRow - drop);
    termSaved.row = Math.max(0, termSaved.row - drop);
  }
  renderTerminal();
  if (replies) sendTerminal(replies);
  return replies;
}
function renderTerminal() {
  const el = document.getElementById("term-screen");
  if (!el) return;
  el.innerHTML = termLines.map(function (line) {
    let html = "", current = null;
    line.forEach(function (cell) {
      if (cell.style !== current) {
        if (current) html += "</span>";
        if (cell.style) {
          html += '<span style="' + esc(cell.style) + '">';
        }
        current = cell.style;
      }
      html += esc(cell.ch);
    });
    if (current) html += "</span>";
    return html;
  }).join("\n");
  el.scrollTop = el.scrollHeight;
}
"""
