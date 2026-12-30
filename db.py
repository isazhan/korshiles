import json
from functools import lru_cache
from pathlib import Path

from pymongo import MongoClient


@lru_cache(maxsize=None)
def get_db_handle():
    # Один клиент на процесс: MongoClient сам держит пул соединений
    with open(Path(__file__).resolve().parent / 'dbconfig.json') as f:
        config = json.load(f)['default']
    return MongoClient(config['CLIENT']['host'])[config['NAME']]
