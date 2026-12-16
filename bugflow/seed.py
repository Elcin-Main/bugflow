"""Демонстрационные данные добавляются один раз при создании базы."""

from datetime import datetime, timedelta, timezone

from .accounts import DEMO_EMAIL
from .issues import STATUS, create_bug, event


def seed(db):
    db.executemany(
        "INSERT INTO users(name,email,color) VALUES(?,?,?)",
        [
            ("Алексей Орлов", DEMO_EMAIL, 0),
            ("Анна Волкова", "anna@bugflow.test", 1),
            ("Илья Соколов", "ilya@bugflow.test", 2),
            ("Мария Белова", "maria@bugflow.test", 3),
            ("Денис Ким", "denis@bugflow.test", 4),
        ],
    )
    db.executemany(
        "INSERT INTO projects(name,color) VALUES(?,?)",
        [("Веб-магазин", 0), ("Мобильное приложение", 1), ("API сервиса", 2)],
    )
    items = [
        (
            "Не обновляется фото профиля",
            2,
            4,
            "low",
            "closed",
            "Android 14",
            "Выбрать новое фото в профиле. Сохранить изменения.",
            "Виден новый аватар.",
            "Отображается прежнее фото.",
        ),
        (
            "В отчёте повторяются заказы",
            3,
            5,
            "high",
            "closed",
            "API v2",
            "Запросить отчёт за неделю с возвратами.",
            "Один заказ на строку.",
            "Одна запись появляется дважды.",
        ),
        (
            "Съезжает кнопка «Купить»",
            1,
            2,
            "low",
            "review",
            "Safari, 390 px",
            "Открыть товар с длинным названием.",
            "Кнопка видна целиком.",
            "Часть кнопки за краем экрана.",
        ),
        (
            "Поиск не учитывает кириллицу",
            1,
            1,
            "medium",
            "progress",
            "Firefox, Windows 11",
            "Ввести «КНИГА» при наличии товара «Книга».",
            "Книга есть в выдаче.",
            "Список пуст.",
        ),
        (
            "Некорректная дата доставки",
            1,
            None,
            "low",
            "new",
            "Chrome, UTC+3",
            "Оформить заказ после полуночи.",
            "Доставка завтра.",
            "Доставка назначена на вчера.",
        ),
        (
            "Пагинация пропускает записи",
            3,
            3,
            "medium",
            "review",
            "API v2",
            "Поочерёдно запросить две страницы каталога.",
            "Все позиции идут подряд.",
            "Пропущен один товар.",
        ),
        (
            "Не приходят push-уведомления",
            2,
            4,
            "medium",
            "progress",
            "iOS 18",
            "Разрешить уведомления. Изменить статус заказа.",
            "Приходит одно уведомление.",
            "Уведомления нет.",
        ),
        (
            "Неверная сумма после скидки",
            1,
            1,
            "high",
            "new",
            "Chrome, Windows 11",
            "Добавить товар за 1 000 ₽. Применить скидку 10%.",
            "Итоговая сумма 900 ₽.",
            "Корзина показывает 990 ₽.",
        ),
        (
            "Письмо подтверждения приходит дважды",
            3,
            5,
            "medium",
            "closed",
            "API v2",
            "Один раз запросить подтверждение почты.",
            "В ящике одно письмо.",
            "Приходят два письма.",
        ),
        (
            "Сбрасываются фильтры каталога",
            1,
            2,
            "medium",
            "review",
            "Safari, macOS",
            "Выбрать размер. Открыть товар и вернуться.",
            "Размер сохранён.",
            "Снова выбраны все размеры.",
        ),
        (
            "Ошибка 500 при загрузке файла",
            3,
            3,
            "high",
            "progress",
            "API v2, PNG 1 МБ",
            "Отправить PNG в форму профиля.",
            "Ответ 201 со ссылкой.",
            "Сервер возвращает 500.",
        ),
        (
            "Приложение вылетает при входе",
            2,
            2,
            "critical",
            "new",
            "Android 14, сборка 2.4.1",
            "1. Открыть приложение.\n2. Ввести верные данные.\n3. Нажать «Войти».",
            "Открывается главная страница.",
            "Приложение закрывается без сообщения.",
        ),
    ]
    comments = {
        12: ["Повторяется на двух устройствах.", "На iOS вход работает."],
        11: ["Проверяю обработчик загрузки."],
        10: ["Исправление в тестовой сборке."],
        9: ["Повторная отправка устранена.", "Проверка пройдена."],
        8: ["Без скидки сумма правильная."],
        6: ["Добавлен тест для второй страницы."],
        2: ["Проверено на тестовой базе."],
    }
    current = datetime.now(timezone.utc)
    for i, (title, project, owner, priority, status, env, steps, expected, actual) in enumerate(
        items, 1
    ):
        date = current - timedelta(hours=(12 - i) * 4 + 1)
        fields = {
            "title": title,
            "project_id": project,
            "assignee_id": owner,
            "priority": priority,
            "environment": env,
            "steps": steps,
            "expected": expected,
            "actual": actual,
        }
        bug = create_bug(db, fields, 1, (date - timedelta(hours=2)).isoformat())
        if status != "new":
            event(db, bug["id"], owner, "Статус: Новые → " + STATUS[status], date.isoformat())
            db.execute(
                "UPDATE bugs SET status=?,updated=?,version=2 WHERE id=?",
                (status, date.isoformat(), bug["id"]),
            )
        for n, body in enumerate(comments.get(i, [])):
            db.execute(
                "INSERT INTO comments(bug_id,author_id,body,created) VALUES(?,?,?,?)",
                (i, 1 if n else owner or 1, body, (date + timedelta(minutes=n + 1)).isoformat()),
            )
    db.executemany("INSERT INTO favorites VALUES (1,?)", [(12,), (6,)])
