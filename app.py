# ============================================================
# 📌 ShiftHOApp - Ticket Dashboard (Flask + SQLite)
# ------------------------------------------------------------
# Backend Server:
# - Handles all routes (tickets, notes, escalation, discussions)
# - Manages SQLite database (tickets.db)
# - Provides APIs for frontend (JS)
#
# Key Features:
# - Ticket tracking (MB / KCRA)
# - Notes & history tracking
# - Escalation management
# - Discussion board
# - CSV export
#
# Real-time Add-on:
# - Tracks active users (no login, name-based session)
#
# How to Run:
#   python app.py
#   Open: http://127.0.0.1:5000
#
# Developed by: Abhilash Gopinathan
# ============================================================

# ---------------- IMPORTS ----------------
# Flask → Web framework used to build the application (routing, request handling, UI rendering)
# render_template_string → Used to render HTML directly from a string instead of separate template files
# request → Handles incoming data (form submissions, JSON requests from frontend)
# redirect → Used to redirect users to another route after actions (e.g., after adding a ticket)
# jsonify → Converts Python data structures into JSON responses for frontend usage
from flask import Flask, render_template, request, redirect, jsonify
# sqlite3 → Lightweight database engine used to store tickets, history, and discussions
import sqlite3
# datetime → Used for timestamps, calculating ticket age, and tracking updates
from datetime import datetime
import os
import psycopg2

# ---------------- APP INITIALIZATION ----------------
# DB → Database file name (SQLite database stored locally)
DB = "tickets.db"

# Create Flask application instance
# This is the main app object used to define routes and run the server
app = Flask(__name__)

# ---------------- DATABASE INITIALIZATION ----------------
# This function ensures all required tables exist before the app starts
# It also applies optimizations like WAL mode and indexing

def get_db_connection():
    DATABASE_URL = os.getenv("DATABASE_URL")

    if DATABASE_URL:
        return psycopg2.connect(DATABASE_URL)
    else:
        return sqlite3.connect("tickets.db")
def init_db():
    with get_db_connection() as conn:
        c = conn.cursor()
        
        # Enable Write-Ahead Logging → improves concurrency & performance
        c.execute("PRAGMA journal_mode=WAL;")
        
        # Main table storing ticket details
        # Each ticket represents an Incident or Task
        c.execute('''CREATE TABLE IF NOT EXISTS tickets (
            ticket_id TEXT PRIMARY KEY,
            description TEXT,
            owner TEXT,
            priority TEXT,
            status_latest TEXT,
            last_note TEXT,
            product TEXT,
            ticket_type TEXT,
            created_at TEXT,
            escalation_id TEXT
        )''')
        
        # Stores all updates for tickets (audit trail)
        # Every note or status change is recorded here
        c.execute('''CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ticket_id TEXT,
            status TEXT,
            note TEXT,
            timestamp TEXT
        )''')
        # ✅ INDEXES improve query performance for large datasets
        c.execute("CREATE INDEX IF NOT EXISTS idx_history_ticket ON history(ticket_id)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_history_timestamp ON history(timestamp)")
        c.execute("CREATE INDEX IF NOT EXISTS idx_tickets_product ON tickets(product)")

        # Stores general discussion notes (sticky notes UI)
        c.execute("""CREATE TABLE IF NOT EXISTS discussions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            note TEXT,
            priority TEXT DEFAULT 'normal',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )""")
        # ✅ Safe migration
        # Safe schema update → adds new column if not already present
        # Prevents crashes when upgrading existing database
        try:
            c.execute("ALTER TABLE tickets ADD COLUMN escalation_id TEXT")
        except:
            pass
init_db()


# ---------------- Routes ----------------
# ---------------- HOME ROUTE ----------------
# Main dashboard page
# - Fetches tickets
# - Groups by product (MB / KCRA)
# - Calculates ticket age (days)
# - Detects stale tickets (>12 hrs no update)
# - Sends data to UI

