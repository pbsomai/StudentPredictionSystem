import sqlite3

con = sqlite3.connect("database.db")
cur = con.cursor()

# USERS TABLE
cur.execute("""
CREATE TABLE IF NOT EXISTS users(
id INTEGER PRIMARY KEY AUTOINCREMENT,
username TEXT UNIQUE,
password TEXT,
role TEXT
)
""")

# RECORD TABLE
cur.execute("""
CREATE TABLE IF NOT EXISTS records(
id INTEGER PRIMARY KEY AUTOINCREMENT,
user TEXT,
study REAL,
attendance REAL,
assignment REAL,
previous REAL,
result REAL
)
""")

con.commit()
con.close()

print("Database created successfully")