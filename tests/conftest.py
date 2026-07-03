"""Конфигурация pytest для тестов Customer Care Agent."""
import sys
from pathlib import Path

# Добавляем src в путь для импортов
src_path = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(src_path))


def pytest_configure(config):
    """Настройка pytest перед запуском тестов."""
    # Регистрируем маркеры
    config.addinivalue_line(
        "markers",
        "integration: mark test as requiring corporate network access"
    )
    config.addinivalue_line(
        "markers",
        "unit: mark test as running locally without external dependencies"
    )
