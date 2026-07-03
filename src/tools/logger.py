import logging
import re
from os import getenv
from pathlib import Path
import yaml
import logging.config

from config.config import settings

LOGGER = logging.getLogger(name=getenv("MODULE_NAME", "root"))


class SensitiveDataFilter(logging.Filter):

    def __init__(self, name='sensitive_data_filter'):
        super().__init__(name)
        self.name = name
        self.nlen = len(name)

        self.patterns = [re.compile(el) for el in settings.get("SENSITIVE_LOGS_FILTER_REGEXPS", [])]
        self.sensitive_keys = settings.get("SENSITIVE_LOGS_FILTER_KEYS", [])

    def filter(self, record):
        try:
            record.args = self.mask_sensitive_args(record.args)
            record.msg = self.mask_sensitive_msg(record.msg)
            return True

        except Exception as e:
            return False

    def mask_sensitive_args(self, args):
        if isinstance(args, dict):
            new_args = args.copy()
            for key in args.keys():
                if key in self.sensitive_keys:
                    new_args[key] = "******"
                else:
                    # mask sensitive data in dict values
                    new_args[key] = self.mask_sensitive_msg(args[key])
            return new_args
        # when there are multi arg in record.args
        return tuple([self.mask_sensitive_msg(arg) for arg in args])

    def mask_sensitive_msg(self, message):
        # mask sensitive data in multi record.args
        if isinstance(message, dict):
            return self.mask_sensitive_args(message)
        if isinstance(message, str):
            for pattern in self.patterns:
                message = re.sub(pattern, "******", message)
        return message


class RecordDataFilter(logging.Filter):

    def __init__(self, name='record_data_filter'):
        super().__init__(name)
        self.name = name
        self.nlen = len(name)

        self.patterns = [re.compile(el) for el in settings.get("RECORD_LOGS_FILTER_REGEXPS", [])]

    def filter(self, record):
        mess = record.getMessage()
        for pattern in self.patterns:
            if re.match(pattern, mess):
                return False
        return True


def get_loglevel() -> str:
    """Получение текущего уровня логирования модуля.

    :return: уровень логирования в строковом предсталении
    """
    return logging.getLevelName(LOGGER.level)


def loglevel_is_debug() -> bool:
    return LOGGER.level == logging.DEBUG


def get_file_config() -> dict:
    config_path = Path(settings.get("LOG_CONFIG_PATH", "src/config/logging_config.yaml"))
    if not config_path.exists():
        raise Exception(f"{config_path} does not exist")

    config = yaml.safe_load(config_path.open())
    return config


def apply_file_config() -> None:
    config = get_file_config()
    logging.config.dictConfig(config)


def get_root_logger() -> logging.Logger:
    return logging.getLogger()