@app.route('/')
def home():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    grouped = {}
    now_utc = datetime.now(ZoneInfo("UTC"))  # ✅ FIXED

    with get_db_connection() as conn:
        c = conn.cursor()

        rows = c.execute("SELECT * FROM tickets").fetchall()
        counts = {}

        # ✅ BULK history fetch
        history_map = {
            row[0]: row[1]
            for row in c.execute("""
                SELECT ticket_id, MAX(timestamp)
                FROM history
                GROUP BY ticket_id
            """).fetchall()
        }

        for r in rows:
            product = r[6]
            created = datetime.fromisoformat(r[8]).replace(tzinfo=ZoneInfo("UTC"))

            days = (now_utc - created).days

            # ✅ optimized lookup
            last_update = history_map.get(r[0])

            if last_update:
                last_update_time = datetime.fromisoformat(last_update).replace(tzinfo=ZoneInfo("UTC"))
                hours_diff = (now_utc - last_update_time).total_seconds() / 3600
            else:
                hours_diff = 999

            stale = hours_diff > 12

            if product not in grouped:
                grouped[product] = []

            grouped[product].append({
                'id': r[0],
                'desc': r[1],
                'owner': r[2],
                'status': r[4],
                'note': r[5],
                'days': days,
                'ticket_type': r[7],
                'escalation_id': r[9] if len(r) > 9 else '',
                'stale': stale
            })

        # ✅ counts calculation (correct place)
        for product in grouped:
            inc_count = sum(1 for t in grouped[product] if t['ticket_type'] == 'Incident')
            task_count = sum(1 for t in grouped[product] if t['ticket_type'] == 'Task')

            counts[product] = {
                'incident': inc_count,
                'task': task_count
            }

    # ✅ sorting
    for product in grouped:
        grouped[product] = sorted(
            grouped[product],
            key=lambda x: 0 if x.get('ticket_type') == 'Incident' else 1
        )

    # ✅ counts
    mb_count = sum(1 for r in rows if r[6] == 'MB')
    kcra_count = sum(1 for r in rows if r[6] == 'KCRA')

    # ✅ timezone display
    ist_time = now_utc.astimezone(ZoneInfo("Asia/Kolkata"))
    est_time = now_utc.astimezone(ZoneInfo("America/New_York"))

    return render_template(
        "main.html",
        grouped=grouped,
        counts=counts,
        mb_count=mb_count,
        kcra_count=kcra_count,
        ist_time=ist_time.strftime("%d-%b %I:%M %p"),
        est_time=est_time.strftime("%d-%b %I:%M %p")
    )
    

# ---------------- ADD TICKET ----------------
# Handles form submission to create new ticket
# Also inserts initial "Created" entry into history
@app.route('/add', methods=['POST'])
def add():
    data = request.form
    created = data['created_date'] + "T00:00:00"
    escalation_id = data.get('escalation_id', '')

    with get_db_connection() as conn:
        c = conn.cursor()

        try:
            c.execute("INSERT INTO tickets VALUES (?,?,?,?,?,?,?,?,?,?)",
                      (data['ticket_id'], data['description'], data['owner'],
                       data['priority'], data['status'], 'Created',
                       data['product'], data['ticket_type'], created,
                       escalation_id))

            c.execute(
                "INSERT INTO history (ticket_id,status,note,timestamp) VALUES (?,?,?,?)",
                (data['ticket_id'], data['status'], 'Created', datetime.now().isoformat())
            )

        except Exception as e:
            print("Error:", e)

    return redirect('/?msg=added')

@app.route('/resolve/<ticket_id>', methods=['POST'])
def resolve(ticket_id):
    with get_db_connection() as conn:
        c = conn.cursor()

        # delete directly (as per your design)
        c.execute("DELETE FROM tickets WHERE ticket_id=?", (ticket_id,))
        c.execute("DELETE FROM history WHERE ticket_id=?", (ticket_id,))

    return '', 200

# ---------------- DISCUSSION APIs ----------------
# Add discussion note
@app.route('/add_discussion', methods=['POST'])
def add_discussion():
    data = request.json

    with sqlite3.connect(DB) as conn:
        c = conn.cursor()
        c.execute("""
        INSERT INTO discussions (note, priority, created_at, updated_at)
        VALUES (?, ?, datetime('now'), datetime('now'))
        """, (data.get('note'), data.get('priority')))
        conn.commit()

    return '', 200

# Get all discussions
@app.route('/get_discussions')
def get_discussions():
    conn = sqlite3.connect(DB)
    cur = conn.cursor()

    cur.execute("""
    SELECT id, note, priority, created_at, updated_at 
    FROM discussions
    """)
    data = cur.fetchall()

    conn.close()
    return jsonify(data)
    
# Update discussion   
@app.route('/update_discussion', methods=['POST'])
def update_discussion():
    data = request.json

    with sqlite3.connect(DB) as conn:
        c = conn.cursor()
        c.execute("""
            UPDATE discussions 
        SET note=?, updated_at=datetime('now') 
        WHERE id=?
        """, (data.get('note'), data.get('id')))
        conn.commit()

    return '', 200
    
# Delete discussion
@app.route('/delete_discussion/<int:id>', methods=['POST'])
def delete_discussion(id):
    with sqlite3.connect(DB) as conn:
        c = conn.cursor()
        c.execute("DELETE FROM discussions WHERE id=?", (id,))
        conn.commit()

    return '', 200


