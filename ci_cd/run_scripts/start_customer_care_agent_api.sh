#!/bin/sh

echo "Запуск REST API..."
export PYTHONPATH="/app/src:$PYTHONPATH"
python -m uvicorn src.app.server.api_server:customer_care_agent_api --workers 1 --host 0.0.0.0 --port 8891 --log-config=${LOG_CONFIG_PATH:=/app/src/config/logging_config.yaml}
