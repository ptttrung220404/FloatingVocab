import logging
import sys
from logging.handlers import RotatingFileHandler

from app.core.application import run
from app.core.constants import LOG_BACKUPS, LOG_FILENAME, LOG_MAX_BYTES
from app.core.paths import user_data_dir


def setup_logging() -> None:
    """Log to a rotating file next to the user data; also to the console when there is one.
    The packaged .exe is windowed (no console), so the file is the only place errors show up."""
    handlers: list[logging.Handler] = []
    try:
        log_dir = user_data_dir()
        log_dir.mkdir(parents=True, exist_ok=True)
        handlers.append(
            RotatingFileHandler(log_dir / LOG_FILENAME, maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUPS, encoding="utf-8")
        )
    except OSError as exc:
        print(f"File logging unavailable: {exc}", file=sys.stderr or sys.__stderr__)
    if sys.stderr is not None:  # None under pythonw / windowed exe
        handlers.append(logging.StreamHandler())
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", handlers=handlers, force=True
    )

    def log_uncaught(exc_type, exc, tb) -> None:  # also catches exceptions raised inside Qt slots
        logging.getLogger("uncaught").critical("Unhandled exception", exc_info=(exc_type, exc, tb))

    sys.excepthook = log_uncaught


if __name__ == "__main__":
    setup_logging()
    sys.exit(run(sys.argv))
