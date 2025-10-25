from .base import Base, engine
from . import models  # noqa
def create_all():
    Base.metadata.create_all(bind=engine)
