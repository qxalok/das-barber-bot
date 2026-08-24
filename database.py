import sqlite3
import os
from datetime import datetime

DB_PATH = "barber.db"


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_conn()
    c = conn.cursor()

    # Клиенты
    c.execute("""
        CREATE TABLE IF NOT EXISTS clients (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            telegram_id INTEGER UNIQUE NOT NULL,
            username TEXT,
            name TEXT NOT NULL,
            phone TEXT NOT NULL,
            is_das INTEGER NOT NULL DEFAULT 0,
            first_haircut_used INTEGER NOT NULL DEFAULT 0,
            total_visits INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
    """)

    # Рабочие интервалы мастера
    c.execute("""
        CREATE TABLE IF NOT EXISTS work_intervals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL
        )
    """)

    # Записи
    c.execute("""
        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            client_id INTEGER NOT NULL,
            service_name TEXT NOT NULL,
            service_price INTEGER NOT NULL,
            service_duration INTEGER NOT NULL,
            date TEXT NOT NULL,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'active',
            discount INTEGER NOT NULL DEFAULT 0,
            referral_by INTEGER,
            created_at TEXT NOT NULL,
            FOREIGN KEY (client_id) REFERENCES clients(id)
        )
    """)

    conn.commit()
    conn.close()


# ========================
# КЛИЕНТЫ
# ========================

def get_client(telegram_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM clients WHERE telegram_id = ?", (telegram_id,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None


def create_client(telegram_id, username, name, phone, is_das):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        INSERT INTO clients (telegram_id, username, name, phone, is_das, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (telegram_id, username, name, phone, is_das, datetime.now().isoformat()))
    conn.commit()
    conn.close()


# ========================
# РАБОЧИЕ ИНТЕРВАЛЫ
# ========================

def add_work_interval(date, start_time, end_time):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        INSERT INTO work_intervals (date, start_time, end_time)
        VALUES (?, ?, ?)
    """, (date, start_time, end_time))
    conn.commit()
    conn.close()


def get_work_intervals(date):
    conn = get_conn()
    c = conn.cursor()
    c.execute("SELECT * FROM work_intervals WHERE date = ? ORDER BY start_time", (date,))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_future_work_intervals():
    conn = get_conn()
    c = conn.cursor()
    today = datetime.now().strftime("%Y-%m-%d")
    c.execute("""
        SELECT * FROM work_intervals
        WHERE date >= ?
        ORDER BY date, start_time
    """, (today,))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def delete_work_interval(interval_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("DELETE FROM work_intervals WHERE id = ?", (interval_id,))
    conn.commit()
    conn.close()


# ========================
# ЗАПИСИ
# ========================

def get_active_appointments_count(client_id):
    conn = get_conn()
    c = conn.cursor()
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")
    time_now = now.strftime("%H:%M")
    c.execute("""
        SELECT COUNT(*) as cnt FROM appointments
        WHERE client_id = ? AND status = 'active'
        AND (date > ? OR (date = ? AND start_time > ?))
    """, (client_id, today, today, time_now))
    row = c.fetchone()
    conn.close()
    return row["cnt"] if row else 0


def get_client_active_appointments(client_id):
    conn = get_conn()
    c = conn.cursor()
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")
    time_now = now.strftime("%H:%M")
    c.execute("""
        SELECT * FROM appointments
        WHERE client_id = ? AND status = 'active'
        AND (date > ? OR (date = ? AND start_time > ?))
        ORDER BY date, start_time
    """, (client_id, today, today, time_now))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_booked_slots(date):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT start_time, end_time FROM appointments
        WHERE date = ? AND status = 'active'
    """, (date,))
    rows = c.fetchall()
    conn.close()
    return [(r["start_time"], r["end_time"]) for r in rows]


def create_appointment(client_id, service_name, service_price, service_duration,
                        date, start_time, end_time, discount=0, referral_by=None):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        INSERT INTO appointments
        (client_id, service_name, service_price, service_duration,
         date, start_time, end_time, discount, referral_by, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (client_id, service_name, service_price, service_duration,
          date, start_time, end_time, discount, referral_by,
          datetime.now().isoformat()))
    conn.commit()
    conn.close()


def get_appointment(appointment_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        SELECT a.*, c.name as client_name, c.username, c.phone, c.is_das, c.telegram_id
        FROM appointments a
        JOIN clients c ON a.client_id = c.id
        WHERE a.id = ?
    """, (appointment_id,))
    row = c.fetchone()
    conn.close()
    return dict(row) if row else None


def cancel_appointment(appointment_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("UPDATE appointments SET status = 'cancelled' WHERE id = ?", (appointment_id,))
    conn.commit()
    conn.close()


def complete_appointment(appointment_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("UPDATE appointments SET status = 'completed' WHERE id = ?", (appointment_id,))
    # Увеличиваем счётчик визитов
    c.execute("""
        UPDATE clients SET total_visits = total_visits + 1
        WHERE id = (SELECT client_id FROM appointments WHERE id = ?)
    """, (appointment_id,))
    conn.commit()
    conn.close()


def noshow_appointment(appointment_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("UPDATE appointments SET status = 'noshow' WHERE id = ?", (appointment_id,))
    conn.commit()
    conn.close()


def reschedule_appointment(appointment_id, new_date, new_start, new_end):
    conn = get_conn()
    c = conn.cursor()
    c.execute("""
        UPDATE appointments SET date = ?, start_time = ?, end_time = ?
        WHERE id = ?
    """, (new_date, new_start, new_end, appointment_id))
    conn.commit()
    conn.close()


def get_today_appointments():
    conn = get_conn()
    c = conn.cursor()
    today = datetime.now().strftime("%Y-%m-%d")
    c.execute("""
        SELECT a.*, c.name as client_name, c.username, c.phone, c.is_das
        FROM appointments a
        JOIN clients c ON a.client_id = c.id
        WHERE a.date = ? AND a.status = 'active'
        ORDER BY a.start_time
    """, (today,))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_future_appointments():
    conn = get_conn()
    c = conn.cursor()
    now = datetime.now()
    today = now.strftime("%Y-%m-%d")
    time_now = now.strftime("%H:%M")
    c.execute("""
        SELECT a.*, c.name as client_name, c.username, c.phone, c.is_das
        FROM appointments a
        JOIN clients c ON a.client_id = c.id
        WHERE a.status = 'active'
        AND (a.date > ? OR (a.date = ? AND a.start_time > ?))
        ORDER BY a.date, a.start_time
    """, (today, today, time_now))
    rows = c.fetchall()
    conn.close()
    return [dict(r) for r in rows]


def mark_first_haircut_used(client_id):
    conn = get_conn()
    c = conn.cursor()
    c.execute("UPDATE clients SET first_haircut_used = 1 WHERE id = ?", (client_id,))
    conn.commit()
    conn.close()
