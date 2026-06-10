import argparse
import sys
from urllib.parse import urljoin

import requests


def normalize_base_url(base_url: str) -> str:
    return base_url.rstrip("/") + "/"


def login(session: requests.Session, base_url: str, username: str, password: str) -> None:
    login_url = urljoin(base_url, "login")

    response = session.post(
        login_url,
        data={
            "login": username,
            "password": password,
            "next": base_url,
        },
        allow_redirects=False,
        timeout=30,
    )

    if response.status_code == 401:
        raise RuntimeError("Неверный логин или пароль")

    if response.status_code not in (200, 302, 303):
        raise RuntimeError(
            f"Ошибка авторизации: HTTP {response.status_code}\n{response.text[:500]}"
        )

    # После успешного входа CRM должна установить cookie сессии.
    if not session.cookies:
        raise RuntimeError(
            "Авторизация прошла без cookie. Проверь логин/пароль и AUTH_SESSION_COOKIE."
        )

    print("Авторизация выполнена")


def delete_task(session: requests.Session, base_url: str, task_id: int) -> None:
    delete_url = urljoin(base_url, f"api/call-tasks/{task_id}")

    response = session.delete(delete_url, timeout=30)

    if response.status_code == 401:
        raise RuntimeError("CRM требует авторизацию. Проверь логин/пароль.")

    if response.status_code == 404:
        raise RuntimeError(f"Задача {task_id} не найдена.")

    if response.status_code >= 400:
        raise RuntimeError(
            f"Ошибка удаления: HTTP {response.status_code}\n{response.text[:500]}"
        )

    print("Ответ CRM:")
    print(response.text)
    print(f"Задача {task_id} удалена")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Удаление задачи звонка из Voice CRM через авторизацию"
    )
    parser.add_argument(
        "--base-url",
        default="https://csort-news.ru/crm_call/",
        help="Базовый URL CRM, например https://csort-news.ru/crm_call/",
    )
    parser.add_argument("--login", required=True, help="Логин CRM")
    parser.add_argument("--password", required=True, help="Пароль CRM")
    parser.add_argument("--task-id", required=True, type=int, help="ID задачи для удаления")

    args = parser.parse_args()
    base_url = normalize_base_url(args.base_url)

    with requests.Session() as session:
        # Важно для Windows: requests может брать битые proxy-настройки
        # из переменных окружения HTTP_PROXY/HTTPS_PROXY.
        # Отключаем чтение proxy из окружения.
        session.trust_env = False

        login(session, base_url, args.login, args.password)
        delete_task(session, base_url, args.task_id)

    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Ошибка: {exc}", file=sys.stderr)
        raise SystemExit(1)
