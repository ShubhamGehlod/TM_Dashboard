import os
from datetime import date

import streamlit as st
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

SLOTS = [
    "4am-5am", "5am-6am", "6am-7am", "7am-8am", "8am-9am", "9am-10am",
    "10am-11am", "11am-12pm", "12pm-1pm", "1pm-2pm", "2pm-3pm", "3pm-4pm",
    "4pm-5pm", "5pm-6pm", "6pm-7pm", "7pm-8pm", "8pm-9pm", "9pm-10pm",
    "10pm-11pm", "11pm-12am", "12am-1am", "1am-2am", "2am-3am", "3am-4am",
]


@st.cache_resource
def _collection():
    uri = os.getenv("MONGODB_URI") or st.secrets.get("MONGODB_URI")
    name = os.getenv("MONGODB_DB", "tm_dashboard")
    col = MongoClient(uri, serverSelectionTimeoutMS=8000)[name]["days"]
    # Old version keyed entries by day number; that unique index would
    # reject new date-keyed documents (all have day=null), so remove it.
    if "day_1" in col.index_information():
        col.drop_index("day_1")
    col.create_index("date", unique=True, partialFilterExpression={"date": {"$type": "string"}})
    return col


def get_day(d: date) -> dict | None:
    return _collection().find_one({"date": d.isoformat()}, {"_id": 0})


def save_day(d: date, slots: list[dict], happy: str, reason: str) -> None:
    _collection().update_one(
        {"date": d.isoformat()},
        {"$set": {"date": d.isoformat(), "slots": slots, "happy": happy, "reason": reason}},
        upsert=True,
    )


def all_days() -> list[dict]:
    docs = _collection().find({"date": {"$type": "string"}}, {"_id": 0}).sort("date", 1)
    return [{**d, "date": date.fromisoformat(d["date"])} for d in docs]
