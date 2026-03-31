import sqlite3

def init_db():
    con = sqlite3.connect("database.db")
    cur = con.cursor()

    cur.execute('''CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE,
                    password TEXT,
                    role TEXT,
                    verified INTEGER DEFAULT 0)''')

    cur.execute('''CREATE TABLE IF NOT EXISTS records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user TEXT,
                    study REAL,
                    attendance REAL,
                    assignment REAL,
                    previous REAL,
                    result REAL)''')

    con.commit()
    con.close()

# Call the function to create tables
init_db()
print("Database and tables created successfully!")