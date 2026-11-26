import logging


class MetadataFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = str(record.msg).replace("\n", " ").replace("\r", " ")
        return True


def configure_logging(level: str = "INFO") -> logging.Logger:
    logger = logging.getLogger("local_ocr")
    logger.setLevel(level)
    logger.propagate = False
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%SZ",
        ))
        handler.addFilter(MetadataFilter())
        logger.addHandler(handler)
    return logger
