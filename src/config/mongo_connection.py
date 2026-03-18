import os

from pymongo import MongoClient


def get_mongo_connection():
    mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017/")
    mongo_db = os.getenv("MONGO_DATABASE", "parcial")
    client = MongoClient(mongo_uri)
    return client[mongo_db]