"use strict";
const $ = (selector) => document.querySelector(selector);
const modal = $("#modal");
const statuses = {
  new: ["Новые", "CircleDashed"],
  progress: ["В работе", "Clock3"],
  review: ["На проверке", "CircleDotDashed"],
  closed: ["Закрыты", "CircleCheck"],
};
const priorities = {
  critical: ["Критический", "CircleAlert"],
  high: ["Высокий", "ChevronsUp"],
  medium: ["Средний", "Equal"],
  low: ["Низкий", "ArrowDown"],
};
const pages = {
  all: ["Все баги", "Layers"],
  mine: ["Мои задачи", "UserRoundCheck"],
  favorite: ["Избранное", "Star"],
  stats: ["Статистика", "ChartNoAxesCombined"],
};
const state = {
  user: null,
  demo: false,
  users: [],
  projects: [],
  bugs: [],
  matches: null,
  query: "",
  page: "all",
  project: null,
  view: localStorage.bfView || "board",
  filters: {},
  showFilters: false,
  current: null,
  image: null,
  online: true,
};
let requestNumber = 0,
  searchTimer,
  toastTimer,
  dragId,
  pictureNumber = 0;
const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch],
  );
const icon = (id, size = 18) =>
  `<svg class="icon" width="${size}" height="${size}" aria-hidden="true"><use href="/icons.svg#${id}"></use></svg>`;
