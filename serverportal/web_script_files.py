# 🎨 Web画面スクリプト（ファイル・Docker・更新）
# 💡 serverportal.web が連結して配信する。単体では完結しない断片

from __future__ import annotations

INDEX_SCRIPT_FILES = r"""// 📁 ファイルマネージャー
let fileRoot = 0, filePath = "", fileEntries = [];
function initFiles() {
  const roots = features.files.roots || [];
  document.getElementById("files-body").innerHTML =
    '<div class="row toolbar"><label>ルート <select id="file-root">' +
    roots.map(function (r) {
      return '<option value="' + esc(r.id) + '">' + esc(r.name) +
        "</option>";
    }).join("") + "</select></label>" +
    '<label><input type="checkbox" id="file-hidden"> 隠しファイル</label>' +
    '<label>並び <select id="file-sort"><option value="name">名前</option>' +
    '<option value="size">サイズ</option><option value="mtime">更新日時</option>' +
    '</select></label>' +
    '<input type="search" id="file-filter" placeholder="絞り込み" aria-label="絞り込み">' +
    '<button type="button" class="sub" id="file-reload">再読み込み</button></div>' +
    '<div class="row crumbs" id="file-crumbs" aria-label="現在の場所"></div>' +
    '<div class="row" id="file-actions"></div>' +
    '<div class="scroll" id="file-list"></div>' +
    '<div id="file-editor"></div>';
  document.getElementById("file-root").addEventListener("change", function () {
    fileRoot = Number(this.value); filePath = ""; loadFiles();
  });
  ["file-hidden", "file-sort"].forEach(function (id) {
    document.getElementById(id).addEventListener("change", loadFiles);
  });
  document.getElementById("file-filter").addEventListener("input",
    renderFileList);
  document.getElementById("file-reload").addEventListener("click", loadFiles);
  renderFileActions();
}
function renderFileActions() {
  const box = document.getElementById("file-actions");
  if (!box) return;
  if (!features.files.allow_write) {
    box.innerHTML = '<span class="muted">閲覧のみ（allow_write = false）</span>';
    return;
  }
  box.innerHTML =
    '<button type="button" class="sub" id="file-mkdir">フォルダ作成</button>' +
    '<button type="button" class="sub" id="file-new">新規テキスト</button>' +
    '<label class="muted">アップロード <input type="file" id="file-upload"></label>';
  document.getElementById("file-mkdir").addEventListener("click",
    async function () {
      const name = prompt("フォルダ名");
      if (!name) return;
      await fileOp("/api/v1/files/mkdir",
        {root: fileRoot, path: joinPath(filePath, name)});
    });
  document.getElementById("file-new").addEventListener("click", function () {
    const name = prompt("ファイル名");
    if (name) openEditor(joinPath(filePath, name), "", true);
  });
  document.getElementById("file-upload").addEventListener("change",
    async function () {
      const file = this.files[0];
      if (!file) return;
      const url = "/api/v1/files/upload?root=" + fileRoot +
        "&path=" + encodeURIComponent(filePath) +
        "&name=" + encodeURIComponent(file.name);
      let res = await fetch(url, {method: "POST",
        headers: {"X-CSRF-Token": csrfToken}, body: file});
      if (res.status === 409 &&
          confirm(file.name + " は既にあります。上書きしますか？")) {
        res = await fetch(url + "&overwrite=1", {method: "POST",
          headers: {"X-CSRF-Token": csrfToken}, body: file});
      }
      const data = await res.json().catch(function () { return {}; });
      if (!res.ok) alert("アップロード失敗: " +
        (data.message || res.status));
      this.value = "";
      loadFiles();
    });
}
function joinPath(base, name) {
  return base ? base + "/" + name : name;
}
async function fileOp(path, payload) {
  try {
    await apiJson(path, payload);
    loadFiles();
  } catch (e) { alert("失敗: " + e.message); }
}
async function loadFiles() {
  if (!features.files.enabled ||
      !document.getElementById("file-list")) return;
  const hidden = document.getElementById("file-hidden").checked;
  const sort = document.getElementById("file-sort").value;
  try {
    const data = await api("/api/v1/files/list?root=" + fileRoot +
      "&path=" + encodeURIComponent(filePath) +
      "&show_hidden=" + (hidden ? "1" : "0") + "&sort=" + sort);
    fileEntries = data.entries || [];
    renderCrumbs();
    renderFileList();
  } catch (e) {
    document.getElementById("file-list").innerHTML =
      '<p class="state-box ng">一覧を取得できません: ' +
      esc(e.message) + "</p>";
  }
}
function renderCrumbs() {
  const parts = filePath ? filePath.split("/") : [];
  let html = '<button type="button" class="sub" data-crumb="">ルート</button>';
  let acc = "";
  parts.forEach(function (part) {
    acc = joinPath(acc, part);
    html += " / " + '<button type="button" class="sub" data-crumb="' +
      esc(acc) + '">' + esc(part) + "</button>";
  });
  const box = document.getElementById("file-crumbs");
  box.innerHTML = html;
  box.querySelectorAll("[data-crumb]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      filePath = btn.dataset.crumb; loadFiles();
    });
  });
}
function renderFileList() {
  const filter = (document.getElementById("file-filter").value || "")
    .toLowerCase();
  const entries = fileEntries.filter(function (e) {
    return !filter || e.name.toLowerCase().indexOf(filter) >= 0;
  });
  let html = "<table><thead><tr><th scope=col>名前</th><th scope=col>種別</th>" +
    "<th scope=col class=num>サイズ</th><th scope=col>更新日時</th><th scope=col>権限</th>" +
    "<th scope=col>操作</th></tr></thead><tbody>";
  if (filePath) {
    html += '<tr><td><button type="button" class="sub" id="file-up">..（上へ）</button></td>' +
      "<td>dir</td><td>—</td><td>—</td><td>—</td><td></td></tr>";
  }
  entries.forEach(function (e, idx) {
    const isDir = e.type === "dir" ||
      (e.type === "symlink" && e.link_target_type === "dir");
    html += "<tr><td>" + (isDir
      ? '<button type="button" class="file-name" data-open="' + idx +
        '">' + esc(e.name) + "/</button>"
      : esc(e.name)) + '</td><td><span class="badge plain">' +
      esc(e.type) + '</span></td><td class="num">' +
      (e.type === "file" ? bytes(e.size) : "—") + "</td><td>" +
      esc(new Date(e.mtime * 1000).toLocaleString()) + "</td><td>" +
      esc(e.mode) + "</td><td>";
    if (e.type === "file" || e.type === "symlink") {
      html += '<button type="button" class="sub" data-edit="' + idx +
        '">開く</button>' +
        '<button type="button" class="sub" data-dl="' + idx +
        '">DL</button>';
    }
    if (features.files.allow_write) {
      html += '<button type="button" class="sub" data-rename="' + idx +
        '">名前変更</button>' +
        '<button type="button" class="sub" data-delete="' + idx +
        '">削除</button>';
    }
    html += "</td></tr>";
  });
  document.getElementById("file-list").innerHTML =
    html + "</tbody></table>" +
    (entries.length ? "" : '<p class="empty">項目がありません。</p>');
  const up = document.getElementById("file-up");
  if (up) up.addEventListener("click", function () {
    filePath = filePath.split("/").slice(0, -1).join("/");
    loadFiles();
  });
  const list = document.getElementById("file-list");
  list.querySelectorAll("[data-open]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      filePath = joinPath(filePath,
        entries[Number(btn.dataset.open)].name);
      loadFiles();
    });
  });
  list.querySelectorAll("[data-edit]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      openFile(joinPath(filePath,
        entries[Number(btn.dataset.edit)].name));
    });
  });
  list.querySelectorAll("[data-dl]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const path = joinPath(filePath,
        entries[Number(btn.dataset.dl)].name);
      location.href = "/api/v1/files/download?root=" + fileRoot +
        "&path=" + encodeURIComponent(path);
    });
  });
  list.querySelectorAll("[data-rename]").forEach(function (btn) {
    btn.addEventListener("click", async function () {
      const entry = entries[Number(btn.dataset.rename)];
      const name = prompt("新しい名前", entry.name);
      if (!name || name === entry.name) return;
      await fileOp("/api/v1/files/rename", {root: fileRoot,
        path: joinPath(filePath, entry.name),
        new_path: joinPath(filePath, name)});
    });
  });
  list.querySelectorAll("[data-delete]").forEach(function (btn) {
    btn.addEventListener("click", async function () {
      const entry = entries[Number(btn.dataset.delete)];
      const recursive = entry.type === "dir";
      if (!confirm(entry.name + " を削除しますか？" +
          (recursive ? "（中身ごとゴミ箱へ移動します）" : ""))) return;
      await fileOp("/api/v1/files/delete", {root: fileRoot,
        path: joinPath(filePath, entry.name),
        confirm: true, recursive: recursive});
    });
  });
}
async function openFile(path) {
  try {
    const data = await api("/api/v1/files/read?root=" + fileRoot +
      "&path=" + encodeURIComponent(path));
    openEditor(path, data.content, false);
  } catch (e) { alert("開けません: " + e.message); }
}
function openEditor(path, content, isNew) {
  const box = document.getElementById("file-editor");
  box.innerHTML = "<h3>" + esc(path) + "</h3>" +
    '<textarea class="editor" id="editor-text" aria-label="ファイル編集"></textarea>' +
    '<div class="row">' +
    (features.files.allow_write
      ? '<button type="button" id="editor-save">保存</button>' : "") +
    '<button type="button" class="sub" id="editor-close">閉じる</button></div>';
  document.getElementById("editor-text").value = content;
  document.getElementById("editor-close").addEventListener("click",
    function () { box.innerHTML = ""; });
  const save = document.getElementById("editor-save");
  if (save) save.addEventListener("click", async function () {
    try {
      await apiJson("/api/v1/files/write", {root: fileRoot, path: path,
        content: document.getElementById("editor-text").value,
        overwrite: !isNew});
      alert("保存しました");
      loadFiles();
    } catch (e) { alert("保存失敗: " + e.message); }
  });
  box.scrollIntoView({behavior: "smooth"});
}
// 📌 Docker
function initDocker() {
  document.getElementById("docker-body").innerHTML =
    '<div class="row toolbar"><button type="button" class="sub" id="docker-reload">再読み込み</button>' +
    '<span class="muted" id="docker-status"></span></div>' +
    '<div id="docker-containers"></div><div id="docker-detail"></div>' +
    "<h3>イメージ</h3>" + '<div class="scroll" id="docker-images"></div>' +
    "<h3>ボリューム / ネットワーク</h3>" +
    '<div class="scroll" id="docker-volumes"></div>' +
    '<div class="scroll" id="docker-networks"></div>';
  document.getElementById("docker-reload").addEventListener("click",
    loadDocker);
}
async function loadDocker() {
  if (!features.docker.enabled ||
      !document.getElementById("docker-containers")) return;
  const status = document.getElementById("docker-status");
  try {
    const data = await api("/api/v1/docker/containers");
    const stats = await api("/api/v1/docker/stats")
      .catch(function () { return {stats: []}; });
    const byName = {};
    (stats.stats || []).forEach(function (s) { byName[s.name] = s; });
    let html = "<table><thead><tr><th scope=col>名前</th><th scope=col>イメージ</th>" +
      "<th scope=col>状態</th><th scope=col>ポート</th><th scope=col class=num>CPU</th>" +
      "<th scope=col class=num>メモリ</th><th scope=col>操作</th></tr></thead><tbody>";
    (data.containers || []).forEach(function (c, idx) {
      const s = byName[c.name] || {};
      const running = String(c.state).toLowerCase() === "running";
      html += "<tr><td>" + esc(c.name) + "</td><td>" + esc(c.image) +
        '</td><td><span class="badge ' + (running ? "ok" : "warn") +
        '">' + esc(c.state) + "</span><div class=muted>" +
        esc(c.status) + '</div></td><td class="mono">' + esc(c.ports) +
        '</td><td class="num">' + esc(s.cpu_percent || "—") +
        '</td><td class="num">' + esc(s.memory_usage || "—") +
        "</td><td>" +
        '<button type="button" class="sub" data-inspect="' + idx +
        '">詳細</button>' +
        '<button type="button" class="sub" data-logs="' + idx +
        '">ログ</button>';
      if (features.docker.allow_actions) {
        ["start", "stop", "restart"].forEach(function (action) {
          html += '<button type="button" data-docker-action="' + action +
            '" data-idx="' + idx + '"' +
            (action === "stop" ? ' class="danger"' : "") + ">" +
            action + "</button>";
        });
      }
      html += "</td></tr>";
    });
    document.getElementById("docker-containers").innerHTML =
      '<div class="scroll">' + html + "</tbody></table></div>" +
      ((data.containers || []).length ? "" :
        '<p class="empty">コンテナがありません。</p>');
    status.textContent = "更新 " + new Date().toLocaleTimeString();
    bindDockerButtons(data.containers || []);
    loadDockerLists();
  } catch (e) {
    status.textContent = "";
    document.getElementById("docker-containers").innerHTML =
      '<p class="state-box warn">Docker を利用できません: ' +
      esc(e.message) + "</p>";
  }
}
function bindDockerButtons(containers) {
  const box = document.getElementById("docker-containers");
  box.querySelectorAll("[data-inspect]").forEach(function (btn) {
    btn.addEventListener("click", async function () {
      const c = containers[Number(btn.dataset.inspect)];
      try {
        const data = await api("/api/v1/docker/containers/" +
          encodeURIComponent(c.id || c.name) + "/inspect");
        showDockerDetail(c.name + " 詳細",
          JSON.stringify(data, null, 2));
      } catch (e) { alert("取得失敗: " + e.message); }
    });
  });
  box.querySelectorAll("[data-logs]").forEach(function (btn) {
    btn.addEventListener("click", async function () {
      const c = containers[Number(btn.dataset.logs)];
      try {
        const data = await api("/api/v1/docker/containers/" +
          encodeURIComponent(c.id || c.name) + "/logs?tail=200");
        showDockerDetail(c.name + " ログ",
          (data.lines || []).join("\n") || "（ログなし）");
      } catch (e) { alert("取得失敗: " + e.message); }
    });
  });
  box.querySelectorAll("[data-docker-action]").forEach(function (btn) {
    btn.addEventListener("click", async function () {
      const c = containers[Number(btn.dataset.idx)];
      const action = btn.dataset.dockerAction;
      if (!confirm(c.name + " を " + action + " しますか？")) return;
      try {
        await apiJson("/api/v1/docker/containers/" +
          encodeURIComponent(c.id || c.name) + "/action",
          {action: action, confirm: true});
        loadDocker();
      } catch (e) { alert("操作失敗: " + e.message); }
    });
  });
}
function showDockerDetail(title, text) {
  const box = document.getElementById("docker-detail");
  box.innerHTML = "<h3>" + esc(title) + "</h3><pre></pre>";
  box.querySelector("pre").textContent = text;
  box.scrollIntoView({behavior: "smooth"});
}
async function loadDockerLists() {
  try {
    const images = await api("/api/v1/docker/images");
    document.getElementById("docker-images").innerHTML =
      "<table><thead><tr><th scope=col>リポジトリ</th><th scope=col>タグ</th>" +
      "<th scope=col>サイズ</th><th scope=col>作成日時</th></tr></thead><tbody>" +
      (images.images || []).map(function (im) {
        return "<tr><td>" + esc(im.repository) + "</td><td>" +
          esc(im.tag) + "</td><td>" + esc(im.size) + "</td><td>" +
          esc(im.created_at) + "</td></tr>";
      }).join("") + "</tbody></table>";
  } catch (e) { /* 💡 コンテナ側でエラー表示済み */ }
  try {
    const volumes = await api("/api/v1/docker/volumes");
    document.getElementById("docker-volumes").innerHTML =
      "<table><thead><tr><th scope=col>ボリューム</th><th scope=col>ドライバ</th>" +
      "</tr></thead><tbody>" + (volumes.volumes || []).map(function (v) {
        return "<tr><td>" + esc(v.name) + "</td><td>" + esc(v.driver) +
          "</td></tr>";
      }).join("") + "</tbody></table>";
    const networks = await api("/api/v1/docker/networks");
    document.getElementById("docker-networks").innerHTML =
      "<table><thead><tr><th scope=col>ネットワーク</th><th scope=col>ドライバ</th>" +
      "<th scope=col>スコープ</th></tr></thead><tbody>" +
      (networks.networks || []).map(function (n) {
        return "<tr><td>" + esc(n.name) + "</td><td>" + esc(n.driver) +
          "</td><td>" + esc(n.scope) + "</td></tr>";
      }).join("") + "</tbody></table>";
  } catch (e) { /* 💡 同上 */ }
}
let autoRefresh = true;
async function refresh() {
  try {
    const summary = await api("/api/v1/summary");
    csrfToken = summary.csrf_token || csrfToken;
    if (summary.features) features = summary.features;
    renderFeatures();
    renderOverview(summary.overview);
    renderMetrics(summary.metrics);
    renderGuard(summary.guard);
    renderPeers(summary.peers);
    renderProcesses(summary.processes);
    renderPorts(summary.ports);
    document.getElementById("updated").textContent =
      "更新 " + new Date().toLocaleTimeString() +
      (autoRefresh ? "（30秒ごとに自動更新）" : "（自動更新停止中）");
    const services = await api("/api/v1/services");
    renderServices(services);
    let power = null;
    if (features.power && features.power.enabled) {
      try { power = await api("/api/v1/power/status"); }
      catch (e) { power = null; }
    }
    renderPower(power);
    renderBanner(summary, services, power);
    const history = await api("/api/v1/history?hours=24");
    drawChart(history.samples || []);
  } catch (e) {
    document.getElementById("updated").textContent =
      "取得に失敗しました（接続を確認してください）";
    const banner = document.getElementById("banner");
    banner.className = "banner ng";
    banner.textContent = "Portal API に接続できません。";
    const pill = document.getElementById("status-pill");
    pill.className = "status-pill ng";
    pill.textContent = "接続不可";
  }
}
document.getElementById("refresh").addEventListener("click", refresh);
document.getElementById("pause").addEventListener("click", function () {
  autoRefresh = !autoRefresh;
  this.textContent = autoRefresh ? "自動更新を停止" : "自動更新を再開";
  this.setAttribute("aria-pressed", String(!autoRefresh));
  if (autoRefresh) refresh();
});
document.getElementById("logout").addEventListener("click", async function () {
  await fetch("/logout", {method: "POST",
    headers: {"X-CSRF-Token": csrfToken}});
  location.href = "/login";
});
refresh();
setInterval(function () {
  if (autoRefresh && !document.hidden) refresh();
}, 30000);
</script>
</body>
</html>
"""
