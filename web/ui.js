"use strict";
const el = (id) => document.getElementById(id);
const form = el("submit");
const states = {
  idle: "空き",
  allocated: "使用中",
  mixed: "一部使用中",
  down: "停止中",
  drain: "受付停止",
  RUNNING: "実行中",
  PENDING: "待機中",
  COMPLETING: "終了処理中",
};
let loading = false;
let online = false;
let submitting = false;

function node(tag, text, style) {
  const item = document.createElement(tag);
  if (text !== undefined) item.textContent = text;
  if (style) item.className = style;
  return item;
}
async function api(path, body) {
  const options =
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-DFT-UI": "1" },
          body: JSON.stringify(body),
        };
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "通信エラー");
  return data;
}
function error(message) {
  el("error").textContent = message;
  el("error").hidden = !message;
}
function showNodes(nodes) {
  const cards = nodes.map((info) => {
    const card = node("article", undefined, "node");
    const top = node("div", undefined, "node-top");
    const color = info.state === "idle" ? "idle" : info.used ? "busy" : "";
    top.append(
      node("h3", info.name),
      node("span", states[info.state] || info.state, "state " + color),
    );
    card.append(
      top,
      node(
        "p",
        "空き CPU " +
          info.idle +
          " / " +
          info.total +
          "　·　メモリ " +
          info.memory +
          " MiB",
      ),
    );
    return card;
  });
  el("nodes").replaceChildren(...cards);
}
function showJobs(jobs) {
  el("job-count").textContent = jobs.length + " 件";
  el("empty").hidden = jobs.length > 0;
  el("empty").textContent = "待機中・実行中のジョブはありません。";
  el("jobs").replaceChildren(
    ...jobs.map((job) => {
      const row = node("tr");
      const label = node("td");
      label.append(node("b", job.id), node("small", job.name));
      const controls = node("td");
      if (/^[1-9][0-9]*$/.test(job.id)) {
        const cancel = node("button", "取消");
        cancel.setAttribute("aria-label", "ジョブ " + job.id + " を取り消す");
        cancel.onclick = async () => {
          if (!confirm("ジョブ " + job.id + " を取り消しますか？")) return;
          cancel.disabled = true;
          try {
            await api("/api/jobs/" + job.id + "/cancel", {});
            el("notice").textContent =
              "ジョブ " + job.id + " の取消を要求しました。";
            await refresh();
          } catch (e) {
            error(e.message);
            cancel.disabled = false;
          }
        };
        controls.append(cancel);
      }
      row.append(
        label,
        node("td", states[job.state] || job.state),
        node("td", job.location),
        node("td", job.elapsed),
        controls,
      );
      return row;
    }),
  );
}
async function openLog(id) {
  const viewer = el("viewer");
  el("log-title").textContent = "si-" + id + ".out";
  el("log-text").textContent = "読み込み中…";
  viewer.showModal();
  try {
    const result = await api("/api/log/" + id);
    if (el("log-title").textContent === "si-" + id + ".out")
      el("log-text").textContent = result.text || "出力待ち";
  } catch (e) {
    el("log-text").textContent = e.message;
  }
}
function showLogs(logs) {
  el("logs").replaceChildren(
    ...logs.map((id) => {
      const button = node("button", "si-" + id + ".out");
      button.onclick = () => openLog(id);
      return button;
    }),
  );
  if (!logs.length)
    el("logs").append(node("p", "計算ログはまだありません。", "empty"));
}
function updateSubmit() {
  el("submit-button").disabled = !online || submitting;
}
async function refresh() {
  if (loading) return;
  loading = true;
  try {
    const data = await api("/api/status");
    showNodes(data.nodes);
    showJobs(data.jobs);
    showLogs(data.logs);
    const select = form.elements.input;
    const options = ["", ...data.inputs];
    if (
      JSON.stringify([...select.options].map((o) => o.value)) !==
      JSON.stringify(options)
    ) {
      const previous = select.value;
      select.replaceChildren(
        ...options.map((f) => new Option(f || "Si 結晶 · 同梱サンプル", f)),
      );
      select.value = options.includes(previous) ? previous : "";
    }
    online = true;
    el("updated").textContent =
      new Date().toLocaleTimeString("ja-JP") + " 更新";
    error("");
  } catch (e) {
    online = false;
    el("updated").textContent = "接続エラー";
    error("状態を取得できません。 " + e.message);
  } finally {
    loading = false;
    updateSubmit();
  }
}
form.onsubmit = async (event) => {
  event.preventDefault();
  if (submitting || !online) return;
  submitting = true;
  updateSubmit();
  el("notice").textContent = "";
  const fields = form.elements;
  try {
    const result = await api("/api/jobs", {
      name: fields.namedItem("name").value,
      input: fields.input.value,
      memory: Number(fields.memory.value),
      minutes: Number(fields.minutes.value),
    });
    el("notice").textContent = "ジョブ " + result.id + " を投入しました。";
    await refresh();
  } catch (e) {
    error(e.message);
  } finally {
    submitting = false;
    updateSubmit();
  }
};
el("close").onclick = () => el("viewer").close();
el("refresh").onclick = refresh;
refresh();
setInterval(() => {
  if (!document.hidden) refresh();
}, 5000);