const brand = `<div class="brand"><img src="/mark.svg" alt="" width="34" height="34">BugFlow</div>`;
const code = (id) => "BUG-" + String(id).padStart(3, "0");
const who = (id) => state.users.find((u) => u.id === id);
const project = (id) => state.projects.find((p) => p.id === id);
const date = (value) =>
  new Date(value).toLocaleString("ru-RU", {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
const act = (a, label, glyph, id = "", cls = "ghost", size = 18) =>
  `<button type="button" class="${cls}" data-action="${a}" data-id="${id}" title="${esc(label)}" aria-label="${esc(label)}">${icon(glyph, size)}</button>`;
const options = (entries, current, empty) =>
  (empty ? `<option value="">${esc(empty)}</option>` : "") +
  entries
    .map(
      ([value, name]) =>
        `<option value="${value}" ${String(value) === String(current) ? "selected" : ""}>${esc(name)}</option>`,
    )
    .join("");
const choices = (obj) => Object.entries(obj).map(([v, [text]]) => [v, text]);
const people = () => state.users.map((u) => [u.id, u.name]);
const projects = () => state.projects.map((p) => [p.id, p.name]);

function avatar(person, big = false) {
  const name = person?.name || "Не назначен";
  const initials = person
    ? name
        .split(/\s+/)
        .slice(0, 2)
        .map((s) => s[0])
        .join("")
        .toUpperCase()
    : icon("UserRound", 15);
  return `<span class="avatar tone${person?.color ?? 6} ${big ? "big" : ""}" title="${esc(name)}" aria-label="${esc(name)}">${person ? esc(initials) : initials}</span>`;
}
function priority(p) {
  return `<span class="priority ${p}">${icon(priorities[p][1], 14)}${priorities[p][0]}</span>`;
}
const tag = (p) =>
  `<span class="project-tag"><i class="square tone${p?.color ?? 0}"></i>${esc(p?.name)}</span>`;
function toast(message, error = false) {
  clearTimeout(toastTimer);
  $("#toast").innerHTML = icon(error ? "CircleAlert" : "CircleCheck") + esc(message);
  $("#toast").hidden = false;
  toastTimer = setTimeout(() => ($("#toast").hidden = true), 3500);
}
function report(err) {
  const alert = modal.open ? $("#modal .alert") : $("#auth .alert");
  if (alert) {
    alert.textContent = err.message;
    alert.scrollIntoView({ block: "nearest" });
  } else toast(err.message, true);
}

function online(ok) {
  state.online = ok;
  const el = $("#connection");
  if (el) {
    el.classList.toggle("offline", !ok);
    el.textContent = ok ? "Сервер онлайн" : "Нет соединения";
  }
}
async function api(url, method = "GET", data) {
  let res;
  try {
    res = await fetch("/api/" + url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: data === undefined ? undefined : JSON.stringify(data),
    });
  } catch {
    online(false);
    throw new Error("Сервер недоступен. Проверьте запуск в терминале.");
  }
  online(res.status < 500);
  const body = await res.json();
  if (!res.ok) {
    if (res.status === 401 && state.user) {
      state.user = null;
      modal.close();
      showAuth();
    }
    throw new Error(body.error || "Ошибка сервера");
  }
  return body;
}

function showAuth(register = false) {
  $("#layout").hidden = true;
  $("#auth").hidden = false;
  $("#auth").innerHTML = `<form id="loginForm" class="login" data-mode="${register ? "register" : "login"}">
    ${brand}<h1>${register ? "Новый аккаунт" : "Вход в BugFlow"}</h1>
    <p>Одна рабочая область для всей команды.</p>
    ${register ? '<label>Имя и фамилия<input name="name" autocomplete="name" required maxlength="50"></label>' : ""}
    <label>Электронная почта<input type="email" name="email" required autocomplete="email" maxlength="120"></label>
    <label>Пароль<input type="password" name="password" autocomplete="${register ? "new" : "current"}-password" minlength="8" maxlength="128" placeholder="Минимум 8 символов" required></label>
    <div class="alert" role="alert"></div>
    <button class="primary">${register ? "Зарегистрироваться" : "Войти"}</button>
    <button type="button" class="plain" data-action="${register ? "login" : "register"}">${register ? "Уже есть аккаунт" : "Создать аккаунт"}</button>
    ${state.demo ? '<button type="button" class="secondary" data-action="demo">Открыть демо</button>' : ""}
  </form>`;
}

async function start() {
  const s = await api("session");
  state.demo = s.demo;
  state.user = s.user;
  if (!state.user && state.demo && !localStorage.bfLoggedOut)
    state.user = (await api("demo", "POST", {})).user;
  if (!state.user) return showAuth(!s.demo && !localStorage.bfLoggedOut);
  $("#auth").innerHTML = "";
  $("#auth").hidden = true;
  $("#layout").hidden = false;
  await reload(true);
  if (/^#bug-\d+$/.test(location.hash)) await detail(Number(location.hash.slice(5)));
}

function filterParams() {
  const params = new URLSearchParams(state.filters);
  if (state.page === "mine") params.set("assignee_id", state.user.id);
  if (state.page === "favorite") params.set("favorite", "1");
  if (state.project) params.set("project_id", state.project);
  if (state.query) params.set("q", state.query);
  return params;
}
function visible() {
  const f = state.filters;
  return state.bugs.filter(
    (b) =>
      (state.page !== "mine" || b.assignee_id === state.user.id) &&
      (state.page !== "favorite" || b.favorite) &&
      (!state.project || state.project === b.project_id) &&
      (!f.priority || b.priority === f.priority) &&
      (!f.status || b.status === f.status) &&
      (!f.assignee_id || Number(f.assignee_id) === b.assignee_id) &&
      (!f.unassigned || b.assignee_id === null) &&
      (!f.project_id || Number(f.project_id) === b.project_id) &&
      (!state.matches || state.matches.has(b.id)),
  );
}
async function reload(full = false) {
  const n = ++requestNumber;
  const [data, hits] = await Promise.all([
    api("bugs"),
    state.query ? api("bugs?q=" + encodeURIComponent(state.query)) : null,
  ]);
  if (n !== requestNumber || !state.user) return;
  Object.assign(state, data);
  state.matches = hits ? new Set(hits.bugs.map((b) => b.id)) : null;
  if (state.project && !project(state.project)) {
    state.project = null;
    full = true;
  }
  sidebar();
  if (full) toolbar();
  draw();
}
function sidebar() {
  const counts = {
    all: state.bugs.length,
    mine: state.bugs.filter((b) => b.assignee_id === state.user.id).length,
    favorite: state.bugs.filter((b) => b.favorite).length,
  };
  $("#sidebar").innerHTML =
    `<div class="branding">${brand}${act("menu-close", "Закрыть меню", "X", "", "ghost mobile")}</div>
    <nav>${Object.entries(pages)
      .map(
        ([key, [label, glyph]]) => `
    <button class="nav ${state.page === key && !state.project ? "active" : ""}" data-action="page" data-id="${key}">
    ${icon(glyph, 19)}${label}${counts[key] != null ? `<span>${counts[key]}</span>` : ""}</button>`,
      )
      .join("")}</nav>
    <div class="section-title">Проекты${act("new-project", "Создать проект", "Plus")}</div>
    <div class="projects">${state.projects
      .map(
        (p) => `<div class="nav-project ${state.project === p.id ? "active" : ""}">
      <button data-action="project" data-id="${p.id}" title="${esc(p.name)}">${tag(p)}</button>
      ${act("edit-project", "Настройки проекта", "Ellipsis", p.id)}</div>`,
      )
      .join("")}</div>
    <div class="side-bottom"><button class="nav" data-action="help">${icon("CircleHelp", 19)}Справка</button>
    <div class="account">${avatar(state.user, true)}<div><b>${esc(state.user.name)}</b>
    <small>${state.user.email === "demo@bugflow.test" ? "Демо-аккаунт" : esc(state.user.email)}</small></div>
    ${act("logout", "Выйти из аккаунта", "LogOut")}</div></div>`;
}
function toolbar() {
  const title = state.project ? project(state.project)?.name : pages[state.page][0];
  const stats = state.page === "stats";
  $("#heading").innerHTML = `${act("menu", "Меню", "Menu", "", "ghost mobile", 23)}
    <h1>${esc(title)}</h1><span class="total" id="total"></span>
    <div class="grow"></div><button id="connection" title="Обновить данные" data-action="refresh"></button>
    <button class="primary" data-action="create">${icon("Plus", 20)}<span>Новый баг</span></button>`;
  online(state.online);
  const count = Object.keys(state.filters).length;
  $("#toolbar").innerHTML = `${
    stats
      ? ""
      : `<div class="switch">
    ${[
      ["board", "Columns3", "Доска"],
      ["list", "List", "Список"],
    ]
      .map(
        ([key, glyph, text]) =>
          `<button data-action="view" data-id="${key}" class="${state.view === key ? "selected" : ""}">${icon(glyph, 17)}${text}</button>`,
      )
      .join("")}</div>`
  }
    <div class="grow"></div><div class="search">${icon("Search", 18)}
    <input id="search" type="search" autocomplete="off" placeholder="Поиск багов" aria-label="Поиск багов" value="${esc(state.query)}"><kbd>/</kbd></div>
    <button class="secondary ${state.showFilters || count ? "on" : ""}" data-action="filters" aria-label="Фильтры">${icon("SlidersHorizontal", 17)}<span>Фильтры</span>${count ? ` (${count})` : ""}</button>
    ${act("export", "Скачать CSV", "Download", "", "secondary export")}`;
  $("#filters").hidden = !state.showFilters;
  const pick = (key, entries, label) =>
    `<select aria-label="${label}" data-filter="${key}">${options(entries, state.filters[key] || (key === "assignee_id" && state.filters.unassigned ? "none" : ""), label)}</select>`;
  $("#filters").innerHTML =
    pick("priority", choices(priorities), "Все приоритеты") +
    pick("status", choices(statuses), "Все статусы") +
    (state.page === "mine"
      ? ""
      : pick("assignee_id", [["none", "Без исполнителя"], ...people()], "Все исполнители")) +
    (state.project ? "" : pick("project_id", projects(), "Все проекты")) +
    '<button class="plain" data-action="clear">Сбросить</button>';
}

function star(b) {
  return act(
    "favorite",
    b.favorite ? "Убрать из избранного" : "В избранное",
    "Star",
    b.id,
    "ghost star" + (b.favorite ? " marked" : ""),
    16,
  );
}
function card(b) {
  return `<article class="card" data-action="open" data-id="${b.id}" draggable="true" tabindex="0" aria-label="${code(b.id)} ${esc(b.title)}">
    <div class="card-top"><span>${code(b.id)}</span>${star(b)}</div>
    <h3>${esc(b.title)}</h3>${tag(project(b.project_id))}
    <footer>${priority(b.priority)}<div class="grow"></div>
    ${b.has_image ? icon("Paperclip", 14) : ""}${b.comment_count ? `<span class="comments">${icon("MessageSquare", 14)}${b.comment_count}</span>` : ""}
    ${avatar(who(b.assignee_id))}</footer></article>`;
}
function board(items) {
  return `<div class="board">${Object.entries(statuses)
    .map(([key, [label, glyph]]) => {
      const group = items.filter((b) => b.status === key);
      return `<section class="lane ${key}" data-status="${key}"><div class="lane-head">
      ${icon(glyph, 18)}<h2>${label}</h2><span>${group.length}</span><div class="grow"></div>
      ${act("create", "Добавить баг", "Plus", key, "ghost", 18)}</div>
      ${group.map(card).join("")}
      ${group.length ? "" : `<button class="empty-lane" data-action="create" data-id="${key}">${icon("Plus", 16)}Добавить баг</button>`}
      </section>`;
    })
    .join("")}</div>`;
}
function list(items) {
  return `<div class="table-wrap"><table><thead><tr>${["ID", "Название", "Проект", "Приоритет", "Статус", "Исполнитель", ""].map((v) => `<th>${v}</th>`).join("")}</tr></thead>
  <tbody>${items
    .map(
      (b) => `<tr data-action="open" data-id="${b.id}" tabindex="0">
    <td>${code(b.id)}</td><td>${esc(b.title)}</td><td>${tag(project(b.project_id))}</td><td>${priority(b.priority)}</td>
    <td class="${b.status}">${icon(statuses[b.status][1], 16)} ${statuses[b.status][0]}</td>
    <td>${avatar(who(b.assignee_id))}${esc(who(b.assignee_id)?.name || "Не назначен")}</td><td>${star(b)}</td></tr>`,
    )
    .join("")}</tbody></table></div>`;
}
function statistics(items) {
  const group = (key, title, entries) =>
    `<section class="panel"><h2>${title}</h2>${entries
      .map(([value, label], i) => {
        const total = items.filter((b) => b[key] === value).length;
        return `<div class="bar tone${i % 6}"><p>${esc(label)}<b>${total}</b></p>
      <div><i style="width:${(100 * total) / items.length}%"></i></div></div>`;
      })
      .join("")}</section>`;
  const closed = items.filter((b) => b.status === "closed").length;
  return `<div class="stats"><section class="summary"><b>${Math.round((100 * closed) / items.length)}%</b>
    <span>Закрыто ${closed} из ${items.length} багов</span></section>
    ${group("status", "По статусам", choices(statuses))}${group("priority", "По приоритетам", choices(priorities))}
    ${group("project_id", "По проектам", projects())}${group("assignee_id", "По исполнителям", [[null, "Без исполнителя"], ...people()])}</div>`;
}
function draw() {
  const items = visible();
  $("#total").textContent = items.length;
  const work = $("#work"),
    left = work.firstElementChild?.scrollLeft || 0;
  const filtered = state.query || Object.keys(state.filters).length;
  if (!items.length && (filtered || state.page !== "all")) {
    work.innerHTML = `<div class="empty">${icon("Search", 30)}<h2>Пока нет багов</h2>
      <button class="plain" data-action="${filtered ? "clear" : "page"}" data-id="all">${filtered ? "Сбросить поиск и фильтры" : "Показать все баги"}</button></div>`;
  } else
    work.innerHTML =
      state.page === "stats" ? statistics(items) : state.view === "board" ? board(items) : list(items);
  if (work.firstElementChild) work.firstElementChild.scrollLeft = left;
}
// Диалоги карточки, проекта и справки.
function dialog(title, html, actions = "", cls = "") {
  modal.className = cls;
  modal.innerHTML = `<div class="modal-head"><h2>${esc(title)}</h2><div class="grow"></div>${actions}
    ${act("close", "Закрыть", "X", "", "ghost", 21)}</div>
    <div class="alert" role="alert"></div>${html}`;
  if (!modal.open) modal.showModal();
  modal.scrollTop = 0;
}
function closeDialog() {
  modal.close();
  state.current = null;
  if (location.hash.startsWith("#bug-")) history.replaceState(null, "", location.pathname);
}
function formEnd(label) {
  return `<div class="form-end"><button type="button" class="secondary" data-action="close">Отмена</button>
    <button class="primary" type="submit">${label}</button></div>`;
}
function drawImage() {
  const box = $("#attachment");
  if (!box) return;
  box.innerHTML = state.image
    ? `<div class="preview"><img src="${esc(state.image)}" alt="Скриншот">
    ${act("remove-image", "Удалить скриншот", "Trash2")}</div>`
    : `<label class="upload">${icon("ImagePlus")}Прикрепить скриншот
    <small>PNG или JPEG до 2 МБ</small><input type="file" id="image" accept="image/png,image/jpeg"></label>`;
}
function bugForm(b = null, status = "new") {
  state.current = b;
  state.image = b?.image ?? null;
  ++pictureNumber;
  const text = (name, label, max, placeholder) =>
    `<label>${label}<textarea name="${name}" required maxlength="${max}" placeholder="${placeholder}">${esc(b?.[name])}</textarea></label>`;
  const currentProject = b?.project_id || state.project || state.filters.project_id;
  const assignee = b ? b.assignee_id : state.page === "mine" ? state.user.id : state.filters.assignee_id;
  dialog(
    b ? `Изменить ${code(b.id)}` : "Новый баг",
    `<form id="bugForm" class="form">
    <label>Название<input name="title" maxlength="160" placeholder="Кратко опишите проблему" required value="${esc(b?.title)}" autofocus></label>
    <div class="pair"><label>Проект<select name="project_id">${options(projects(), currentProject)}</select></label>
    <label>Исполнитель<select name="assignee_id">${options(people(), assignee, "Не назначен")}</select></label></div>
    <div class="pair"><label>Приоритет<select name="priority">${options(choices(priorities), b?.priority || state.filters.priority || "medium")}</select></label>
    <label>Статус<select name="status">${options(choices(statuses), b?.status || status)}</select></label></div>
    ${text("steps", "Шаги воспроизведения", 4000, "1. Открыть страницу…")}
    <div class="pair">${text("expected", "Ожидаемый результат", 2000, "Что должно произойти?")}
    ${text("actual", "Фактический результат", 2000, "Что произошло?")}</div>
    <label>Окружение<input name="environment" maxlength="250" placeholder="ОС, браузер, версия приложения" value="${esc(b?.environment)}"></label>
    <div id="attachment"></div>${formEnd(b ? "Сохранить" : "Создать баг")}</form>`,
  );
  drawImage();
  $("#bugForm input").focus();
}
function projectForm(p) {
  dialog(
    p ? "Настройки проекта" : "Новый проект",
    `<form class="form" id="projectForm" data-id="${p?.id || ""}">
    <label>Название проекта<input name="name" required maxlength="45" autofocus value="${esc(p?.name)}"></label>
    <fieldset><legend>Цвет</legend><div class="colors">${[0, 1, 2, 3, 4, 5]
      .map(
        (i) => `<label class="tone${i}">
    <input type="radio" name="color" aria-label="Цвет ${i + 1}" value="${i}" ${i === (p?.color ?? 0) ? "checked" : ""}>
    ${icon("Check", 16)}</label>`,
      )
      .join("")}</div></fieldset>
    ${p ? `<button type="button" class="plain danger" data-action="delete-project" data-id="${p.id}">Удалить проект</button>` : ""}
    ${formEnd(p ? "Сохранить" : "Создать проект")}</form>`,
    "",
    "small",
  );
}
async function detail(id, tab = "comments") {
  const b = await api("bugs/" + id);
  state.current = b;
  history.replaceState(null, "", "#bug-" + id);
  const info = (title, value) => `<section class="info"><h4>${title}</h4><p>${esc(value)}</p></section>`;
  const discussion = tab === "comments";
  const timeline = b[tab]
    .map(
      (row) => `<div class="entry">${avatar(who(row.author_id))}
    <div><b>${esc(who(row.author_id)?.name)}</b><small>${date(row.created)}</small>
    <p>${esc(row.body || row.action)}</p></div></div>`,
    )
    .join("");
  dialog(
    code(b.id),
    `<div class="details">
    <h1>${esc(b.title)}</h1>
    <div class="meta">${tag(project(b.project_id))}${priority(b.priority)}
    <select aria-label="Сменить статус" id="status">${options(choices(statuses), b.status)}</select></div>
    <div class="owner">${avatar(who(b.assignee_id))}${esc(who(b.assignee_id)?.name || "Не назначен")}
    <span>Автор · ${esc(who(b.author_id)?.name)}</span></div>
    ${info("Шаги воспроизведения", b.steps)}
    <div class="pair">${info("Ожидаемый результат", b.expected)}${info("Фактический результат", b.actual)}</div>
    ${b.environment ? info("Окружение", b.environment) : ""}
    ${b.image ? `<img class="shot" alt="Скриншот бага" src="${esc(b.image)}">` : ""}
    <div class="tabs"><button class="${discussion ? "active-tab" : ""}" data-action="comments">Комментарии (${b.comments.length})</button>
    <button class="${discussion ? "" : "active-tab"}" data-action="history">История (${b.history.length})</button></div>
    ${timeline || '<p class="muted">Комментариев пока нет</p>'}
    ${
      discussion
        ? `<form id="commentForm"><input name="body" placeholder="Добавить комментарий" maxlength="2000" required aria-label="Комментарий">
    <button class="primary" title="Отправить" aria-label="Отправить">${icon("Send", 17)}</button></form>`
        : ""
    }
    </div>`,
    star(b) +
      act("copy", "Скопировать ссылку", "Link2") +
      act("edit", "Изменить баг", "Pencil") +
      act("delete", "Удалить баг", "Trash2", "", "ghost danger"),
  );
}
function help() {
  dialog(
    "Как работать в BugFlow",
    `<div class="details help">
    <h3>Создание бага</h3><p>Нажмите «Новый баг» или клавишу N. Укажите шаги, ожидаемый и фактический результат. Можно добавить один скриншот.</p>
    <h3>Работа команды</h3><p>Перетащите карточку в другую колонку или смените статус внутри неё. Обсуждение и история доступны внизу карточки.</p>
    <h3>Поиск и отчёты</h3><p>Клавиша / переводит в поиск. Фильтры действуют на доску, список и выгрузку CSV. Нажмите на индикатор сервера, чтобы обновить данные.</p>
    <h3>Аккаунты</h3><p>У всех участников общей базы есть доступ ко всем проектам и багам. Избранное у каждого своё. Чтобы войти под другим именем, выйдите через кнопку рядом с профилем.</p>
    </div>`,
    "",
    "small",
  );
}
function resetFilters() {
  clearTimeout(searchTimer);
  state.filters = {};
  state.query = "";
  state.matches = null;
  state.showFilters = false;
}
async function navigate(page, projectId = null) {
  state.page = page;
  state.project = projectId;
  resetFilters();
  $("#layout").classList.remove("menu-open");
  await reload(true);
}
async function changeStatus(b, status, opened = false) {
  if (!b || b.status === status) return;
  try {
    await api("bugs/" + b.id, "PATCH", { status, version: b.version });
    toast("Статус обновлён");
    if (opened) await detail(b.id, "history");
  } catch (e) {
    if ($("#status")) $("#status").value = b.status;
    throw e;
  } finally {
    await reload();
  }
}

async function action(el) {
  const a = el.dataset.action,
    key = el.dataset.id,
    id = Number(key),
    b = state.current;
  switch (a) {
    case "menu":
      $("#layout").classList.add("menu-open");
      break;
    case "menu-close":
      $("#layout").classList.remove("menu-open");
      break;
    case "page":
      return navigate(key);
    case "project":
      return navigate("all", id);
    case "new-project":
      return projectForm();
    case "edit-project":
      return projectForm(project(id));
    case "delete-project":
      if (confirm("Удалить пустой проект?")) {
        await api("projects/" + id, "DELETE", {});
        closeDialog();
        await navigate("all");
        toast("Проект удалён");
      }
      break;
    case "refresh":
      await reload(true);
      toast("Данные обновлены");
      break;
    case "help":
      return help();
    case "filters":
      state.showFilters = !state.showFilters;
      toolbar();
      break;
    case "clear":
      resetFilters();
      await reload(true);
      break;
    case "view":
      localStorage.bfView = state.view = key;
      toolbar();
      draw();
      break;
    case "export":
      location.href = "/api/export.csv?" + filterParams();
      break;
    case "open":
      return detail(id);
    case "create":
      return bugForm(null, key || state.filters.status || "new");
    case "edit":
      return bugForm(b);
    case "close":
      return closeDialog();
    case "comments":
    case "history":
      return detail(b.id, a);
    case "favorite": {
      const row = modal.open ? b : state.bugs.find((item) => item.id === id);
      const value = await api(`bugs/${id}/favorite`, "PUT", { favorite: !row.favorite });
      if (modal.open && b) {
        b.favorite = value.favorite;
        el.outerHTML = star(b);
      }
      await reload();
      break;
    }
    case "copy":
      if (navigator.clipboard) {
        await navigator.clipboard.writeText(location.href);
        el.innerHTML = icon("Check");
        setTimeout(() => (el.innerHTML = icon("Link2")), 1400);
      } else prompt("Скопируйте ссылку", location.href);
      break;
    case "remove-image":
      ++pictureNumber;
      state.image = null;
      drawImage();
      break;
    case "delete":
      if (confirm(`Удалить ${code(b.id)} вместе с комментариями и историей?`)) {
        await api("bugs/" + b.id, "DELETE", { version: b.version });
        closeDialog();
        await reload();
        toast("Баг удалён");
      }
      break;
    case "register":
    case "login":
      showAuth(a === "register");
      break;
    case "demo":
      await api("demo", "POST", {});
      delete localStorage.bfLoggedOut;
      await start();
      break;
    case "logout":
      await api("logout", "POST", {});
      localStorage.bfLoggedOut = "1";
      location.replace("/");
      break;
  }
}
async function submit(form) {
  const data = Object.fromEntries(new FormData(form));
  if (form.id === "loginForm") {
    await api(form.dataset.mode, "POST", data);
    delete localStorage.bfLoggedOut;
    await start();
  } else if (form.id === "projectForm") {
    const id = form.dataset.id;
    data.color = Number(data.color);
    const p = await api(id ? "projects/" + id : "projects", id ? "PATCH" : "POST", data);
    closeDialog();
    await navigate("all", p.id);
    toast(id ? "Проект обновлён" : "Проект создан");
  } else if (form.id === "bugForm") {
    const b = state.current;
    data.project_id = Number(data.project_id);
    data.assignee_id = Number(data.assignee_id) || null;
    data.image = state.image;
    if (b) data.version = b.version;
    const saved = await api(b ? "bugs/" + b.id : "bugs", b ? "PATCH" : "POST", data);
    closeDialog();
    await reload();
    if (!visible().some((row) => row.id === saved.id)) await navigate("all");
    toast(code(saved.id) + (b ? " сохранён" : " создан"));
    if (b) await detail(saved.id);
  } else if (form.id === "commentForm") {
    const id = state.current.id;
    await api(`bugs/${id}/comments`, "POST", data);
    await reload();
    await detail(id);
    $("#commentForm input").focus();
  }
}

document.addEventListener("click", (event) => {
  const el = event.target.closest("[data-action]");
  if (el) action(el).catch(report);
});
modal.addEventListener("cancel", (e) => {
  e.preventDefault();
  closeDialog();
});
modal.addEventListener("click", (e) => {
  if (e.target !== modal) return;
  const r = modal.getBoundingClientRect();
  if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) closeDialog();
});
document.addEventListener("submit", (event) => {
  event.preventDefault();
  const button = event.submitter;
  if (button) button.disabled = true;
  submit(event.target)
    .catch(report)
    .finally(() => {
      if (button) button.disabled = false;
    });
});
document.addEventListener("input", (event) => {
  if (event.target.id !== "search") return;
  state.query = event.target.value.trim();
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => reload().catch(report), 160);
});
document.addEventListener("change", (event) => {
  const el = event.target,
    key = el.dataset.filter;
  if (key) {
    delete state.filters[key];
    if (key === "assignee_id") delete state.filters.unassigned;
    if (el.value === "none") state.filters.unassigned = "1";
    else if (el.value) state.filters[key] = el.value;
    toolbar();
    draw();
  } else if (el.id === "status") changeStatus(state.current, el.value, true).catch(report);
  else if (el.id === "image") {
    const file = el.files[0];
    if (!file) return;
    if (file.size > 2 * 1024 * 1024 || !["image/png", "image/jpeg"].includes(file.type)) {
      el.value = "";
      return report(new Error("Выберите PNG или JPEG размером до 2 МБ."));
    }
    const token = ++pictureNumber,
      reader = new FileReader(),
      button = $("#bugForm button[type=submit]");
    button.disabled = true;
    reader.onloadend = () => {
      button.disabled = false;
      if (pictureNumber !== token) return;
      if (!reader.result) return report(new Error("Не удалось прочитать файл."));
      state.image = reader.result;
      drawImage();
    };
    reader.readAsDataURL(file);
  }
});
document.addEventListener("keydown", (event) => {
  if (
    modal.open ||
    !state.user ||
    event.ctrlKey ||
    event.altKey ||
    event.metaKey ||
    event.target.matches("input,textarea,select")
  )
    return;
  if (event.key === "Escape") $("#layout").classList.remove("menu-open");
  if (event.key === "/") {
    event.preventDefault();
    $("#search").focus();
  }
  if (event.code === "KeyN") {
    event.preventDefault();
    bugForm();
  }
  if (event.key === "Enter" && event.target.matches("[data-action=open]")) event.target.click();
});

