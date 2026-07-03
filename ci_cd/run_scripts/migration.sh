#!/bin/sh


# Скрипт для управления миграциями базы данных с помощью Alembic.
#
# Параметры:
#   $1 - команда: upgrade | downgrade | check
#   $2 - версия миграции (опционально для upgrade, обязательно для downgrade)
#
# Команды:
#   check       - Проверяет, актуальна ли версия базы данных. Если актуальна, возвращает код 0 и пишет в
#   лог "Database is up to date.", иначе - код 1 и "Database is NOT up to date.".

#   upgrade     - Выполняет миграцию до указанной версии. Если версия не указана — до head.
#                 Миграция не выполняется, если база уже на нужной версии.

#   downgrade   - Выполняет откат до указанной версии.
#
# Примеры:
#   ./migration.sh check
#   ./migration.sh upgrade
#   ./migration.sh upgrade b7f3e9e3421a
#   ./migration.sh downgrade b7f3e9e3421a
#
# Скрипт завершает выполнение с ошибкой при возникновении проблем (set -e).


set -e

COMMAND=$1
TARGET_VERSION=$2

export PYTHONPATH="/app/src:$PYTHONPATH"

echo "Migration command: $COMMAND"
echo "Target version: $TARGET_VERSION"

CURRENT_VERSION=$(alembic current | grep -oE '[a-f0-9]{12}' || echo "none")

echo "Current DB version: $CURRENT_VERSION"

if [ "$COMMAND" = "check" ]; then
    if [ "$CURRENT_VERSION" = "$(alembic heads | grep -oE '[a-f0-9]{12}')" ]; then
        echo "Database is up to date."
        exit 0
    else
        echo "Database is NOT up to date."
        exit 1
    fi
fi

if [ "$COMMAND" = "upgrade" ]; then
    if [ -z "$TARGET_VERSION" ]; then
        TARGET_VERSION="head"
    fi

    if [ "$CURRENT_VERSION" = "$TARGET_VERSION" ]; then
        echo "Database is already at target version ($TARGET_VERSION). No migration needed."
        exit 0
    fi

    echo "Running alembic upgrade to $TARGET_VERSION"
    alembic upgrade "$TARGET_VERSION"
    alembic current
    exit 0
fi

if [ "$COMMAND" = "downgrade" ]; then
    if [ -z "$TARGET_VERSION" ]; then
        echo "Target version required for downgrade"
        exit 1
    fi

    echo "Running alembic downgrade to $TARGET_VERSION"
    alembic downgrade "$TARGET_VERSION"
    alembic current
    exit 0
fi

echo "Unknown command: $COMMAND"
exit 1