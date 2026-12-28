import os
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

load_dotenv()                                   # read the .env file
DATABASE_URL = os.getenv("DATABASE_URL")        # MySQL address
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine)        # used to read and save data

class Base(DeclarativeBase):                    # parent of all table classes
    pass

def get_db():                                   # open a connection, close it after use
    with SessionLocal() as db:
        yield db