import sqlite3

# Connect to your database file
conn = sqlite3.connect('database.db') 
cursor = conn.cursor()

try:
    # Execute the command to add the column
    cursor.execute("ALTER TABLE predictions ADD COLUMN prediction REAL;")
    conn.commit()
    print("Column 'prediction' added successfully!")
except sqlite3.OperationalError:
    print("Column might already exist or table name is incorrect.")
finally:
    conn.close()