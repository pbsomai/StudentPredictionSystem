import sqlite3

# Connect to your database
conn = sqlite3.connect("C:/Users/user/Desktop/project/database.db")
cur = conn.cursor()

# Verify the admin
cur.execute("""
    UPDATE users
    SET verified = 1
    WHERE username = 'pbsomai1' AND role = 'admin'
""")
conn.commit()
conn.close()

print("Admin verified successfully!")