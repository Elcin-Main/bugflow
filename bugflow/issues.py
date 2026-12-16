"""Операции с проектами, дефектами и журналом изменений."""

import csv
from io import StringIO

from .database import now
from .validation import Problem, choice, field, positive, screenshot

STATUS = {"new": "Новые", "progress": "В работе", "review": "На проверке", "closed": "Закрыты"}
PRIORITY = {"critical": "Критический", "high": "Высокий", "medium": "Средний", "low": "Низкий"}
TEXT = {
    "title": ("Название", 160),
    "steps": ("Шаги воспроизведения", 4000),
    "expected": ("Ожидаемый результат", 2000),
    "actual": ("Фактический результат", 2000),
    "environment": ("Окружение", 250),
}
LABELS = {k: v[0] for k, v in TEXT.items()}
LABELS.update(
    project_id="Проект",
    assignee_id="Исполнитель",
    image="Скриншот",
    priority="Приоритет",
    status="Статус",
)


def project(db, data, project_id=None):
    name = field(data, "name", "Название проекта", 45)
    color = data.get("color", 0)
    if type(color) is not int or color not in range(6):
        raise Problem(422, "Выберите цвет проекта.")
    for row in db.execute("SELECT id,name FROM projects"):
        if row["name"].casefold() == name.casefold() and row["id"] != project_id:
            raise Problem(409, "Проект с таким именем уже существует.")
    if project_id is None:
        project_id = db.execute(
            "INSERT INTO projects(name,color) VALUES(?,?)", (name, color)
        ).lastrowid
    elif not db.execute(
        "UPDATE projects SET name=?,color=? WHERE id=?", (name, color, project_id)
    ).rowcount:
        raise Problem(404, "Проект не найден.")
    return {"id": project_id, "name": name, "color": color}


def delete_project(db, project_id):
    if not db.execute("SELECT id FROM projects WHERE id=?", (project_id,)).fetchone():
        raise Problem(404, "Проект не найден.")
    if db.execute("SELECT 1 FROM bugs WHERE project_id=?", (project_id,)).fetchone():
        raise Problem(409, "Сначала перенесите баги в другой проект.")
    if db.execute("SELECT COUNT(*) FROM projects").fetchone()[0] == 1:
        raise Problem(409, "В рабочей области должен остаться хотя бы один проект.")
    db.execute("DELETE FROM projects WHERE id=?", (project_id,))
    return {"deleted": project_id}


def validate(db, data, existing=None):
    extra = set(data) - set(LABELS) - {"version"}
    if extra:
        raise Problem(422, "Неизвестные поля в запросе.")
    item = {**(existing or {}), **data}
    values = {
        k: field(item, k, label, limit, k != "environment") for k, (label, limit) in TEXT.items()
    }
    for key, table in (("project_id", "projects"), ("assignee_id", "users")):
        value = item.get(key)
        if (value is not None or key == "project_id") and (
            not positive(value)
            or not db.execute(f"SELECT 1 FROM {table} WHERE id=?", (value,)).fetchone()
        ):
            raise Problem(422, f"Проверьте поле «{LABELS[key]}».")
        values[key] = value
    values["priority"] = choice(item.get("priority", "medium"), PRIORITY, "Приоритет")
    values["status"] = choice(item.get("status", "new"), STATUS, "Статус")
    values["image"] = screenshot(item.get("image"))
    return values


def get_bug(db, bug_id, version=None, check=False):
    row = db.execute("SELECT * FROM bugs WHERE id=?", (bug_id,)).fetchone()
    if not row:
        raise Problem(404, "Баг не найден.")
    if check and not positive(version):
        raise Problem(422, "Нужен номер версии карточки.")
    if check and version != row["version"]:
        raise Problem(409, "Карточка уже изменилась. Откройте её заново и проверьте данные.")
    return dict(row)


def event(db, bug_id, user_id, action, date):
    db.execute(
        "INSERT INTO history(bug_id,author_id,action,created) VALUES(?,?,?,?)",
        (bug_id, user_id, action, date),
    )


def create_bug(db, data, uid, date=None):
    values = validate(db, data)
    timestamp = date or now()
    values.update(author_id=uid, created=timestamp, updated=timestamp)
    # Имена столбцов берём только из результата validate и из кода выше.
    columns = ",".join(values)
    placeholders = ",".join("?" for _ in values)
    key = db.execute(
        f"INSERT INTO bugs({columns}) VALUES({placeholders})", tuple(values.values())
    ).lastrowid
    event(db, key, uid, "Создание карточки", timestamp)
    return get_bug(db, key)


def update_bug(db, bug_id, data, uid):
    old = get_bug(db, bug_id, data.get("version"), check=True)
    values = validate(db, data, old)
    changes = {k: v for k, v in values.items() if old[k] != v}
    if not changes:
        return old
    date = now()
    assignments = ", ".join(f"{key}=?" for key in changes)
    cursor = db.execute(
        f"""UPDATE bugs SET {assignments},updated=?,version=version+1
                           WHERE id=? AND version=?""",
        (*changes.values(), date, bug_id, old["version"]),
    )
    if not cursor.rowcount:
        raise Problem(409, "Конфликт версий. Обновите карточку.")
    for key, value in changes.items():
        if key in ("status", "priority", "assignee_id", "project_id"):
            names = STATUS if key == "status" else PRIORITY
            if key in ("assignee_id", "project_id"):
                table = "users" if key == "assignee_id" else "projects"
                names = dict(db.execute(f"SELECT id,name FROM {table}"))
                names[None] = "Не назначен"
            action = f"{LABELS[key]}: {names[old[key]]} → {names[value]}"
        else:
            action = f"Изменено поле «{LABELS[key]}»"
        event(db, bug_id, uid, action, date)
    return get_bug(db, bug_id)


