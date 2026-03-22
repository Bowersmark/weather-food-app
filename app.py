import streamlit as st
import requests
import json
import html as htmllib
from anthropic import Anthropic
from dotenv import load_dotenv
from datetime import datetime
import os

load_dotenv()
client = Anthropic()

def clean(text):
    return htmllib.escape(str(text)).replace("\n", " ").strip()

st.set_page_config(page_title="Weather Food Planner", page_icon="🍽️", layout="wide")
st.title("Weather Food Planner")
st.write("Get meal and grocery suggestions based on your 10-day weather forecast.")

# --- Inputs ---
col1, col2 = st.columns(2)
with col1:
    location_input = st.text_input("City or zip code (leave blank for current location)")
with col2:
    zodiac_sign = st.selectbox("Your zodiac sign", [
        "Aries ♈", "Taurus ♉", "Gemini ♊", "Cancer ♋",
        "Leo ♌", "Virgo ♍", "Libra ♎", "Scorpio ♏",
        "Sagittarius ♐", "Capricorn ♑", "Aquarius ♒", "Pisces ♓"
    ])

col3, col4 = st.columns(2)
with col3:
    plan_days = st.radio("Plan length", [7, 10], horizontal=True, format_func=lambda x: f"{x} days")
with col4:
    cuisine_type = st.text_input("Cuisine inspiration (optional)", placeholder="e.g. Italian, Thai, Mexican")

cuisine_day = None
if cuisine_type:
    cuisine_day = st.selectbox(
        "Preferred day of week for that cuisine",
        ["No preference", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    )

# --- Helpers ---
def get_coordinates(location):
    url = f"https://geocoding-api.open-meteo.com/v1/search?name={location}&count=1"
    response = requests.get(url).json()
    if response.get("results"):
        result = response["results"][0]
        return result["latitude"], result["longitude"], result["name"]
    return None

def get_forecast(lat, lon, days):
    url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}"
        f"&daily=temperature_2m_max,temperature_2m_min,precipitation_sum,weathercode"
        f"&temperature_unit=fahrenheit&forecast_days={days}&timezone=auto"
    )
    return requests.get(url).json()

def weather_icon(code):
    if code == 0:
        return "☀️"
    elif code in [1, 2]:
        return "🌤️"
    elif code == 3:
        return "☁️"
    elif code in [45, 48]:
        return "🌫️"
    elif code in [51, 53, 55, 56, 57]:
        return "🌦️"
    elif code in [61, 63, 65, 66, 67]:
        return "🌧️"
    elif code in [71, 73, 75, 77, 85, 86]:
        return "🌨️"
    elif code in [80, 81, 82]:
        return "🌧️"
    elif code in [95, 96, 99]:
        return "⛈️"
    return "🌡️"

def weather_label(code):
    if code == 0:
        return "Clear"
    elif code in [1, 2]:
        return "Partly Cloudy"
    elif code == 3:
        return "Cloudy"
    elif code in [45, 48]:
        return "Foggy"
    elif code in [51, 53, 55, 56, 57]:
        return "Drizzle"
    elif code in [61, 63, 65, 66, 67]:
        return "Rain"
    elif code in [71, 73, 75, 77, 85, 86]:
        return "Snow"
    elif code in [80, 81, 82]:
        return "Showers"
    elif code in [95, 96, 99]:
        return "Thunderstorm"
    return "Unknown"

def temp_color(high):
    if high >= 90:
        return "#ff4d4d"
    elif high >= 75:
        return "#ff9900"
    elif high >= 60:
        return "#ffd700"
    elif high >= 45:
        return "#66ccff"
    else:
        return "#3399ff"

def get_meal_plan(forecast_days, location_name, zodiac, cuisine_type, cuisine_day):
    forecast_text = "\n".join([
        f"{d['label']} ({d['dow']}): High {d['high']}°F, Low {d['low']}°F, {weather_label(d['code'])}, Precipitation {d['precip']}mm"
        for d in forecast_days
    ])

    cuisine_instruction = ""
    if cuisine_type:
        day_hint = f" on a {cuisine_day}" if cuisine_day and cuisine_day != "No preference" else ""
        cuisine_instruction = f"\n- Include at least one {cuisine_type} meal{day_hint}."

    n = len(forecast_days)
    message = client.messages.create(
        model="claude-opus-4-6",
        max_tokens=4000,
        messages=[
            {
                "role": "user",
                "content": f"""Here is a {n}-day weather forecast for {location_name}:

{forecast_text}

The user's zodiac sign is {zodiac}.

Plan their dinners for each day.{cuisine_instruction}

Return a JSON array with exactly {n} objects in this format:
[
  {{
    "day": "the date label exactly as given",
    "meal": "Meal Name",
    "description": "One sentence — why this meal fits the weather.",
    "groceries": ["ingredient 1", "ingredient 2", "ingredient 3", "ingredient 4", "ingredient 5"],
    "fun_fact": "An interesting fact about this meal or a funny weather observation. 1-2 sentences.",
    "horoscope": "A 2-3 sentence horoscope for {zodiac} on this day, loosely tied to the weather or food theme."
  }}
]

Return only the JSON array, no other text."""
            }
        ]
    )
    raw = message.content[0].text.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
    return json.loads(raw.strip())

