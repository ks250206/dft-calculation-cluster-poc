"use strict";
let dashboard;
let bookingBusy = false;
let chosenDay = new Date();
chosenDay.setHours(0, 0, 0, 0);
let month = new Date(chosenDay.getFullYear(), chosenDay.getMonth(), 1);
let currentView = "overview";
const localStamp = (seconds) =>
  seconds > 0
    ? new Date(seconds * 1000).toLocaleString("ja-JP", {
        month: "numeric",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "—";
const dayLabel = (date) =>
  date.toLocaleDateString("ja-JP", {
    year: "numeric",
    month: "long",
    day: "numeric",
  });

function drawChart(canvas, points, index, baseline, color) {
  const width = canvas.clientWidth,
    height = canvas.clientHeight;
  if (!width || !height) return;
  const ratio = window.devicePixelRatio || 1;
  canvas.width = width * ratio;
  canvas.height = height * ratio;
  const ctx = canvas.getContext("2d");
  ctx.scale(ratio, ratio);
  const end = Date.now() / 1000,
    scale = Math.max(baseline, ...points.map((p) => p[index]));
  ctx.lineWidth = 1;
  ctx.strokeStyle = "#304047";
  ctx.beginPath();
  for (let y = 0; y <= 2; y++) {
    ctx.moveTo(0, 1 + (y * (height - 3)) / 2);
    ctx.lineTo(width, 1 + (y * (height - 3)) / 2);
  }
  for (let x = 0; x <= 5; x++) {
    ctx.moveTo((x * width) / 5, 0);
    ctx.lineTo((x * width) / 5, height);
  }
  ctx.stroke();
  ctx.fillStyle = color;
  ctx.strokeStyle = color;
  ctx.lineWidth = 2;
  ctx.beginPath();
  let previous;
  for (const p of points) {
    const x = width * (1 - (end - p[0]) / 300);
    const y = height - 2 - ((height - 4) * p[index]) / scale;
    if (!previous || p[0] - previous > 12) {
      ctx.moveTo(x, y);
      ctx.fillRect(x - 1, y - 1, 2, 2);
    } else ctx.lineTo(x, y);
    previous = p[0];
  }
  ctx.stroke();
}

function showNodes(nodes) {
  const charts = [];
  el("nodes").replaceChildren(
    ...nodes.map((info) => {
      const card = node("article", undefined, "node");
      const top = node("div", undefined, "node-top");
      top.append(
        node("h3", info.name),
        node("span", states[info.state] || info.state, "tag"),
      );
      card.append(top);
      const last = info.samples[info.samples.length - 1];
      const fresh = last && Date.now() / 1000 - last[0] <= 15;
      for (const [i, label, unit, scale, color] of [
        [1, "CPU", "%", 100, "#71dfb3"],
        [2, "メモリ", " MiB", info.memory, "#86beff"],
      ]) {
        const line = node("div", undefined, "meter-label");
        const value = !fresh
          ? "取得待ち"
          : i === 2
            ? last[i].toFixed(1) +
              unit +
              " · " +
              Math.round((100 * last[i]) / scale) +
              "%"
            : last[i].toFixed(1) + unit;
        line.append(node("span", label), node("b", value));
        const canvas = node("canvas");
        canvas.setAttribute("role", "img");
        canvas.setAttribute(
          "aria-label",
          info.name + " " + label + " 直近5分の推移",
        );
        card.append(line, canvas);
        charts.push(() => drawChart(canvas, info.samples, i, scale, color));
      }
      card.append(
        node(
          "p",
          "CPU 割当 " +
            info.used +
            " / " +
            info.total +
            "　·　メモリ枠 " +
            info.memory +
            " MiB",
        ),
      );
      return card;
    }),
  );
  charts.forEach((draw) => draw());
}

function showHistory(rows, logs) {
  el("history").replaceChildren(
    ...rows.map((r) => {
      const tr = node("tr"),
        label = node("td");
      label.append(node("b", r.id), node("small", r.name));
      const output = node("td");
      if (logs.includes(String(r.id))) {
        const button = node("button", "ログ");
        button.onclick = () => openLog(String(r.id));
        output.append(button);
      }
      tr.append(
        label,
        node("td", r.state),
        node("td", localStamp(r.start)),
        node("td", localStamp(r.end)),
        node("td", r.nodes || "—"),
        node("td", r.exit_code),
        output,
      );
      return tr;
    }),
  );
  el("history-empty").hidden = rows.length > 0;
  el("history-empty").textContent = "完了したジョブの記録はまだありません。";
}

function bookingsOn(date) {
  const end = new Date(date);
  end.setDate(end.getDate() + 1);
  return (dashboard?.reservations || []).filter(
    (r) => r.start < end.getTime() / 1000 && r.end > date.getTime() / 1000,
  );
}

function dateInput(date) {
  const two = (n) => String(n).padStart(2, "0");
  return (
    date.getFullYear() +
    "-" +
    two(date.getMonth() + 1) +
    "-" +
    two(date.getDate()) +
    "T" +
    two(date.getHours()) +
    ":" +
    two(date.getMinutes())
  );
}

function selectDay(date) {
  chosenDay = date;
  month = new Date(date.getFullYear(), date.getMonth(), 1);
  const input = el("reserve-form").elements.start;
  const pick = new Date(date);
  const current = input.value ? new Date(input.value) : new Date();
  pick.setHours(current.getHours(), current.getMinutes());
  input.value = dateInput(pick);
  renderCalendar();
}

function renderCalendar() {
  el("month-title").textContent = month.toLocaleDateString("ja-JP", {
    year: "numeric",
    month: "long",
  });
  const cells = [];
  for (let i = 0; i < month.getDay(); i++) cells.push(node("span"));
  for (let d = 1; ; d++) {
    const date = new Date(month.getFullYear(), month.getMonth(), d);
    if (date.getMonth() !== month.getMonth()) break;
    const bookings = bookingsOn(date),
      btn = node("button", String(d), "day");
    btn.setAttribute(
      "aria-label",
      dayLabel(date) + "、予約 " + bookings.length + "件",
    );
    btn.setAttribute("aria-pressed", String(+date === +chosenDay));
    if (date.toDateString() === new Date().toDateString())
      btn.classList.add("today");
    if (bookings.length) btn.append(node("small", bookings.length + "件"));
    btn.onclick = () => selectDay(date);
    cells.push(btn);
  }
  el("calendar").replaceChildren(...cells);
  el("day-title").textContent = dayLabel(chosenDay);
  const bookings = bookingsOn(chosenDay);
  el("agenda").replaceChildren(
    ...bookings.map((r) => {
      const row = node("div", undefined, "booking");
      row.append(
        node("b", r.nodes),
        node("span", localStamp(r.start) + " – " + localStamp(r.end)),
        node("span", r.own ? "自分の予約" : "予約済み"),
      );
      if (r.own) {
        const button = node("button", "取消");
        button.onclick = async () => {
          if (!confirm("このノード予約を取り消しますか？")) return;
          button.disabled = true;
          try {
            await command("unreserve", { name: r.name });
            await refresh();
          } catch (e) {
            el("booking-message").textContent = e.message;
            button.disabled = false;
          }
        };
        row.append(button);
      }
      return row;
    }),
  );
  if (!bookings.length)
    el("agenda").append(node("p", "この日の予約はありません。", "empty"));
}

function displayDashboard(data) {
  dashboard = data;
  if (currentView === "overview") showNodes(data.nodes);
  if (currentView === "archive") showHistory(data.history, data.logs);
  const select = form.elements.reservation,
    previous = select.value;
  const own = data.reservations.filter(
    (r) => r.own && r.end > Date.now() / 1000,
  );
  const key = JSON.stringify(own);
  if (select.dataset.key !== key) {
    select.replaceChildren(
      new Option("通常のキュー", ""),
      ...own.map(
        (r) => new Option(r.nodes + " · " + localStamp(r.start), r.name),
      ),
    );
    select.value = own.some((r) => r.name === previous) ? previous : "";
    select.dataset.key = key;
  }
  if (currentView === "bookings") renderCalendar();
}

function toggleTerminal(open) {
  el("console").hidden = !open;
  el("toggle-terminal").setAttribute("aria-expanded", String(open));
  if (open && !el("shell").hasAttribute("src"))
    el("shell").src = "/cockpit/@localhost/system/terminal.html";
  (open ? el("hide-terminal") : el("toggle-terminal")).focus();
}

function initDashboard() {
  el("toggle-terminal").onclick = () => toggleTerminal(el("console").hidden);
  el("hide-terminal").onclick = () => toggleTerminal(false);
  document.querySelectorAll("[data-view]").forEach(
    (button) =>
      (button.onclick = () => {
        currentView = button.dataset.view;
        for (const item of document.querySelectorAll("[data-view]")) {
          const active = item === button;
          el(item.dataset.view).hidden = !active;
          item.setAttribute("aria-pressed", String(active));
        }
        if (dashboard) displayDashboard(dashboard);
      }),
  );
  for (const [id, step] of [
    ["prev-month", -1],
    ["next-month", 1],
  ]) {
    el(id).onclick = () =>
      selectDay(new Date(month.getFullYear(), month.getMonth() + step, 1));
  }
  el("today").onclick = () => {
    const today = new Date();
    today.setHours(0, 0, 0, 0);
    selectDay(today);
  };
  el("zone").textContent = Intl.DateTimeFormat().resolvedOptions().timeZone;
  const nextHour = new Date();
  nextHour.setHours(nextHour.getHours() + 1, 0, 0, 0);
  el("reserve-form").elements.start.value = dateInput(nextHour);
  chosenDay = new Date(
    nextHour.getFullYear(),
    nextHour.getMonth(),
    nextHour.getDate(),
  );
  month = new Date(chosenDay.getFullYear(), chosenDay.getMonth(), 1);
  el("reserve-form").onsubmit = async (event) => {
    event.preventDefault();
    if (bookingBusy || !online) return;
    bookingBusy = true;
    updateSubmit();
    const fields = event.target.elements,
      start = new Date(fields.start.value);
    try {
      await command("reserve", {
        node: fields.worker.value,
        start: Math.floor(start.getTime() / 1000),
        minutes: Number(fields.duration.value),
      });
      const date = new Date(start);
      date.setHours(0, 0, 0, 0);
      selectDay(date);
      el("booking-message").textContent = "Slurm に予約を登録しました。";
      await refresh();
    } catch (e) {
      el("booking-message").textContent = e.message;
    } finally {
      bookingBusy = false;
      updateSubmit();
    }
  };
  window.addEventListener("resize", () => {
    if (currentView === "overview" && dashboard) showNodes(dashboard.nodes);
  });
}