def delete_bug(db, bug_id, data):
    get_bug(db, bug_id, data.get("version"), check=True)
    db.execute("DELETE FROM bugs WHERE id=?", (bug_id,))
    return {"deleted": bug_id}


def details(db, bug_id, uid):
    bug = get_bug(db, bug_id)
    for table in ("comments", "history"):
        bug[table] = [
            dict(r)
            for r in db.execute(f"SELECT * FROM {table} WHERE bug_id=? ORDER BY id", (bug_id,))
        ]
    bug["favorite"] = bool(
        db.execute("SELECT 1 FROM favorites WHERE user_id=? AND bug_id=?", (uid, bug_id)).fetchone()
    )
    return bug


def comment(db, bug_id, data, uid):
    get_bug(db, bug_id)
    body = field(data, "body", "Комментарий", 2000)
    key = db.execute(
        "INSERT INTO comments(bug_id,author_id,body,created) VALUES(?,?,?,?)",
        (bug_id, uid, body, now()),
    ).lastrowid
    return dict(db.execute("SELECT * FROM comments WHERE id=?", (key,)).fetchone())


def favorite(db, bug_id, data, uid):
    get_bug(db, bug_id)
    flag = data.get("favorite")
    if type(flag) is not bool:
        raise Problem(422, "Поле favorite должно быть логическим.")
    if flag:
        db.execute("INSERT OR IGNORE INTO favorites VALUES (?,?)", (uid, bug_id))
    else:
        db.execute("DELETE FROM favorites WHERE user_id=? AND bug_id=?", (uid, bug_id))
    return {"favorite": flag}


def listing(db, uid, filters):
    # Выборка не содержит больших изображений. Они нужны только в карточке.
    sql = """SELECT b.id,b.title,b.project_id,b.assignee_id,b.author_id,b.status,
             b.priority,b.environment,b.created,b.updated,b.version,
             b.image IS NOT NULL AS has_image, f.user_id IS NOT NULL AS favorite,
             (SELECT COUNT(*) FROM comments c WHERE c.bug_id=b.id) AS comment_count
             FROM bugs b LEFT JOIN favorites f ON f.bug_id=b.id AND f.user_id=? WHERE 1=1"""
    args = [uid]
    for key in ("project_id", "assignee_id", "status", "priority", "id"):
        if filters.get(key):
            sql += f" AND b.{key}=?"
            args.append(filters[key])
    if filters.get("favorite") == "1":
        sql += " AND f.user_id IS NOT NULL"
    if filters.get("unassigned") == "1":
        sql += " AND b.assignee_id IS NULL"
    if filters.get("q", "").strip():
        db.create_function("fold", 1, str.casefold)
        sql += """ AND instr(fold(printf('BUG-%03d ', b.id) || b.title || ' ' || b.steps
                  || ' ' || b.environment || ' ' || b.actual || ' ' || b.expected),?)>0"""
        args.append(filters["q"].strip().casefold())
    rows = [dict(r) for r in db.execute(sql + " ORDER BY b.updated DESC,b.id DESC", args)]
    for row in rows:
        row["favorite"] = bool(row["favorite"])
        row["has_image"] = bool(row["has_image"])
    return rows


def workspace(db, uid, filters):
    return {
        "bugs": listing(db, uid, filters),
        "projects": [dict(r) for r in db.execute("SELECT * FROM projects ORDER BY id")],
        "users": [dict(r) for r in db.execute("SELECT id,name,color FROM users ORDER BY id")],
    }


def export_csv(db, uid, filters):
    out = StringIO()
    writer = csv.writer(out, delimiter=";")
    writer.writerow(
        [
            "ID",
            "Название",
            "Проект",
            "Статус",
            "Приоритет",
            "Исполнитель",
            "Шаги",
            "Ожидаемый результат",
            "Фактический результат",
            "Окружение",
            "Автор",
            "Обновлено (UTC)",
        ]
    )
    users = dict(db.execute("SELECT id,name FROM users"))
    projects = dict(db.execute("SELECT id,name FROM projects"))

    def cell(value):
        return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value

    for item in listing(db, uid, filters):
        b = get_bug(db, item["id"])
        writer.writerow(
            map(
                cell,
                [
                    f"BUG-{b['id']:03}",
                    b["title"],
                    projects[b["project_id"]],
                    STATUS[b["status"]],
                    PRIORITY[b["priority"]],
                    users.get(b["assignee_id"], "Не назначен"),
                    b["steps"],
                    b["expected"],
                    b["actual"],
                    b["environment"],
                    users[b["author_id"]],
                    b["updated"],
                ],
            )
        )
    return out.getvalue().encode("utf-8-sig")
