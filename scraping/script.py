import requests
from bs4 import BeautifulSoup
from fastapi import HTTPException
from config.redisClient import redisClient
from redis.exceptions import RedisError
from datetime import datetime, timedelta

import base64
import json
import re
import models.models as models


def fetch_mawaqit(masjid_id: str):
    WEEK_IN_SECONDS = 604800
    retrieved_data = None

    # 🔁 Cache Redis
    if redisClient is not None:
        try:
            retrieved_data = redisClient.get(masjid_id)
        except RedisError:
            print("Error when reading from cache")

        if retrieved_data:
            cached_data = json.loads(retrieved_data)
            if cached_data.get("mosque_name"):
                return cached_data

    url = f"https://mawaqit.net/fr/{masjid_id}"
    r = requests.get(url)
    soup = BeautifulSoup(r.text, 'html.parser')
    title = soup.title.get_text(' ', strip=True) if soup.title else "<no title>"
    print(f"HTTP {r.status_code} | URL finale: {r.url} | Titre: {title}")

    if r.status_code == 200:
        payload_tag = soup.find('script', id='screen-payload')
        if payload_tag:
            encoded_payload = base64.b64decode(payload_tag.get_text(strip=True))
            key = b'k3Yq9vT2mW8xR4pL7nB1cZ6hJ0sD5fGa'
            decoded_payload = bytes(
                encoded_payload[index]
                ^ encoded_payload[(index - 16) % 16]
                ^ key[(index - 16) % len(key)]
                for index in range(16, len(encoded_payload))
            )
            conf_data = json.loads(decoded_payload.decode('utf-8'))
        else:
            search_string = r'(?:var|let)\s+confData\s*=\s*(.*?);'
            script_tag = soup.find('script', string=re.compile(search_string, re.DOTALL))

            if not script_tag:
                raise HTTPException(status_code=500, detail="confData script not found")

            match = re.search(search_string, script_tag.string, re.DOTALL)

            if not match:
                raise HTTPException(status_code=500, detail="confData not extracted")

            conf_data = json.loads(match.group(1))

        mosque_heading = soup.find('h1')
        conf_data['mosque_name'] = (
            mosque_heading.get_text(' ', strip=True) if mosque_heading else masjid_id
        )

        if redisClient is not None:
            try:
                redisClient.set(masjid_id, json.dumps(conf_data), ex=WEEK_IN_SECONDS)
            except RedisError:
                print("Redis write error")

        return conf_data

    elif r.status_code == 404:
        raise HTTPException(status_code=404, detail=f"{masjid_id} not found")

    else:
        raise HTTPException(status_code=502, detail="Mawaqit request failed")


# ✅ PRAYER TIMES SAFE
def get_prayer_times_of_the_day(masjid_id):
    confData = fetch_mawaqit(masjid_id)

    return _get_prayer_times(confData)


def get_daily_summary(masjid_id):
    conf_data = fetch_mawaqit(masjid_id)
    jumua_times = [
        conf_data.get(key)
        for key in ("jumua", "jumua2", "jumua3")
        if conf_data.get(key)
    ]

    return {
        "mosque_name": conf_data.get("mosque_name", masjid_id),
        "prayer_times": _get_prayer_times(conf_data),
        "jumua_times": jumua_times,
    }


def _get_prayer_times(confData):
    if not confData:
        raise HTTPException(status_code=500, detail="No data")

    times = confData.get("times", [])
    shuruq = confData.get("shuruq")

    if len(times) >= 5:
        prayer_times = [times[0], shuruq, *times[1:5]]
    else:
        now = datetime.now()
        calendar = confData.get("calendar", [])
        prayer_times = (
            calendar[now.month - 1].get(str(now.day), [])
            if len(calendar) >= now.month
            else []
        )

    if len(prayer_times) < 6:
        raise HTTPException(status_code=500, detail="Invalid prayer data")

    prayer_time = models.PrayerTimes(
        fajr=prayer_times[0],
        sunrise=prayer_times[1],
        dohr=prayer_times[2],
        asr=prayer_times[3],
        maghreb=prayer_times[4],
        icha=prayer_times[5]
    )

    return prayer_time.dict()


def get_calendar(masjid_id):
    confData = fetch_mawaqit(masjid_id)
    return confData.get("calendar", [])


def get_month(masjid_id, month_number):
    if month_number < 1 or month_number > 12:
        raise HTTPException(status_code=400, detail="Month must be between 1 and 12")

    confData = fetch_mawaqit(masjid_id)
    calendar = confData.get("calendar", [])

    if not calendar:
        raise HTTPException(status_code=500, detail="Calendar missing")

    month = calendar[month_number - 1]

    return [
        models.PrayerTimes(
            fajr=p[0],
            sunrise=p[1],
            dohr=p[2],
            asr=p[3],
            maghreb=p[4],
            icha=p[5]
        )
        for p in month.values()
    ]


def get_trmnl_data(masjid_id):
    confData = fetch_mawaqit(masjid_id)

    now = datetime.now()
    today_day = str(now.day)
    tomorrow_day = str((now + timedelta(days=1)).day)
    month_index = now.month - 1

    calendar = confData.get("calendar", [])
    iqama_times = confData.get("times", [])
    jumua = confData.get("jumua", "")

    if not calendar:
        raise HTTPException(status_code=500, detail="Calendar missing")

    calendar = calendar[month_index]

    def clean(lst):
        return [h for h in lst if ":" in h]

    raw_today = clean(calendar.get(today_day, []))
    raw_tomorrow = clean(calendar.get(tomorrow_day, []))

    if len(raw_today) < 6 or len(iqama_times) < 5:
        raise HTTPException(status_code=500, detail="Invalid prayer data")

    prayers = ["fajr", "shuruk", "dohr", "asr", "maghreb", "isha"]
    iqama_labels = ["fajr", "dohr", "asr", "maghreb", "isha"]

    today = dict(zip(prayers, raw_today))
    tomorrow = dict(zip(prayers, raw_tomorrow))

    return {
        "today": {k: today.get(k, "") for k in iqama_labels},
        "tomorrow": {k: tomorrow.get(k, "") for k in iqama_labels},
        "shuruk": today.get("shuruk", ""),
        "jumua": jumua,
    }
