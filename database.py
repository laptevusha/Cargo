import sqlite3
from pathlib import Path
from datetime import datetime

DB_PATH = Path(__file__).with_name('cargo.db')


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with connect() as conn:
        conn.execute('''
            CREATE TABLE IF NOT EXISTS parcels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                talon_no TEXT,
                car_no TEXT,
                recipient_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                places INTEGER DEFAULT 1,
                route TEXT,
                amount REAL DEFAULT 0,
                comment TEXT,
                status TEXT DEFAULT 'Принята',
                paid INTEGER DEFAULT 0,
                created_at TEXT NOT NULL,
                issued_at TEXT,
                created_by INTEGER,
                issued_by INTEGER
            )
        ''')
        conn.commit()


def create_parcel(data: dict, user_id: int):
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    with connect() as conn:
        cur = conn.execute('''
            INSERT INTO parcels
            (talon_no, car_no, recipient_name, phone, places, route, amount, comment, created_at, created_by)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            data.get('talon_no', '').strip(),
            data.get('car_no', '').strip(),
            data.get('recipient_name', '').strip(),
            data.get('phone', '').strip(),
            int(data.get('places') or 1),
            data.get('route', '').strip(),
            float(str(data.get('amount') or 0).replace(',', '.')),
            data.get('comment', '').strip(),
            now,
            user_id,
        ))
        conn.commit()
        return cur.lastrowid


def search_parcels(query: str, limit: int = 10):
    q = f"%{query.strip()}%"
    with connect() as conn:
        rows = conn.execute('''
            SELECT * FROM parcels
            WHERE CAST(id AS TEXT) LIKE ?
               OR talon_no LIKE ?
               OR car_no LIKE ?
               OR phone LIKE ?
               OR recipient_name LIKE ?
            ORDER BY id DESC
            LIMIT ?
        ''', (q, q, q, q, q, limit)).fetchall()
        return [dict(r) for r in rows]


def get_parcel(parcel_id: int):
    with connect() as conn:
        row = conn.execute('SELECT * FROM parcels WHERE id=?', (parcel_id,)).fetchone()
        return dict(row) if row else None


def mark_paid(parcel_id: int):
    with connect() as conn:
        conn.execute('UPDATE parcels SET paid=1 WHERE id=?', (parcel_id,))
        conn.commit()


def mark_issued(parcel_id: int, user_id: int):
    now = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    with connect() as conn:
        conn.execute('''
            UPDATE parcels
            SET status='Выдана', paid=1, issued_at=?, issued_by=?
            WHERE id=?
        ''', (now, user_id, parcel_id))
        conn.commit()


def today_parcels():
    today = datetime.now().strftime('%Y-%m-%d')
    with connect() as conn:
        rows = conn.execute('''
            SELECT * FROM parcels
            WHERE created_at LIKE ?
            ORDER BY id DESC
        ''', (today + '%',)).fetchall()
        return [dict(r) for r in rows]


def all_parcels():
    with connect() as conn:
        rows = conn.execute('SELECT * FROM parcels ORDER BY id DESC').fetchall()
        return [dict(r) for r in rows]
