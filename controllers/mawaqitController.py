from fastapi import APIRouter
from fastapi.encoders import jsonable_encoder
from typing import List

import scraping.script as script
import models.models as models

router = APIRouter(prefix="/api/v1")


@router.get("/", summary="Greetings")
def read_root():
    return {
        "Greetings": "Hello and Welcome to this Api, this api use the mawaqit.net as data source of prayers time."
    }


@router.get("/{masjid_id}/", status_code=200, summary="get today's prayer summary")
def get_daily_summary(masjid_id: str):
    try:
        return script.get_daily_summary(masjid_id)

    except Exception as e:
        return {"error": getattr(e, "detail", str(e))}


@router.get("/{masjid_id}/prayer-times", response_model=models.PrayerTimes)
def get_prayer_times(masjid_id: str):
    try:
        return script.get_prayer_times_of_the_day(masjid_id)
    except Exception as e:
        return {"error": getattr(e, "detail", str(e))}


@router.get("/{masjid_id}/calendar")
def get_year_calendar(masjid_id: str):
    try:
        r = script.get_calendar(masjid_id)
        return {"calendar": r}
    except Exception as e:
        return {"error": getattr(e, "detail", str(e))}


@router.get("/{masjid_id}/calendar/{month_number}", response_model=List[models.PrayerTimes])
def get_month_calendar(masjid_id: str, month_number: int):
    try:
        month_dict = script.get_month(masjid_id, month_number)
        return jsonable_encoder(month_dict)
    except Exception as e:
        return {"error": getattr(e, "detail", str(e))}


@router.get("/{masjid_id}/trmnl")
def get_trmnl_format(masjid_id: str):
    try:
        return script.get_trmnl_data(masjid_id)
    except Exception as e:
        return {"error": getattr(e, "detail", str(e))}
