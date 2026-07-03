#!/bin/sh


echo "Запуск KAFKA ..."
export PYTHONPATH="/app/src:$PYTHONPATH"

python -m faststream run src.app.server.faststream_kafka_server:app --workers 1 --log-file ${LOG_CONFIG_PATH:=/app/src/config/logging_config.yaml}
