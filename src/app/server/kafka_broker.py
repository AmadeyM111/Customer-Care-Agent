import ssl
from typing import Optional
from faststream.kafka import KafkaBroker
from faststream.security import SASLScram512, SASLScram256, SASLPlaintext, BaseSecurity
from config.config import settings
from tools.logger import LOGGER as logging


class FastStreamBrokerSettings:
    """Настройки брокера FastStream с поддержкой различных security protocol"""

    def __init__(self):
        self.broker = self._create_broker()

    def _get_security_protocol(self) -> str:
        """Получает security protocol из настроек"""
        return settings.get("KAFKA_SECURITY_PROTOCOL", "PLAINTEXT").upper()

    def _get_sasl_mechanism(self) -> str:
        """Получает SASL механизм из настроек"""
        return settings.get("KAFKA_SASL_MECHANISM", "PLAIN").upper()

    def _get_ssl_context(self) -> Optional[ssl.SSLContext]:
        """Создает SSL контекст если нужен"""
        ssl_ca_location = settings.get("KAFKA_SSL_CA_LOCATION")
        if not ssl_ca_location:
            return None

        try:
            return ssl.create_default_context(cafile=ssl_ca_location)
        except (FileNotFoundError, ssl.SSLError) as e:
            logging.warning(f"Warning: Failed to create SSL context: {e}")
            return None

    def _create_security(self) -> Optional[BaseSecurity]:
        """Создает объект безопасности на основе настроек"""
        security_protocol = self._get_security_protocol()
        sasl_mechanism = self._get_sasl_mechanism()

        username = settings.get("KAFKA_USERNAME")
        password = settings.get("KAFKA_PASSWORD")

        if security_protocol == "PLAINTEXT":
            return None

        ssl_context = None
        if security_protocol in ["SSL", "SASL_SSL"]:
            ssl_context = self._get_ssl_context()
            if not ssl_context and security_protocol == "SSL": # Если SSL требуется, но контекст не создан
                logging.warning("Warning: SSL protocol requires a valid SSL context, but it could not be created.")
                return None

        if security_protocol == "SSL":
            return BaseSecurity(ssl_context=ssl_context)

        if security_protocol in ["SASL_PLAINTEXT", "SASL_SSL"]:
            if not username or not password:
                logging.warning("Warning: SASL authentication requires username and password")
                return None

            sasl_classes = {
                "SCRAM-SHA-512": SASLScram512,
                "SCRAM-SHA-256": SASLScram256,
                "PLAIN": SASLPlaintext,
            }
            sasl_class = sasl_classes.get(sasl_mechanism)

            if not sasl_class:
                logging.warning(f"Warning: Unsupported SASL mechanism: {sasl_mechanism}")
                return None

            return sasl_class(
                ssl_context=ssl_context,
                username=username,
                password=password,
                use_ssl=security_protocol == "SASL_SSL",
            )

        logging.warning(f"Warning: Unsupported security protocol: {security_protocol}")
        return None

    def _create_broker(self) -> KafkaBroker:
        """Создает брокер с соответствующими настройками безопасности"""
        bootstrap_servers = settings.get("KAFKA_BOOTSTRAP", "localhost:9092")
        if isinstance(bootstrap_servers, str):
            bootstrap_servers = bootstrap_servers.split(",")

        security = self._create_security()

        broker_kwargs = {
            "bootstrap_servers": bootstrap_servers,
            "max_request_size": settings["MAX_KAFKA_REQUEST_SIZE"],
        }
        if security:
            broker_kwargs["security"] = security

        return KafkaBroker(**broker_kwargs)


# Создаем глобальный экземпляр брокера
kafka_broker = FastStreamBrokerSettings().broker
