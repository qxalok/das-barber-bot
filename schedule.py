from datetime import datetime, timedelta
from database import get_work_intervals, get_booked_slots


def get_available_slots(date, duration_minutes):
    """Возвращает список доступных слотов на дату с учётом длительности услуги."""
    intervals = get_work_intervals(date)
    if not intervals:
        return []

    booked = get_booked_slots(date)
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")
    available = []

    for interval in intervals:
        start = datetime.strptime(f"{date} {interval['start_time']}", "%Y-%m-%d %H:%M")
        end = datetime.strptime(f"{date} {interval['end_time']}", "%Y-%m-%d %H:%M")

        current = start
        while current + timedelta(minutes=duration_minutes) <= end:
            slot_start = current.strftime("%H:%M")
            slot_end = (current + timedelta(minutes=duration_minutes)).strftime("%H:%M")

            # Проверка минимум 2 часа до записи
            if date == today:
                min_allowed = now + timedelta(hours=2)
                if current < min_allowed:
                    current += timedelta(minutes=30)
                    continue

            # Проверка пересечений с существующими записями
            conflict = False
            for booked_start, booked_end in booked:
                bs = datetime.strptime(f"{date} {booked_start}", "%Y-%m-%d %H:%M")
                be = datetime.strptime(f"{date} {booked_end}", "%Y-%m-%d %H:%M")
                se = datetime.strptime(f"{date} {slot_end}", "%Y-%m-%d %H:%M")
                sc = datetime.strptime(f"{date} {slot_start}", "%Y-%m-%d %H:%M")
                # Пересечение если начало слота < конец записи И конец слота > начало записи
                if sc < be and se > bs:
                    conflict = True
                    break

            if not conflict:
                available.append((slot_start, slot_end))

            current += timedelta(minutes=30)

    return available


def get_available_dates(duration_minutes, days_ahead=14):
    """Возвращает даты на которых есть хоть один доступный слот."""
    from database import get_future_work_intervals
    intervals = get_future_work_intervals()
    dates = list(set(i["date"] for i in intervals))
    dates.sort()

    available_dates = []
    for date in dates:
        slots = get_available_slots(date, duration_minutes)
        if slots:
            available_dates.append(date)

    return available_dates


def format_date(date_str):
    """2026-07-15 → Вт, 15 июля"""
    months = {
        1: "января", 2: "февраля", 3: "марта", 4: "апреля",
        5: "мая", 6: "июня", 7: "июля", 8: "августа",
        9: "сентября", 10: "октября", 11: "ноября", 12: "декабря"
    }
    days = {0: "Пн", 1: "Вт", 2: "Ср", 3: "Чт", 4: "Пт", 5: "Сб", 6: "Вс"}
    d = datetime.strptime(date_str, "%Y-%m-%d")
    return f"{days[d.weekday()]}, {d.day} {months[d.month]}"