# --- Main ---
if st.button("Get My Food Plan"):
    with st.spinner("Fetching forecast and building your meal plan..."):
        if location_input:
            coords = get_coordinates(location_input)
            if not coords:
                st.error("Location not found. Please try a different city or zip code.")
                st.stop()
            lat, lon, location_name = coords
        else:
            ip_data = requests.get("https://ipapi.co/json/").json()
            lat = ip_data["latitude"]
            lon = ip_data["longitude"]
            location_name = f"{ip_data['city']}, {ip_data['region']}"

        forecast = get_forecast(lat, lon, plan_days)
        daily = forecast["daily"]

        forecast_days = []
        for i in range(plan_days):
            date_str = daily["time"][i]
            date_obj = datetime.strptime(date_str, "%Y-%m-%d")
            forecast_days.append({
                "label": date_obj.strftime("%A %B %-d"),
                "dow": date_obj.strftime("%A"),
                "high": daily["temperature_2m_max"][i],
                "low": daily["temperature_2m_min"][i],
                "precip": daily["precipitation_sum"][i],
                "code": daily["weathercode"][i],
            })

        meal_plan = get_meal_plan(forecast_days, location_name, zodiac_sign, cuisine_type, cuisine_day)

        st.session_state.forecast_days = forecast_days
        st.session_state.meal_plan = meal_plan
        st.session_state.location_name = location_name
        st.session_state.zodiac_sign = zodiac_sign
        for i in range(plan_days):
            st.session_state[f"making_meal_{i}"] = False

# --- Display ---
if "meal_plan" in st.session_state:
    forecast_days = st.session_state.forecast_days
    meal_plan = st.session_state.meal_plan
    location_name = st.session_state.location_name
    zodiac = st.session_state.zodiac_sign

    st.subheader(f"{len(forecast_days)}-Day Dinner Plan for {location_name}  ·  {zodiac}")

    num_days = len(forecast_days)
    for row in range((num_days + 2) // 3):
        cols = st.columns(3)
        for col_idx in range(3):
            i = row * 3 + col_idx
            if i >= num_days:
                break
            day = forecast_days[i]
            meal = meal_plan[i]
            color = temp_color(day["high"])
            icon = weather_icon(day["code"])
            label = weather_label(day["code"])

            with cols[col_idx]:
                st.markdown(
                    f"""
                    <div style="background-color:{color}22; border-left: 5px solid {color};
                                border-radius:10px; padding:14px; margin-bottom:14px;">
                        <div style="font-weight:bold; font-size:15px; margin-bottom:3px;">
                            {icon} {clean(day['label'])}
                        </div>
                        <div style="font-size:12px; margin-bottom:10px;">
                            {clean(label)} &nbsp;|&nbsp; High: <b>{day['high']}°F</b> &nbsp;|&nbsp; Low: <b>{day['low']}°F</b>
                        </div>
                        <div style="background-color:#6a0dad22; border-left: 3px solid #6a0dad;
                                    border-radius:6px; padding:10px; margin-bottom:10px; font-size:12px;">
                            <div style="font-weight:bold; margin-bottom:3px;">🔮 {clean(zodiac)} Horoscope</div>
                            {clean(meal['horoscope'])}
                        </div>
                        <div style="font-weight:bold; font-size:14px; margin-bottom:4px;">🍽️ {clean(meal['meal'])}</div>
                        <div style="font-size:12px; color:#444; margin-bottom:6px;">{clean(meal['description'])}</div>
                        <div style="font-size:11px; margin-bottom:8px;"><b>Groceries:</b> {clean(', '.join(meal['groceries']))}</div>
                        <div style="background-color:{color}33; border-radius:6px; padding:8px; font-size:11px; font-style:italic;">
                            💡 {clean(meal['fun_fact'])}
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True
                )
                st.checkbox("I'm making this", key=f"making_meal_{i}")

    selected = [
        meal_plan[i] for i in range(num_days)
        if st.session_state.get(f"making_meal_{i}", False)
    ]
    if selected:
        st.subheader("Your Selected Meals & Shopping List")
        for meal in selected:
            st.markdown(f"**{meal['day']} — {meal['meal']}**")
            st.markdown(f"*{meal['description']}*")
            st.markdown(f"Groceries: {', '.join(meal['groceries'])}")
            st.markdown("---")
