# 🎨 Web画面スクリプト（タブ・電源）
# 💡 serverportal.web が連結して配信する。単体では完結しない断片

from __future__ import annotations

INDEX_SCRIPT_POWER = r"""// 📌 タブ切替
document.querySelectorAll("nav.tabs button").forEach(function (btn) {
  btn.addEventListener("click", function () {
    document.querySelectorAll("nav.tabs button").forEach(function (b) {
      b.setAttribute("aria-selected", String(b === btn));
    });
    ["dashboard", "terminal", "files", "docker"].forEach(function (name) {
      document.getElementById("panel-" + name).hidden =
        name !== btn.dataset.tab;
    });
    if (btn.dataset.tab === "files") loadFiles();
    if (btn.dataset.tab === "docker") loadDocker();
    if (btn.dataset.tab === "terminal") focusTerminal();
    history.replaceState(null, "", "#" + btn.dataset.tab);
  });
});
if (["terminal", "files", "docker"].indexOf(
    location.hash.slice(1)) >= 0) {
  const initial = document.querySelector(
    'nav.tabs button[data-tab="' + location.hash.slice(1) + '"]');
  if (initial) initial.click();
}
function renderFeatures() {
  if (featuresRendered) return;
  featuresRendered = true;
  if (!features.terminal.enabled) {
    document.getElementById("terminal-body").innerHTML =
      disabledHtml("ターミナル", "terminal");
  } else { initTerminal(); }
  if (!features.files.enabled) {
    document.getElementById("files-body").innerHTML =
      disabledHtml("ファイルマネージャー", "files");
  } else { initFiles(); }
  if (!features.docker.enabled) {
    document.getElementById("docker-body").innerHTML =
      disabledHtml("コンテナ（Docker）", "docker");
  } else { initDocker(); }
  if (location.hash === "#files") loadFiles();
  if (location.hash === "#docker") loadDocker();
}
// 🤖 電源コマンド
let powerRendered = false;
let powerStatus = null;
let powerPending = null;
function powerActionLabel(action) {
  return action === "shutdown" ? "シャットダウン" : "再起動";
}
function powerDelayLabel(minutes) {
  return minutes === 0 ? "即時" : minutes + " 分後";
}
function renderPower(status) {
  const box = document.getElementById("power-body");
  if (!features.power || !features.power.enabled) {
    powerRendered = false;
    box.innerHTML = '<div class="empty"><p><strong>' +
      "電源コマンドは無効です。</strong></p>" +
      "<p>設定ファイルに <code>[power] enabled = true</code> " +
      "を追加して Portal を再起動すると使えます" +
      "（パスワード設定必須。シャットダウンは " +
      "<code>allow_shutdown = true</code> が別途必要です）。</p></div>";
    return;
  }
  if (status) powerStatus = status;
  if (!powerRendered) {
    powerRendered = true;
    const cfg = features.power;
    const delays = [0, 1, 5, 10, 30, 60];
    if (delays.indexOf(cfg.default_delay_minutes) < 0) {
      delays.push(cfg.default_delay_minutes);
      delays.sort(function (a, b) { return a - b; });
    }
    let options = delays.map(function (d) {
      return '<option value="' + d + '"' +
        (d === cfg.default_delay_minutes ? " selected" : "") + ">" +
        powerDelayLabel(d) + "</option>";
    }).join("");
    options += '<option value="custom">指定（分）</option>';
    box.innerHTML =
      '<div class="power-status" id="power-status" role="status">' +
      "予約状態を確認中…</div>" +
      '<div class="power-controls">' +
      '<label>遅延<select id="power-delay">' + options +
      "</select></label>" +
      '<label id="power-custom-wrap" hidden>指定（分）' +
      '<input type="number" id="power-custom" min="0" max="' +
      esc(cfg.max_delay_minutes) + '" value="' +
      esc(cfg.default_delay_minutes) + '"></label>' +
      '<label class="grow">理由（任意、壁通知に表示）' +
      '<input type="text" id="power-reason" maxlength="200" ' +
      'placeholder="例: カーネル更新のため"></label>' +
      '<button type="button" class="danger" id="power-reboot">' +
      "再起動を予約</button>" +
      '<button type="button" class="danger-solid" id="power-shutdown"' +
      (cfg.allow_shutdown ? "" : " disabled") + ">シャットダウンを予約</button>" +
      '<button type="button" class="sub" id="power-cancel" disabled>' +
      "予約をキャンセル</button></div>" +
      '<p class="muted" style="margin:.7rem 0 0">' +
      "実行前に確認モーダルでホスト名の入力が必要です。" +
      (cfg.allow_shutdown ? "" :
        "シャットダウンは無効です（allow_shutdown が必要）。") +
      "サスペンド／ハイバネートはありません。</p>";
    document.getElementById("power-delay")
      .addEventListener("change", function () {
        document.getElementById("power-custom-wrap").hidden =
          this.value !== "custom";
      });
    document.getElementById("power-reboot")
      .addEventListener("click", function () {
        openPowerModal("reboot");
      });
    document.getElementById("power-shutdown")
      .addEventListener("click", function () {
        openPowerModal("shutdown");
      });
    document.getElementById("power-cancel")
      .addEventListener("click", cancelPower);
  }
  const statusBox = document.getElementById("power-status");
  const cancelBtn = document.getElementById("power-cancel");
  const rebootBtn = document.getElementById("power-reboot");
  const shutdownBtn = document.getElementById("power-shutdown");
  const st = powerStatus;
  if (!st) {
    statusBox.className = "power-status unknown";
    statusBox.textContent = "予約状態を取得できませんでした。";
    cancelBtn.disabled = true;
    return;
  }
  if (st.scheduled) {
    const at = new Date(st.at);
    const remain = Math.max(0,
      Math.round((at.getTime() - Date.now()) / 60000));
    statusBox.className = "power-status scheduled";
    statusBox.textContent = powerActionLabel(st.action) + "が " +
      at.toLocaleString() + "（約 " + remain + " 分後）に予約されています" +
      (st.message ? "。理由: " + st.message : "") +
      "。変更する場合は先にキャンセルしてください。";
    cancelBtn.disabled = false;
    rebootBtn.disabled = true;
    shutdownBtn.disabled = true;
  } else if (!st.known) {
    statusBox.className = "power-status unknown";
    statusBox.textContent =
      "予約状態は不明です（予約ファイルを読み取れませんでした）。";
    cancelBtn.disabled = false;
    rebootBtn.disabled = false;
    shutdownBtn.disabled = !features.power.allow_shutdown;
  } else {
    statusBox.className = "power-status";
    statusBox.textContent = "電源操作の予約はありません。";
    cancelBtn.disabled = true;
    rebootBtn.disabled = false;
    shutdownBtn.disabled = !features.power.allow_shutdown;
  }
  if (st.command_present === false) {
    statusBox.className = "power-status unknown";
    statusBox.textContent += " shutdown コマンドが見つかりません。";
    rebootBtn.disabled = true;
    shutdownBtn.disabled = true;
  }
}
function powerDelayMinutes() {
  const select = document.getElementById("power-delay");
  if (select.value === "custom") {
    return Number(document.getElementById("power-custom").value);
  }
  return Number(select.value);
}
function openPowerModal(action) {
  const delay = powerDelayMinutes();
  const max = features.power.max_delay_minutes;
  if (!Number.isInteger(delay) || delay < 0 || delay > max) {
    alert("遅延は 0〜" + max + " 分の整数にしてください。");
    return;
  }
  const reason = document.getElementById("power-reason").value.trim();
  const hostname = (powerStatus && powerStatus.hostname) || "";
  powerPending = {action: action, delay: delay, reason: reason,
    hostname: hostname};
  document.getElementById("power-modal-title").textContent =
    powerActionLabel(action) + "の確認";
  document.getElementById("power-modal-desc").textContent =
    hostname + " を" + powerDelayLabel(delay) + "に" +
    powerActionLabel(action) + "します。" +
    (action === "shutdown"
      ? "シャットダウン後は手元から起動できない場合があります。" : "") +
    "実行中の作業や接続は切断されます。";
  document.getElementById("power-modal-host").textContent = hostname;
  document.getElementById("power-modal-action").textContent =
    powerActionLabel(action);
  document.getElementById("power-modal-delay").textContent =
    powerDelayLabel(delay);
  document.getElementById("power-modal-reason").textContent =
    reason || "（なし）";
  const input = document.getElementById("power-modal-input");
  input.value = "";
  input.placeholder = hostname;
  document.getElementById("power-modal-execute").disabled = true;
  document.getElementById("power-modal").hidden = false;
  input.focus();
}
function closePowerModal() {
  document.getElementById("power-modal").hidden = true;
  powerPending = null;
}
async function executePower(replace) {
  if (!powerPending) return;
  const pending = powerPending;
  try {
    await apiJson("/api/v1/power/" + pending.action, {
      delay_minutes: pending.delay,
      message: pending.reason,
      confirm_hostname: document
        .getElementById("power-modal-input").value.trim(),
      replace: Boolean(replace)
    });
    closePowerModal();
    alert(pending.hostname + " の" + powerActionLabel(pending.action) +
      "を" + powerDelayLabel(pending.delay) + "に予約しました。");
    refresh();
  } catch (e) {
    if (!replace && /すでに電源操作が予約/.test(e.message) &&
        confirm(e.message + "\n既存の予約を置き換えますか？")) {
      executePower(true);
      return;
    }
    alert("実行できません: " + e.message);
  }
}
async function cancelPower() {
  const hostname = (powerStatus && powerStatus.hostname) || "";
  if (!confirm(hostname + " の電源予約をキャンセルしますか？")) return;
  try {
    await apiJson("/api/v1/power/cancel", {
      confirm: true,
      message: document.getElementById("power-reason").value.trim()
    });
    alert("電源予約をキャンセルしました。");
    refresh();
  } catch (e) { alert("キャンセルできません: " + e.message); }
}
document.getElementById("power-modal-input")
  .addEventListener("input", function () {
    document.getElementById("power-modal-execute").disabled =
      !powerPending || this.value.trim() !== powerPending.hostname;
  });
document.getElementById("power-modal-cancel")
  .addEventListener("click", closePowerModal);
document.getElementById("power-modal-execute")
  .addEventListener("click", function () { executePower(false); });
document.getElementById("power-modal")
  .addEventListener("click", function (e) {
    if (e.target === this) closePowerModal();
  });
document.addEventListener("keydown", function (e) {
  if (e.key === "Escape" &&
      !document.getElementById("power-modal").hidden) {
    closePowerModal();
  }
});
"""
