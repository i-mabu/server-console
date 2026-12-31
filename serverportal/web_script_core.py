# 🎨 Web画面スクリプト（共通・概要・メトリクス）
# 💡 serverportal.web が連結して配信する。単体では完結しない断片

from __future__ import annotations

INDEX_SCRIPT_CORE = r"""<script>
"use strict";
let csrfToken = "";
let allowActions = false;
let lastSamples = [];
// 📌 テーマ（自動 / ライト / ダーク）
function currentTheme() {
  try {
    return localStorage.getItem("serverportal-theme") || "auto";
  } catch (e) { return "auto"; }
}
function applyTheme(theme) {
  if (theme === "dark" || theme === "light") {
    document.documentElement.dataset.theme = theme;
  } else {
    delete document.documentElement.dataset.theme;
  }
  try {
    if (theme === "auto") {
      localStorage.removeItem("serverportal-theme");
    } else {
      localStorage.setItem("serverportal-theme", theme);
    }
  } catch (e) { /* 💡 保存できなくても表示は切り替える */ }
  const labels = {auto: "テーマ: 自動", light: "テーマ: ライト",
    dark: "テーマ: ダーク"};
  document.getElementById("theme-toggle").textContent =
    labels[theme] || labels.auto;
  drawChart(lastSamples);
}
document.getElementById("theme-toggle")
  .addEventListener("click", function () {
    const order = ["auto", "dark", "light"];
    const next = order[(order.indexOf(currentTheme()) + 1) % 3];
    applyTheme(next);
  });
applyTheme(currentTheme());
function esc(value) {
  return String(value == null ? "" : value)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}
function pct(value) {
  return value == null ? "—" : Number(value).toFixed(1) + "%";
}
function bytes(value) {
  if (value == null) return "—";
  const units = ["B", "KiB", "MiB", "GiB", "TiB"];
  let n = Number(value), i = 0;
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i += 1; }
  return n.toFixed(1) + " " + units[i];
}
function uptimeText(seconds) {
  if (seconds == null) return "—";
  const d = Math.floor(seconds / 86400);
  const h = Math.floor(seconds % 86400 / 3600);
  const m = Math.floor(seconds % 3600 / 60);
  return d + "日 " + h + "時間 " + m + "分";
}
async function api(path, options) {
  const res = await fetch(path, options || {});
  if (res.status === 401) { location.href = "/login"; throw new Error("unauthorized"); }
  if (!res.ok) throw new Error("HTTP " + res.status);
  return res.json();
}
function metricLevel(percent, warnAt, ngAt) {
  if (percent == null) return "level-none";
  if (percent >= (ngAt || 90)) return "level-ng";
  if (percent >= (warnAt || 75)) return "level-warn";
  return "";
}
function metricCard(label, value, sub, percent, small, warnAt, ngAt) {
  const width = percent == null ? 0 : Math.max(0, Math.min(100, percent));
  const level = metricLevel(percent, warnAt, ngAt);
  return '<div class="card metric ' + level + '"><div class="label">' +
    esc(label) + '</div><div class="value' + (small ? " small" : "") +
    '">' + esc(value) + '</div><div class="sub">' +
    esc(sub || "") + '</div><div class="bar" role="progressbar" ' +
    'aria-label="' + esc(label) + '" aria-valuemin="0" ' +
    'aria-valuemax="100" aria-valuenow="' + Math.round(width) +
    '"><i style="width:' + width + '%"></i></div></div>';
}
function networkCard(network) {
  const ifaces = (network || []).filter(function (n) {
    return n.name !== "lo";
  });
  const primary = ifaces.filter(function (n) { return !n.virtual; });
  const virtual = ifaces.filter(function (n) { return n.virtual; });
  const shown = (primary.length ? primary : virtual).slice(0, 3);
  const rest = ifaces.filter(function (n) {
    return shown.indexOf(n) < 0;
  });
  let sub = shown.length
    ? "<div>受信 " + bytes(shown[0].rx_bytes) + " / 送信 " +
      bytes(shown[0].tx_bytes) + "</div>" : "";
  sub += shown.slice(1).map(function (n) {
    return '<div class="net-row"><span class="ifname">' + esc(n.name) +
      "</span><span>受信 " + bytes(n.rx_bytes) + " / 送信 " +
      bytes(n.tx_bytes) + "</span></div>";
  }).join("");
  if (rest.length) {
    const rx = rest.reduce(function (a, n) { return a + n.rx_bytes; }, 0);
    const tx = rest.reduce(function (a, n) { return a + n.tx_bytes; }, 0);
    sub += '<details class="net"><summary>その他 ' + rest.length +
      " IF（仮想含む）受信 " + bytes(rx) + " / 送信 " + bytes(tx) +
      "</summary>" + rest.map(function (n) {
        return '<div class="net-row"><span class="ifname">' +
          esc(n.name) + "</span><span>受信 " + bytes(n.rx_bytes) +
          " / 送信 " + bytes(n.tx_bytes) + "</span></div>";
      }).join("") + "</details>";
  }
  return '<div class="card metric wide level-none"><div class="label">' +
    'ネットワーク（累計）</div><div class="value small">' +
    esc(shown.length ? shown[0].name : "—") +
    '</div><div class="sub">' + (sub || "累計") + "</div></div>";
}
function overviewItem(label, valueHtml) {
  return '<div class="row-item"><dt>' + esc(label) + "</dt><dd>" +
    valueHtml + "</dd></div>";
}
function featureChip(label, enabled) {
  return '<span class="badge ' + (enabled ? "ok" : "plain") + '">' +
    esc(label) + (enabled ? " 有効" : " 無効") + "</span>";
}
function renderOverview(o) {
  const box = document.getElementById("overview");
  if (!o) {
    box.innerHTML = '<p class="empty">概要を取得できませんでした。</p>';
    return;
  }
  const os = o.os || {};
  const osName = os.pretty_name || os.name || "不明";
  const cpu = o.cpu || {};
  const disk = o.disk || {};
  const boot = o.boot_time
    ? new Date(o.boot_time * 1000).toLocaleString([], {
        month: "numeric", day: "numeric",
        hour: "2-digit", minute: "2-digit"}) : "—";
  const nowText = o.now
    ? new Date(o.now).toLocaleString([], {
        month: "numeric", day: "numeric",
        hour: "2-digit", minute: "2-digit", second: "2-digit"})
    : "—";
  const virt = o.virtualization == null ? "不明" :
    (o.virtualization === "none" ? "物理（仮想化なし）"
      : o.virtualization);
  let system = "";
  system += overviewItem("ホスト名", esc(o.hostname || "—"));
  system += overviewItem("OS", esc(osName));
  system += overviewItem("カーネル",
    '<span class="mono">' + esc(o.kernel || "—") + "</span>");
  system += overviewItem("アーキテクチャ", esc(o.arch || "—"));
  system += overviewItem("仮想化", esc(virt));
  system += overviewItem("稼働時間", esc(uptimeText(o.uptime_seconds)) +
    '<span class="sub">起動 ' + esc(boot) + "</span>");
  system += overviewItem("現在時刻", esc(nowText) +
    '<span class="sub">' + esc(o.timezone || "") + "</span>");
  let hardware = "";
  hardware += overviewItem("CPU",
    esc(cpu.model || "不明") +
    '<span class="sub">' + esc(cpu.cores || "—") + " コア</span>");
  hardware += overviewItem("メモリ総量", bytes(o.memory_total));
  hardware += overviewItem("ディスク /",
    disk.total ? bytes(disk.free) + " 空き" +
      '<span class="sub">総量 ' + bytes(disk.total) + " / 使用率 " +
      pct(disk.percent) + "</span>" : "—");
  const updates = o.updates || {};
  hardware += overviewItem("パッケージ更新",
    updates.available_count == null ? "—" :
      (updates.available_count === 0
        ? '<span class="badge ok">最新</span>'
        : '<span class="badge warn">' + esc(updates.available_count) +
          " 件</span>"));
  hardware += overviewItem("再起動要否",
    updates.reboot_required
      ? '<span class="badge warn">再起動が必要</span>'
      : '<span class="badge ok">不要</span>');
  let network = "";
  const ifaces = o.interfaces || [];
  if (ifaces.length) {
    ifaces.slice(0, 4).forEach(function (n) {
      network += overviewItem(n.name,
        '<span class="mono">' +
        esc((n.addresses || []).join(", ") || "アドレスなし") +
        "</span>");
    });
    if (ifaces.length > 4) {
      network += overviewItem("その他",
        esc(ifaces.length - 4) + " IF");
    }
  } else {
    network += overviewItem("IP アドレス", "取得できませんでした");
  }
  if (o.virtual_interface_count) {
    network += overviewItem("仮想 IF",
      esc(o.virtual_interface_count) + " 件（集約）");
  }
  const systemd = o.systemd || {};
  network += overviewItem("systemd",
    systemd.available
      ? esc(systemd.running_units) + " 稼働 / " +
        esc(systemd.total_units) + " ユニット" +
        (systemd.failed_units
          ? '<span class="sub ng">failed ' +
            esc(systemd.failed_units) + " 件</span>" : "")
      : "取得不可");
  const docker = o.docker || {};
  let dockerText;
  if (!docker.enabled) {
    dockerText = "無効" + (docker.present === false
      ? '<span class="sub">Docker 未導入</span>'
      : docker.present ? '<span class="sub">Docker 導入済み</span>' : "");
  } else if (!docker.available) {
    dockerText = '<span class="badge ng">接続不可</span>';
  } else {
    dockerText = esc(docker.containers_running) + " 稼働 / " +
      esc(docker.containers_total) + " コンテナ" +
      (docker.version
        ? '<span class="sub">Docker ' + esc(docker.version) +
          "</span>" : "");
  }
  network += overviewItem("Docker", dockerText);
  const guard = o.guard || {};
  let guardText;
  if (!guard.configured) {
    guardText = "未連携";
  } else if (!guard.available) {
    guardText = '<span class="badge warn">状態なし</span>';
  } else {
    guardText = esc(guard.ok) + " / " + esc(guard.total) + " ok" +
      (guard.down ? '<span class="sub ng">障害 ' + esc(guard.down) +
        " 件</span>" : guard.failing
        ? '<span class="sub warn">失敗中 ' + esc(guard.failing) +
          " 件</span>" : "") +
      (guard.stale ? '<span class="sub warn">状態が古い可能性</span>'
        : "");
  }
  const peers = o.peers || {};
  const versions = o.versions || {};
  const features = o.features || {};
  let status = "";
  status += overviewItem("ServerGuard", guardText);
  status += overviewItem("ピア",
    peers.configured
      ? (peers.ok == null ? esc(peers.configured) + " 台設定"
        : esc(peers.ok) + " / " + esc(peers.configured) + " 台正常")
      : "未設定");
  status += overviewItem("バージョン",
    "Portal " + esc(versions.portal || "—") +
    '<span class="sub">Guard ' +
    esc(versions.guard || "不明（旧版の可能性）") + "</span>");
  status += '<div class="row-item"><dt>有効機能</dt><dd>' +
    '<span class="feature-chips">' +
    featureChip("ターミナル", features.terminal) +
    featureChip("ファイル", features.files) +
    featureChip("書込", features.files_write) +
    featureChip("Docker", features.docker) +
    featureChip("Docker操作", features.docker_actions) +
    featureChip("電源", features.power) +
    featureChip("シャットダウン", features.power_shutdown) +
    "</span></dd></div>";
  box.innerHTML = '<div class="overview-grid">' +
    '<div class="overview-group"><h3>システム</h3><dl>' + system +
    "</dl></div>" +
    '<div class="overview-group"><h3>ハードウェア・更新</h3><dl>' +
    hardware + "</dl></div>" +
    '<div class="overview-group"><h3>ネットワーク・基盤</h3><dl>' +
    network + "</dl></div>" +
    '<div class="overview-group"><h3>状態集計</h3><dl>' + status +
    "</dl></div></div>";
}
function renderMetrics(m) {
  document.title = "ServerPortal — " + (m.hostname || "");
  document.getElementById("hostname").textContent =
    m.hostname || "ホスト名不明";
  const load = (m.load || []).map(function (v) {
    return v == null ? "—" : Number(v).toFixed(2);
  }).join(" / ");
  document.getElementById("metrics").innerHTML =
    metricCard("CPU", pct(m.cpu_percent), (m.cpu_count || "—") + " コア", m.cpu_percent) +
    metricCard("メモリ", pct(m.memory.percent),
      bytes(m.memory.used) + " / " + bytes(m.memory.total), m.memory.percent) +
    metricCard("swap", pct(m.swap.percent),
      bytes(m.swap.used) + " / " + bytes(m.swap.total), m.swap.percent,
      false, 70, 90) +
    metricCard("ディスク /", m.disk ? pct(m.disk.percent) : "—",
      m.disk ? bytes(m.disk.used) + " / " + bytes(m.disk.total) : "",
      m.disk ? m.disk.percent : null) +
    metricCard("inode /", m.inode ? pct(m.inode.percent) : "—", "",
      m.inode ? m.inode.percent : null) +
    metricCard("load average", load, "1分 / 5分 / 15分", null, true) +
    metricCard("稼働時間", uptimeText(m.uptime_seconds), "", null, true) +
    networkCard(m.network);
}
function drawChart(samples) {
  lastSamples = samples || [];
  const canvas = document.getElementById("chart");
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const styles = getComputedStyle(document.documentElement);
  const grid = styles.getPropertyValue("--line").trim() || "#d8e1ea";
  const faint = styles.getPropertyValue("--faint").trim() || "#7d92a8";
  const w = canvas.width, h = canvas.height;
  const padL = 64, padR = 16, padT = 14, padB = 34;
  const plotW = w - padL - padR, plotH = h - padT - padB;
  ctx.clearRect(0, 0, w, h);
  ctx.font = "19px sans-serif";
  [0, 50, 100].forEach(function (v) {
    const y = padT + (1 - v / 100) * plotH;
    ctx.strokeStyle = grid; ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(padL, y); ctx.lineTo(w - padR, y);
    ctx.stroke();
    ctx.fillStyle = faint;
    ctx.fillText(v + "%", 6, y + 6);
  });
  if (!lastSamples.length) {
    ctx.fillStyle = faint;
    ctx.fillText("履歴データがまだありません", padL + 16, h / 2);
    return;
  }
  const series = [["cpu", "--chart-cpu"], ["memory", "--chart-memory"],
    ["disk", "--chart-disk"]];
  const t0 = lastSamples[0].ts;
  const t1 = lastSamples[lastSamples.length - 1].ts;
  const xOf = function (ts) {
    return padL + (t1 === t0 ? plotW : (ts - t0) / (t1 - t0) * plotW);
  };
  const yOf = function (v) {
    return padT + (1 - Math.max(0, Math.min(100, v)) / 100) * plotH;
  };
  series.forEach(function (pair) {
    const color = styles.getPropertyValue(pair[1]).trim() || "#1668b4";
    const points = [];
    lastSamples.forEach(function (sample) {
      if (sample[pair[0]] != null) {
        points.push([xOf(sample.ts), yOf(sample[pair[0]])]);
      }
    });
    if (!points.length) return;
    ctx.beginPath();
    points.forEach(function (pt, idx) {
      if (idx === 0) ctx.moveTo(pt[0], pt[1]);
      else ctx.lineTo(pt[0], pt[1]);
    });
    ctx.strokeStyle = color; ctx.lineWidth = 2.6;
    ctx.lineJoin = "round"; ctx.stroke();
    ctx.lineTo(points[points.length - 1][0], padT + plotH);
    ctx.lineTo(points[0][0], padT + plotH);
    ctx.closePath();
    ctx.globalAlpha = 0.10; ctx.fillStyle = color; ctx.fill();
    ctx.globalAlpha = 1;
    const last = points[points.length - 1];
    ctx.beginPath(); ctx.arc(last[0], last[1], 4.5, 0, Math.PI * 2);
    ctx.fillStyle = color; ctx.fill();
  });
  ctx.fillStyle = faint;
  const fmt = function (ts) {
    return new Date(ts * 1000).toLocaleString([], {
      month: "numeric", day: "numeric",
      hour: "2-digit", minute: "2-digit"});
  };
  ctx.fillText(fmt(t0), padL, h - 8);
  const endText = fmt(t1);
  ctx.fillText(endText, w - padR - ctx.measureText(endText).width, h - 8);
}
function renderServices(data) {
  allowActions = Boolean(data.allow_actions);
  const box = document.getElementById("services");
  if (!data.services.length) {
    box.innerHTML = '<p class="empty">設定済みサービスはありません。' +
      '設定ファイルの services にユニット名を追加すると表示されます。</p>';
  } else {
    let html = '<div class="scroll"><table><thead><tr><th scope=col>サービス</th>' +
      '<th scope=col>状態</th><th scope=col>説明</th><th scope=col>操作</th></tr></thead><tbody>';
    data.services.forEach(function (s) {
      const cls = s.active_state === "active" ? "ok" :
        (s.active_state === "failed" ? "ng" : "warn");
      html += "<tr><td>" + esc(s.unit) + '</td><td><span class="badge ' +
        cls + '">' + esc(s.active_state) + " " + esc(s.sub_state) +
        '</span></td><td class="desc" title="' + esc(s.description) +
        '">' + esc(s.description) + "</td><td>";
      html += '<button class="sub" data-log="' + esc(s.unit) +
        '" type="button">ログ</button>';
      if (allowActions) {
        ["start", "stop", "restart"].forEach(function (action) {
          html += '<button data-unit="' + esc(s.unit) + '" data-action="' +
            action + '" type="button"' +
            (action === "stop" ? ' class="danger"' : "") + ">" +
            action + "</button>";
        });
      }
      html += "</td></tr>";
    });
    box.innerHTML = html + "</tbody></table></div>";
  }
  const failed = data.failed_units || [];
  document.getElementById("failed").innerHTML = failed.length ?
    '<p class="state-box ng" style="margin-top:.8rem">failed units: ' +
      esc(failed.join(", ")) + "</p>" :
    '<p class="muted" style="margin-top:.8rem">' +
      "failed units はありません。</p>";
  box.querySelectorAll("[data-log]").forEach(function (btn) {
    btn.addEventListener("click", function () { showLogs(btn.dataset.log); });
  });
  box.querySelectorAll("[data-action]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      doAction(btn.dataset.unit, btn.dataset.action);
    });
  });
}
async function showLogs(unit) {
  const pre = document.getElementById("logs");
  pre.hidden = false; pre.textContent = "読み込み中…";
  try {
    const data = await api("/api/v1/services/" +
      encodeURIComponent(unit) + "/logs?lines=100");
    pre.textContent = data.lines.join("\n") || "（ログなし）";
  } catch (e) { pre.textContent = "ログを取得できませんでした。"; }
}
async function doAction(unit, action) {
  if (!confirm(unit + " を " + action + " します。よろしいですか？")) return;
  try {
    const res = await fetch("/api/v1/services/" +
      encodeURIComponent(unit) + "/action", {
      method: "POST",
      headers: {"Content-Type": "application/json",
        "X-CSRF-Token": csrfToken},
      body: JSON.stringify({action: action, confirm: true})
    });
    const data = await res.json();
    alert(data.message || ("HTTP " + res.status));
    refresh();
  } catch (e) { alert("操作に失敗しました。"); }
}
function renderGuard(guard) {
  const box = document.getElementById("guard");
  if (!guard || !guard.configured) {
    box.innerHTML = '<p class="empty">ServerGuard 連携は未設定です。' +
      '設定ファイルに guard_state_dir を追加すると表示されます。</p>';
    return;
  }
  if (!guard.available) {
    box.innerHTML = '<p class="state-box warn">Guard 状態ファイルがまだありません' +
      (guard.error ? "（" + esc(guard.error) + "）" : "") +
      '。Guard が実行されているか確認してください。</p>';
    return;
  }
  let html = '<p class="' + (guard.stale ? "warn" : "muted") +
    '">最終更新: ' + esc(guard.updated_at || "—") +
    (guard.stale ? "（古い可能性があります。Guard の timer を確認）" : "") +
    "</p>";
  const names = Object.keys(guard.checks || {}).sort();
  if (names.length) {
    html += '<div class="scroll"><table><thead><tr><th scope=col>チェック</th>' +
      '<th scope=col>状態</th><th scope=col>詳細</th></tr></thead><tbody>';
    names.forEach(function (name) {
      const c = guard.checks[name];
      const cls = c.status === "ok" ? "ok" :
        (c.status === "down" ? "ng" : "warn");
      html += '<tr><td class="mono">' + esc(name) +
        '</td><td><span class="badge ' + cls + '">' + esc(c.status) +
        '</span></td><td>' + esc(c.detail || "") + "</td></tr>";
    });
    html += "</tbody></table></div>";
  }
  const events = (guard.events || []).slice(-10).reverse();
  if (events.length) {
    html += '<h3>直近イベント</h3><ul class="events">';
    events.forEach(function (e) {
      html += "<li>" + esc(e.time || "") + " " + esc(e.event || "") + " " +
        esc(e.check || "") + " — " + esc(e.detail || "") + "</li>";
    });
    html += "</ul>";
  }
  box.innerHTML = html;
}
function renderPeers(peers) {
  const box = document.getElementById("peers");
  if (!peers || !peers.length) {
    box.innerHTML = '<p class="empty">ピアは未設定です。' +
      '設定ファイルに [[peers]] を追加すると他ホストを集約表示します。</p>';
    return;
  }
  let html = '<div class="scroll"><table><thead><tr><th scope=col>ピア</th>' +
    '<th scope=col>状態</th><th scope=col>OS</th><th scope=col>稼働時間</th>' +
    '<th scope=col class=num>CPU</th><th scope=col class=num>メモリ</th><th scope=col class=num>ディスク</th></tr></thead><tbody>';
  peers.forEach(function (p) {
    if (!p.ok) {
      html += "<tr><td>" + esc(p.name) +
        '</td><td><span class="badge ng">取得失敗</span> ' +
        '<span class="muted">' + esc(p.error || "") +
        '</span></td><td>—</td><td>—</td><td class="num">—</td>' +
        '<td class="num">—</td><td class="num">—</td></tr>';
      return;
    }
    const m = p.summary.metrics || {};
    const ov = p.summary.overview || {};
    const osName = ov.os
      ? (ov.os.pretty_name || ov.os.name || "—") : "—";
    html += "<tr><td>" + esc(p.name) + "（" + esc(m.hostname || "") +
      '）</td><td><span class="badge ok">正常</span>' +
      (p.elapsed_ms != null
        ? ' <span class="muted">' + esc(p.elapsed_ms) + "ms</span>" : "") +
      '</td><td class="desc" title="' + esc(osName) + '">' +
      esc(osName) + '</td><td class="nowrap">' +
      esc(uptimeText(m.uptime_seconds)) +
      '</td><td class="num">' + pct(m.cpu_percent) +
      '</td><td class="num">' + pct(m.memory ? m.memory.percent : null) +
      '</td><td class="num">' +
      pct(m.disk ? m.disk.percent : null) + "</td></tr>";
  });
  box.innerHTML = html + "</tbody></table></div>";
}
function renderProcesses(processes) {
  let html = "<table><thead><tr><th scope=col class=num>PID</th><th scope=col>名前</th><th scope=col class=num>メモリ</th>" +
    "<th scope=col>コマンド</th></tr></thead><tbody>";
  (processes || []).forEach(function (p) {
    html += '<tr><td class="num">' + esc(p.pid) +
      '</td><td class="nowrap">' + esc(p.name) +
      '</td><td class="num">' + bytes(p.rss_bytes) +
      '</td><td class="cmd" title="' + esc(p.command) + '">' +
      esc(p.command) + "</td></tr>";
  });
  document.getElementById("processes").innerHTML = html + "</tbody></table>";
}
function renderPorts(ports) {
  document.getElementById("ports").innerHTML = (ports || []).length ?
    (ports.map(function (p) {
      return '<span class="port-chip">' + esc(p.protocol) + "/" +
        esc(p.port) + "</span>";
    }).join(" ")) :
    '<p class="empty">待ち受けポートを取得できませんでした。</p>';
}
function renderBanner(summary, services, power) {
  const banner = document.getElementById("banner");
  const problems = [];
  const guard = summary.guard || {};
  Object.keys(guard.checks || {}).forEach(function (name) {
    const c = guard.checks[name];
    if (c.status === "down") problems.push("Guard 障害: " + name);
    else if (c.status === "failing") {
      problems.push("Guard 失敗中: " + name);
    }
  });
  if (guard.configured && guard.available && guard.stale) {
    problems.push("Guard 状態が古い可能性があります（timer 確認）");
  }
  if (guard.configured && !guard.available) {
    problems.push("Guard 状態ファイルがありません");
  }
  (summary.peers || []).forEach(function (p) {
    if (!p.ok) problems.push("ピア取得失敗: " + p.name);
  });
  if (services && (services.failed_units || []).length) {
    problems.push("failed units: " + services.failed_units.join(", "));
  }
  if (power && power.scheduled) {
    problems.push("電源予約中: " +
      (power.action === "shutdown" ? "シャットダウン" : "再起動") +
      " " + new Date(power.at).toLocaleString([], {
        month: "numeric", day: "numeric",
        hour: "2-digit", minute: "2-digit"}));
  }
  const overview = summary.overview || {};
  if (overview.updates && overview.updates.reboot_required) {
    problems.push("再起動が必要です（パッケージ更新後）");
  }
  const pill = document.getElementById("status-pill");
  if (!problems.length) {
    banner.className = "banner ok";
    banner.textContent = "異常は検知されていません。";
    pill.className = "status-pill ok";
    pill.textContent = "正常";
    return;
  }
  const severe = problems.some(function (p) {
    return p.indexOf("障害") >= 0 || p.indexOf("failed") >= 0;
  });
  banner.className = "banner " + (severe ? "ng" : "warn");
  banner.textContent = "注意: " + problems.join(" / ");
  pill.className = "status-pill " + (severe ? "ng" : "warn");
  pill.textContent = severe ? "障害あり" : "注意あり";
}
let features = {terminal: {enabled: false},
  files: {enabled: false, allow_write: false, roots: []},
  docker: {enabled: false, allow_actions: false},
  power: {enabled: false, allow_shutdown: false,
    default_delay_minutes: 1, max_delay_minutes: 1440}};
let featuresRendered = false;
async function apiJson(path, payload) {
  const res = await fetch(path, {method: "POST",
    headers: {"Content-Type": "application/json",
      "X-CSRF-Token": csrfToken},
    body: JSON.stringify(payload || {})});
  if (res.status === 401) { location.href = "/login"; throw new Error("unauthorized"); }
  const data = await res.json().catch(function () { return {}; });
  if (!res.ok) throw new Error(data.message || ("HTTP " + res.status));
  return data;
}
function disabledHtml(name, section) {
  return '<div class="empty"><p><strong>' + esc(name) +
    "機能は無効です。</strong></p>" +
    "<p>設定ファイルに <code>[" +
    esc(section) + "] enabled = true</code> " +
    "を追加して Portal を再起動すると使えます" +
    "（パスワード設定必須。危険性は README / SECURITY.md 参照）。</p></div>";
}
"""