# ---------------- ADD / UPDATE NOTE ----------------
# Updates latest note in tickets table
# Also inserts entry into history (audit log)
@app.route('/add_note', methods=['POST'])
def add_note():
    data = request.json
    ticket_id = data['id']
    new_note = data['note']

    with get_db_connection() as conn:
        c = conn.cursor()

        # Get current status
        status_row = c.execute(
            "SELECT status_latest FROM tickets WHERE ticket_id=?",
            (ticket_id,)
        ).fetchone()

        current_status = status_row[0] if status_row else ""

        # Get old note
        old = c.execute(
            "SELECT last_note FROM tickets WHERE ticket_id=?",
            (ticket_id,)
        ).fetchone()

        old_note = old[0] if old else ""

        # Only update if changed
        if new_note.strip() != old_note.strip():

            # ✅ Update latest note
            c.execute(
                "UPDATE tickets SET last_note=? WHERE ticket_id=?",
                (new_note, ticket_id)
            )

            # ✅ Insert into history (CORRECT FORMAT)
            c.execute(
                "INSERT INTO history (ticket_id, status, note, timestamp) VALUES (?, ?, ?, ?)",
                (ticket_id, current_status, new_note, datetime.now().isoformat())
            )

        conn.commit()

    return '', 200

# ---------------- UPDATE STATUS ----------------
# Updates ticket status (Pending / In Progress)
@app.route('/update_status', methods=['POST'])
def update_status():
    data = request.json

    with get_db_connection() as conn:
        c = conn.cursor()

        c.execute(
            "UPDATE tickets SET status_latest=? WHERE ticket_id=?",
            (data['status'], data['id'])
        )
        conn.commit()

    return '', 200

# ---------------- VIEW HISTORY ----------------
# Returns all updates of a ticket (used in popup alert)
@app.route('/history/<ticket_id>')
def history(ticket_id):
    with get_db_connection() as conn:
        c = conn.cursor()
        rows = c.execute(
            "SELECT status,note,timestamp FROM history WHERE ticket_id=?",
            (ticket_id,)
        ).fetchall()

    return jsonify([f"{r[2]} | {r[0]} | {r[1]}" for r in rows])
    
@app.route('/notes')
def notes():
    with get_db_connection() as conn:
        c = conn.cursor()
        rows = c.execute("SELECT * FROM tickets").fetchall()

        # 🔹 Separate by product
        products = {"MB": [], "KCRA": []}

        for r in rows:
            product = r[6].upper()
            if product in products:
                products[product].append(r)

        from datetime import datetime
        from zoneinfo import ZoneInfo

        now_ist = datetime.now(ZoneInfo("Asia/Kolkata"))
        now_utc = datetime.now(ZoneInfo("UTC"))

        header = now_ist.strftime("TICKET UPDATE - %d/%m, %I:%M %p IST")
        output = header + "\n" + "="*50 + "\n\n"

        # ✅ SINGLE LOOP (correct structure)
        for product in ["MB", "KCRA"]:
            data = products[product]
            if not data:
                continue

            # 🔥 Clean symmetric header
            output += f"\n\n▶ {product} TICKETS ◀\n" + "-"*40 + "\n"

            # INCIDENTS
            output += "\n[INCIDENTS]\n"
            for r in [x for x in data if x[7] == 'Incident']:
                created = datetime.fromisoformat(r[8]).replace(tzinfo=ZoneInfo("UTC"))
                days = (now_utc - created).days

                note = r[5] if r[5] and r[5] != 'Created' else r[4]
                esc = r[9] if len(r) > 9 and r[9] else ''
                esc_part = f"{esc} - " if esc else ""

                output += f"{r[0]} - {esc_part}{r[1]} [{days}D] :: {note}\n"

            # TASKS
            output += "\n[TASKS]\n"
            for r in [x for x in data if x[7] == 'Task']:
                created = datetime.fromisoformat(r[8]).replace(tzinfo=ZoneInfo("UTC"))
                days = (now_utc - created).days

                note = r[5] if r[5] and r[5] != 'Created' else r[4]
                esc = r[9] if len(r) > 9 and r[9] else ''
                esc_part = f"{esc} - " if esc else ""

                output += f"{r[0]} - {esc_part}{r[1]} [{days}D] :: {note}\n"

        # 🔥 DISCUSSIONS SECTION
        discussions = c.execute("""
            SELECT note, priority, created_at
            FROM discussions
            ORDER BY 
              CASE priority
                WHEN 'urgent' THEN 1
                WHEN 'high' THEN 2
                ELSE 3
              END,
              created_at DESC
        """).fetchall()

        output += "\n\n=== Other Discussion Items ===\n"

        for d in discussions:
            output += f"[{d[1].upper()}] {d[0]} ({d[2]})\n"

    return output.strip()
