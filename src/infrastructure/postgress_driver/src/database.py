from tools.logger import LOGGER as logging
from threading import Lock
from sqlalchemy import create_engine, URL
from sqlalchemy.orm import Session, sessionmaker
from config.config import settings


class DatabaseManager:
    """
    Singleton-класс для управления подключением к базе данных.
    """

    _instance = None
    _lock = Lock()

    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._init_db()
        return cls._instance

    def _init_db(self):
        """Инициализация движка и фабрики сессий."""
        postgres_host = settings.get("POSTGRES_HOST")
        postgres_port = settings.get("POSTGRES_PORT")
        database = settings.get("POSTGRES_DB")

        url = URL.create(
            drivername="postgresql+psycopg2",
            username=settings["POSTGRES_USER"],
            password=settings["POSTGRES_PASSWORD"],
            host=postgres_host,
            port=postgres_port,
            database=database,
            query={
                "sslmode": "verify-full",
                "target_session_attrs": "read-write",
                "options": f"-csearch_path={settings['POSTGRES_SCHEMA']} -c timezone=UTC",
            },
        )
        self.engine = create_engine(
            url,
            connect_args={"sslmode": "allow"},
        )
        self.SessionLocal = sessionmaker(bind=self.engine, expire_on_commit=False)

    def get_session(self) -> Session:
        """Создаёт и возвращает новую сессию базы данных."""
        return self.SessionLocal()


class DatabaseSession:
    """
    Контекстный менеджер для управления сессией базы данных.
    """

    def __enter__(self) -> Session:
        self.session = DatabaseManager().get_session()
        return self.session

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            if exc_type is None:
                self.session.commit()
            else:
                self.session.rollback()
        finally:
            self.session.close()
