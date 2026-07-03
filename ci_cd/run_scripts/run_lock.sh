#!/bin/bash

# Список директорий, где нужно выполнить poetry lock

for dir in "$@"; do
  cd "$(dirname "$0")" || break
  echo "🔄 Обновляем lock-файл в: $dir"
  cd "$dir" || continue
  echo "Path: $PWD"
  if [ -f "$PWD/pyproject.toml" ]; then
    poetry lock
    echo "✅ Завершено: $PWD/pyproject.toml"
  else
    echo "⚠️  Файл pyproject.toml не найден в $PWD"
  fi
done