# ---------------- EXPORT CSV ----------------
# Exports all tickets + history into downloadable CSV file
@app.route('/export_csv')
def export_csv():
    import sqlite3
    from flask import Response

    with sqlite3.connect(DB) as conn:
        conn.create_function("CHAR", 1, lambda x: chr(x))
        c = conn.cursor()

        rows = c.execute("""
            SELECT 
                t.ticket_id,
                t.description,
                t.owner,
                t.product,
                GROUP_CONCAT(
                    '[' || IFNULL(h.timestamp,'') || '] ' || IFNULL(h.note,''),
                    CHAR(10)
                ) as history
            FROM tickets t
            LEFT JOIN history h ON t.ticket_id = h.ticket_id
            GROUP BY t.ticket_id
        """).fetchall()

    def generate():
        yield "Ticket ID,Description,Owner,Product,History\n"
        for r in rows:
            yield ",".join(['"{}"'.format(str(x or "").replace('"','""')) for x in r]) + "\n"

    return Response(generate(),
        mimetype='text/csv',
        headers={"Content-Disposition":"attachment;filename=tickets_history.csv"})
                    

# ---------------- DELETE TICKET ----------------
# Deletes ticket and its full history
@app.route('/delete/<ticket_id>', methods=['POST'])
def delete_ticket(ticket_id):
    with get_db_connection() as conn:
        c = conn.cursor()

        c.execute("DELETE FROM tickets WHERE ticket_id=?", (ticket_id,))
        c.execute("DELETE FROM history WHERE ticket_id=?", (ticket_id,))

    return '', 200
# ---------------- ESCALATED VIEW ----------------
# Export notes only for escalated tickets
@app.route('/notes/escalated')
def escalated_notes():
    with get_db_connection() as conn:
        c = conn.cursor()
        rows = c.execute(
            "SELECT * FROM tickets WHERE escalation_id IS NOT NULL AND escalation_id != ''"
        ).fetchall()

    output = ""
    rows = sorted(rows, key=lambda r: 0 if r[7] == 'Incident' else 1)

    for r in rows:
        note = r[5] if r[5] and r[5] != 'Created' else r[4]
        esc = r[9] if len(r) > 9 else ''

        output += f"{r[0]} - {esc} - {r[1]} :: {note}\n\n"

    return output
# Displays only tickets with escalation_id        
@app.route('/escalated')
def escalated():
    with get_db_connection() as conn:
        c = conn.cursor()
        rows = c.execute(
            "SELECT * FROM tickets WHERE escalation_id IS NOT NULL AND escalation_id != ''"
        ).fetchall()

    data = []
    for r in rows:
        data.append({
            'id': r[0],
            'desc': r[1],
            'owner': r[2],
            'status': r[4],
            'note': r[5],
            'escalation_id': r[9] if len(r) > 9 else ''
        })

    return render_template('esc.html', data=data)
    
@app.route('/update_esc', methods=['POST'])
def update_esc():
    data = request.json

    with get_db_connection() as conn:
        c = conn.cursor()
        c.execute(
            "UPDATE tickets SET escalation_id=? WHERE ticket_id=?",
            (data['esc'], data['id'])
        )
        conn.commit()

    return '', 200

# ---------------- HISTORY MODIFICATION ----------------

# Edit last update
@app.route('/history/edit_last', methods=['POST'])
def edit_last_history():
    data = request.json
    ticket_id = data['id']
    new_note = data['note']

    with get_db_connection() as conn:
        c = conn.cursor()

        row = c.execute("""
            SELECT id FROM history 
            WHERE ticket_id=? 
            ORDER BY timestamp DESC LIMIT 1
        """, (ticket_id,)).fetchone()

        if row:
            c.execute(
                "UPDATE history SET note=? WHERE id=?",
                (new_note, row[0])
            )

            c.execute(
                "UPDATE tickets SET last_note=? WHERE ticket_id=?",
                (new_note, ticket_id)
            )

    return '', 200

# Delete last update    
@app.route('/history/delete_last/<ticket_id>', methods=['POST'])
def delete_last_history(ticket_id):
    with get_db_connection() as conn:
        c = conn.cursor()

        row = c.execute("""
            SELECT id FROM history 
            WHERE ticket_id=? 
            ORDER BY timestamp DESC LIMIT 1
        """, (ticket_id,)).fetchone()

        if row:
            c.execute("DELETE FROM history WHERE id=?", (row[0],))

            last = c.execute("""
                SELECT note FROM history 
                WHERE ticket_id=? 
                ORDER BY timestamp DESC LIMIT 1
            """, (ticket_id,)).fetchone()

            new_note = last[0] if last else 'No update'

            c.execute(
                "UPDATE tickets SET last_note=? WHERE ticket_id=?",
                (new_note, ticket_id)
            )

    return '', 200

# ---------------- APPLICATION ENTRY POINT ----------------

import os

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))