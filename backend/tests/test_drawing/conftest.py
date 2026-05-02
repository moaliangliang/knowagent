import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.db.drawing_models import Base


@pytest.fixture
def session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    s = Session()
    yield s
    s.close()
