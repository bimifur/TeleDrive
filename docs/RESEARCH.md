# Предварительное исследование от 12 декабря 2026 года

Источники проверены по документации и выборочным исходным файлам. Полный аудит сторонних приложений не выполнялся. Сторонние сервисы хранения не используются. Ссылки на ветви репозиториев могут измениться.

| Решение | Исходники и наблюдения | Вывод |
|---|---|---|
| Telebox | [Сервис](https://github.com/whyrsm/telebox/blob/main/backend/src/telegram/telegram.service.ts) использует GramJS, StringSession, код и Saved Messages. [Схема](https://github.com/whyrsm/telebox/blob/main/backend/prisma/schema.prisma) привязывает дерево и сообщения к PostgreSQL. | Требует переработки хранения. Лицензия на весь проект не подтверждена. |
| UnlimCloudDrop | [app.py](https://github.com/Br8ny/UnlimCloudDrop/blob/main/app.py) содержит Telethon и чтение истории me с limit=1000. [requirements](https://github.com/Br8ny/UnlimCloudDrop/blob/main/requirements.txt) задаёт нижние границы, включая telethon>=1.36. | Ограниченный просмотр истории не решает задачу восстановления. [MIT](https://github.com/Br8ny/UnlimCloudDrop/blob/main/LICENSE.upstream.txt) относится к исходному проекту. |
| Teldrive | [go.mod](https://github.com/tgdrive/teldrive/blob/main/go.mod) содержит gotd/td 0.166.1 и pgx. [Синхронизация каналов](https://github.com/tgdrive/teldrive/blob/main/internal/channels/sync.go) отделена от передачи файлов. | Полезное разделение компонентов. Лицензия на перенос кода не подтверждена. |
| Telegram-Drive | [Cargo.toml](https://github.com/caamer20/Telegram-Drive/blob/HEAD/app/src-tauri/Cargo.toml) использует Grammers с фиксированной ревизией и SQLite. [Команды синхронизации](https://github.com/caamer20/Telegram-Drive/blob/HEAD/app/src-tauri/src/commands/sync.rs) работают с парами локальных путей. | GPLv3. Интересен для будущей упаковки desktop. |
| TeleCloud Go | [Обработчик задач](https://github.com/dabeecao/telecloud-go/blob/HEAD/api/handlers_uploads.go) поддерживает возобновляемые сессии. [База](https://github.com/dabeecao/telecloud-go/blob/HEAD/database/db.go) включает SQLite. | GPLv3. Полезна идея отдельного жизненного цикла передач. |

Дополнительные попытки обращения к NebulaDrive/Telegram-Drive и tgdrive/tgdrive через GitHub API вернули 404. Эти адреса не использованы в решении.

Выбрана собственная реализация на [MTProto](https://core.telegram.org/mtproto) через [Telethon](https://docs.telethon.dev/) 1.46.0 (MIT по метаданным PyPI) и [пользовательский API](https://core.telegram.org/api). Такой клиент может работать со своими приватными каналами и Saved Messages без отдельного бота. Сторонний код перечисленных файловых менеджеров не переносился. Локальная библиотека cryptg 0.6.1 (CC0) ускоряет операции Telethon. Библиотеки зафиксированы в lock-файлах.

[Ограничения файлов](https://core.telegram.org/api/files), [параметры конфигурации](https://core.telegram.org/api/config) и [условия API](https://core.telegram.org/api/terms) проверены перед выбором подхода. Пропускная способность Telegram не гарантирована. Цифры из описаний проектов не приняты за результаты. Для измерения после подключения использовать одинаковый тестовый файл, фиксировать размер, длительность и время ожидания по каждому направлению.