// Перетаскивание использует тот же запрос PATCH, что и смена статуса в карточке.
document.addEventListener("dragstart", (e) => {
  const card = e.target.closest(".card");
  if (!card) return;
  dragId = Number(card.dataset.id);
  e.dataTransfer.setData("text/plain", String(dragId));
  e.dataTransfer.effectAllowed = "move";
  card.classList.add("dragging");
});
function clearDrag() {
  document.querySelectorAll(".drop,.dragging").forEach((el) => el.classList.remove("drop", "dragging"));
  dragId = null;
}
document.addEventListener("dragover", (e) => {
  const lane = e.target.closest(".lane");
  if (!dragId || !lane) return;
  e.preventDefault();
  document.querySelectorAll(".drop").forEach((el) => el.classList.remove("drop"));
  lane.classList.add("drop");
});
document.addEventListener("drop", (e) => {
  const lane = e.target.closest(".lane");
  if (!dragId || !lane) return;
  e.preventDefault();
  const b = state.bugs.find((row) => row.id === dragId);
  clearDrag();
  changeStatus(b, lane.dataset.status).catch(report);
});
document.addEventListener("dragend", clearDrag);
setInterval(() => {
  if (state.user && !document.hidden) api("health").catch(() => online(false));
}, 20000);
start().catch((e) => {
  if (!state.user) showAuth();
  report(e);
});
