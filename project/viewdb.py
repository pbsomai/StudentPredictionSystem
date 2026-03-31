import sqlite3

conn = sqlite3.connect("C:/Users/user/Desktop/project/database.db")
conn.row_factory = sqlite3.Row
cur = conn.cursor()

# View users
print("USERS TABLE")
for row in cur.execute("SELECT * FROM users"):
    print(dict(row))

# View records
print("\nRECORDS TABLE")
for row in cur.execute("SELECT * FROM records"):
    print(dict(row))

conn.close()