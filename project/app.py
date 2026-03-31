from flask import Flask, render_template, request, redirect, session, url_for, flash, jsonify
import sqlite3
import os
import pickle
import pandas as pd
from sklearn.linear_model import LinearRegression
from functools import wraps
from werkzeug.utils import secure_filename
from datetime import datetime
import json

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev_string_123")
app.config['UPLOAD_FOLDER'] = 'uploads'
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

MODEL_PATH = "model.pkl"

# ---------------- DECORATORS ---------------- #
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user" not in session:
            return redirect("/")
        if session.get("role") != "admin":
            return redirect("/dashboard")
        return f(*args, **kwargs)
    return decorated_function

def teacher_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user" not in session:
            return redirect("/")
        if session.get("role") != "teacher":
            return redirect("/dashboard")
        return f(*args, **kwargs)
    return decorated_function

def student_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user" not in session:
            return redirect("/")
        if session.get("role") != "student":
            return redirect("/dashboard")
        return f(*args, **kwargs)
    return decorated_function

# ---------------- DATABASE ---------------- #
def init_db():
    con = sqlite3.connect("database.db")
    cur = con.cursor()
    
    # Create users table with name column
    cur.execute('''CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE,
                    password TEXT,
                    role TEXT,
                    name TEXT,
                    verified INTEGER DEFAULT 0)''')
    
    # Check if name column exists in users table (for existing databases)
    try:
        cur.execute("PRAGMA table_info(users)")
        columns = [col[1] for col in cur.fetchall()]
        if 'name' not in columns:
            cur.execute("ALTER TABLE users ADD COLUMN name TEXT")
            print("✅ Added name column to users table")
    except Exception as e:
        print(f"Error adding name column: {e}")

    # Check if records table exists
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='records'")
    table_exists = cur.fetchone()
    
    if not table_exists:
        # Create new records table with created_at column
        cur.execute('''CREATE TABLE records (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user TEXT,
                        study REAL,
                        attendance REAL,
                        assignment REAL,
                        previous REAL,
                        result REAL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
        print("✅ Created records table with created_at column")
    else:
        # Check if created_at column exists
        try:
            cur.execute("PRAGMA table_info(records)")
            columns = [col[1] for col in cur.fetchall()]
            if 'created_at' not in columns:
                # For SQLite, we need to recreate the table to add a column with default
                # First, create a new table with the desired schema
                cur.execute('''
                    CREATE TABLE records_new (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        user TEXT,
                        study REAL,
                        attendance REAL,
                        assignment REAL,
                        previous REAL,
                        result REAL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                ''')
                
                # Copy data from old table to new table
                cur.execute('''
                    INSERT INTO records_new (id, user, study, attendance, assignment, previous, result)
                    SELECT id, user, study, attendance, assignment, previous, result FROM records
                ''')
                
                # Drop old table
                cur.execute("DROP TABLE records")
                
                # Rename new table to records
                cur.execute("ALTER TABLE records_new RENAME TO records")
                
                print("✅ Added created_at column to records table")
        except Exception as e:
            print(f"Error checking/adding created_at: {e}")
    
    con.commit()
    con.close()

def get_db_connection():
    conn = sqlite3.connect("database.db", timeout=10)
    conn.row_factory = sqlite3.Row
    return conn

init_db()

# ---------------- ML MODEL ---------------- #
def get_model():
    if os.path.exists(MODEL_PATH):
        with open(MODEL_PATH, 'rb') as f:
            return pickle.load(f)
    if os.path.exists("student_data.csv"):
        data = pd.read_csv("student_data.csv")
        required = {'study_hours','attendance','assignment','previous_marks','final_marks'}
        if not required.issubset(data.columns):
            return None
        X = data[['study_hours','attendance','assignment','previous_marks']]
        y = data['final_marks']
        model = LinearRegression()
        model.fit(X, y)
        with open(MODEL_PATH, 'wb') as f:
            pickle.dump(model, f)
        return model
    return None

model = get_model()

# ---------------- CUSTOM TEMPLATE FILTERS ---------------- #
@app.template_filter('get_performance_message')
def get_performance_message_filter(score):
    try:
        score = float(score)
        if score >= 75:
            return 'Excellent performance! You are well-prepared for examinations. Keep up the great work!'
        if score >= 60:
            return 'Good performance! You show solid understanding. With a little more effort, you can reach excellence.'
        if score >= 50:
            return 'Average performance. You have potential, but need to put in more focused effort to improve.'
        if score >= 40:
            return 'Below average performance. You need academic support and should consider intervention strategies.'
        return 'You are at academic risk. Immediate action and counseling are strongly recommended.'
    except:
        return 'Unable to generate recommendation.'

# ---------------- SET STUDENT NAME ---------------- #
@app.route("/set-student-name", methods=["POST"])
@login_required
def set_student_name():
    try:
        data = request.get_json()
        name = data.get('name', '').strip()
        
        if len(name) < 2:
            return jsonify({'success': False, 'error': 'Name too short'})
        
        # Store name in session
        session['student_name'] = name
        
        # Also update the user's name in the users table
        con = get_db_connection()
        try:
            con.execute("UPDATE users SET name = ? WHERE username = ?", (name, session.get('user')))
            con.commit()
        except Exception as e:
            print(f"Error updating name: {e}")
        finally:
            con.close()
            
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

# ---------------- LOGIN ---------------- #
@app.route("/", methods=["GET","POST"])
def login():
    error = None
    if request.method == "POST":
        u = request.form.get("username")
        p = request.form.get("password")
        try:
            con = get_db_connection()
            user = con.execute("SELECT * FROM users WHERE username=? AND password=?", (u, p)).fetchone()
        except:
            error = "Database error"
            user = None
        finally:
            con.close()

        if user:
            if user["role"] == "admin" and user["verified"] == 0:
                error = "Admin account pending verification."
            else:
                session["user"] = user["username"]
                session["role"] = user["role"]
                # Load student name from database if exists
                if user["name"]:
                    session["student_name"] = user["name"]
                if user["role"] == "admin":
                    return redirect("/admin")
                else:
                    return redirect("/dashboard")
        else:
            error = "Invalid credentials"

    return render_template("login.html", error=error)

# ---------------- REGISTER ---------------- #
@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        u = request.form.get("username")
        p = request.form.get("password")
        r = request.form.get("role")
        name = request.form.get("name", "")
        
        con = get_db_connection()
        try:
            con.execute("INSERT INTO users(username, password, role, name, verified) VALUES(?,?,?,?,?)",
                        (u, p, r, name, 0 if r == "admin" else 1))
            con.commit()
            flash("Registration successful! Please login.", "success")
        except:
            return render_template("register.html", error="Username already exists")
        finally:
            con.close()
        return redirect("/")
    return render_template("register.html")

# ---------------- ADMIN DASHBOARD ---------------- #
@app.route("/admin", methods=["GET","POST"])
@admin_required
def admin_dashboard():
    prediction = None
    con = get_db_connection()

    # Manual prediction
    if request.method == "POST" and model:
        try:
            s = float(request.form.get("study", 0))
            a = float(request.form.get("attendance", 0))
            ass = float(request.form.get("assignment", 0))
            prev = float(request.form.get("previous", 0))
            prediction = round(model.predict([[s, a, ass, prev]])[0], 2)
            con.execute("INSERT INTO records(user, study, attendance, assignment, previous, result) VALUES(?,?,?,?,?,?)",
                        ("admin", s, a, ass, prev, prediction))
            con.commit()
            flash(f"Prediction successful: {prediction}", "success")
        except Exception as e:
            flash(f"Error: {str(e)}", "error")
            prediction = None

    users = con.execute("SELECT * FROM users ORDER BY id DESC").fetchall()
    records = con.execute("SELECT * FROM records ORDER BY id DESC LIMIT 50").fetchall()
    pending_admins = con.execute("SELECT * FROM users WHERE role='admin' AND verified=0").fetchall()

    total_records = con.execute("SELECT COUNT(*) as count FROM records").fetchone()["count"]
    
    if total_records > 0:
        stats = con.execute('''
            SELECT 
                AVG(study) as avg_study,
                AVG(attendance) as avg_attendance,
                AVG(assignment) as avg_assignment,
                AVG(previous) as avg_previous,
                AVG(result) as avg_result
            FROM records
        ''').fetchone()
        avg_study = round(stats["avg_study"] or 0, 2)
        avg_attendance = round(stats["avg_attendance"] or 0, 2)
        avg_assignment = round(stats["avg_assignment"] or 0, 2)
        avg_previous = round(stats["avg_previous"] or 0, 2)
        avg_result = round(stats["avg_result"] or 0, 2)
    else:
        avg_study = avg_attendance = avg_assignment = avg_previous = avg_result = 0

    con.close()
    return render_template("admin.html", 
                         users=users, 
                         records=records, 
                         pending_admins=pending_admins,
                         prediction=prediction, 
                         total_records=total_records, 
                         avg_study=avg_study,
                         avg_attendance=avg_attendance, 
                         avg_assignment=avg_assignment,
                         avg_previous=avg_previous, 
                         avg_result=avg_result)

# ---------------- DASHBOARD (Shared for Teacher and Student) ---------------- #
@app.route("/dashboard", methods=["GET", "POST"])
@login_required
def dashboard():
    role = session.get("role")
    username = session.get("user")
    student_name = session.get('student_name', username)
    con = get_db_connection()
    
    # Initialize variables for template
    prediction = None
    bulk_results = []
    bulk_data_with_names = []
    records = []
    avg_study = avg_attendance = avg_assignment = avg_previous = avg_result = 0
    total_records = 0
    latest = None
    current_time = datetime.now()
    
    # Statistics variables
    total_predictions = 0
    excellent_count = good_count = average_count = below_avg_count = at_risk_count = 0
    avg_study_class = avg_attendance_class = avg_assignment_class = avg_previous_class = avg_result_class = 0
    
    # Student-specific variables
    min_result = 0
    max_result = 0
    trend = "stable"
    
    if role == "teacher":
        # Teachers see all records
        records = con.execute("SELECT * FROM records ORDER BY id DESC LIMIT 100").fetchall()
        total_records = len(records)
        
        # Calculate class-wide statistics
        if total_records > 0:
            stats = con.execute('''
                SELECT 
                    AVG(study) as avg_study,
                    AVG(attendance) as avg_attendance,
                    AVG(assignment) as avg_assignment,
                    AVG(previous) as avg_previous,
                    AVG(result) as avg_result,
                    COUNT(*) as total
                FROM records
            ''').fetchone()
            
            avg_study_class = round(stats["avg_study"] or 0, 2)
            avg_attendance_class = round(stats["avg_attendance"] or 0, 2)
            avg_assignment_class = round(stats["avg_assignment"] or 0, 2)
            avg_previous_class = round(stats["avg_previous"] or 0, 2)
            avg_result_class = round(stats["avg_result"] or 0, 2)
            total_predictions = stats["total"] or 0
            
            # Calculate performance distribution
            excellent_count = con.execute("SELECT COUNT(*) as count FROM records WHERE result >= 75").fetchone()["count"]
            good_count = con.execute("SELECT COUNT(*) as count FROM records WHERE result >= 60 AND result < 75").fetchone()["count"]
            average_count = con.execute("SELECT COUNT(*) as count FROM records WHERE result >= 50 AND result < 60").fetchone()["count"]
            below_avg_count = con.execute("SELECT COUNT(*) as count FROM records WHERE result >= 40 AND result < 50").fetchone()["count"]
            at_risk_count = con.execute("SELECT COUNT(*) as count FROM records WHERE result < 40").fetchone()["count"]

    # Handle POST requests for both teachers and students
    if request.method == "POST":
        # -------- SINGLE prediction --------
        if "study" in request.form and request.form.get("study"):
            try:
                s = float(request.form.get("study", 0))
                a = float(request.form.get("attendance", 0))
                ass = float(request.form.get("assignment", 0))
                prev = float(request.form.get("previous", 0))

                # Validate input ranges
                if s < 0 or s > 24:
                    flash("Study hours should be between 0 and 24", "error")
                elif a < 0 or a > 100:
                    flash("Attendance should be between 0 and 100", "error")
                elif ass < 0 or ass > 100:
                    flash("Assignment score should be between 0 and 100", "error")
                elif prev < 0 or prev > 100:
                    flash("Previous marks should be between 0 and 100", "error")
                elif model:
                    result = model.predict([[s, a, ass, prev]])
                    prediction = round(result[0], 2)

                    # Get student name from form or session
                    record_name = request.form.get("student_name", student_name)
                    
                    # Save record without created_at (let database handle it)
                    con.execute("""INSERT INTO records(user, study, attendance, assignment, previous, result)
                                   VALUES(?,?,?,?,?,?)""", 
                               (record_name, s, a, ass, prev, prediction))
                    con.commit()
                    
                    # Refresh records based on role
                    if role == "teacher":
                        records = con.execute("SELECT * FROM records ORDER BY id DESC LIMIT 100").fetchall()
                    else:
                        records = con.execute("SELECT * FROM records WHERE user=? ORDER BY id DESC", (record_name,)).fetchall()
                    
                    flash(f"✅ Prediction successful: {prediction}%", "success")
            except ValueError:
                flash("Please enter valid numbers", "error")
            except Exception as e:
                flash(f"Error in prediction: {str(e)}", "error")

        # -------- BULK CSV upload (teachers only) --------
        if role == "teacher" and "file" in request.files:
            file = request.files.get("file")
            if file and file.filename != "":
                if not file.filename.endswith('.csv'):
                    flash("Please upload a CSV file", "error")
                else:
                    temp_path = None
                    try:
                        # Create uploads directory
                        upload_folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'uploads')
                        os.makedirs(upload_folder, exist_ok=True)
                        
                        # Save file temporarily
                        filename = secure_filename(file.filename)
                        temp_path = os.path.join(upload_folder, f"temp_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{filename}")
                        file.save(temp_path)
                        
                        # Read CSV
                        df = pd.read_csv(temp_path)
                        
                        # Clean column names
                        df.columns = df.columns.str.strip().str.replace(' ', '_').str.lower()
                        
                        # Check for required columns
                        required_cols = {'study_hours', 'attendance', 'assignment', 'previous_marks'}
                        
                        if not required_cols.issubset(df.columns):
                            missing = required_cols - set(df.columns)
                            flash(f"CSV missing columns: {', '.join(missing)}", "error")
                        elif model:
                            # Validate and process data
                            valid_rows = []
                            invalid_count = 0
                            
                            for idx, row in df.iterrows():
                                try:
                                    s = float(row.get('study_hours', 0))
                                    a = float(row.get('attendance', 0))
                                    ass = float(row.get('assignment', 0))
                                    prev = float(row.get('previous_marks', 0))
                                    
                                    if 0 <= s <= 24 and 0 <= a <= 100 and 0 <= ass <= 100 and 0 <= prev <= 100:
                                        valid_rows.append(row)
                                    else:
                                        invalid_count += 1
                                except:
                                    invalid_count += 1
                            
                            if invalid_count > 0:
                                flash(f"Warning: {invalid_count} rows had invalid data and were skipped", "error")
                            
                            if valid_rows:
                                valid_df = pd.DataFrame(valid_rows)
                                
                                # Make predictions
                                preds = model.predict(valid_df[['study_hours', 'attendance', 'assignment', 'previous_marks']])
                                valid_df['prediction'] = [round(p, 2) for p in preds]
                                
                                # Convert to serializable format
                                bulk_data_with_names = []
                                for _, row in valid_df.iterrows():
                                    # Use name from CSV or fallback to 'N/A'
                                    record_name = str(row.get('name', 'N/A')) if 'name' in valid_df.columns else 'N/A'
                                    record = {
                                        'name': record_name,
                                        'study_hours': float(row['study_hours']),
                                        'attendance': float(row['attendance']),
                                        'assignment': float(row['assignment']),
                                        'previous_marks': float(row['previous_marks']),
                                        'prediction': float(row['prediction'])
                                    }
                                    bulk_data_with_names.append(record)
                                    
                                    # Save to database
                                    con.execute("""INSERT INTO records(user, study, attendance, assignment, previous, result)
                                                   VALUES(?,?,?,?,?,?)""",
                                                (record_name, record['study_hours'], record['attendance'],
                                                 record['assignment'], record['previous_marks'], record['prediction']))
                                
                                con.commit()
                                # Refresh records for teacher view
                                records = con.execute("SELECT * FROM records ORDER BY id DESC LIMIT 100").fetchall()
                                flash(f"✅ Successfully processed {len(bulk_data_with_names)} records", "success")
                                
                    except Exception as e:
                        flash(f"Error processing CSV: {str(e)}", "error")
                        print(f"CSV Error: {str(e)}")
                    finally:
                        # Clean up temp file
                        if temp_path and os.path.exists(temp_path):
                            try:
                                os.remove(temp_path)
                            except:
                                pass
    
    # For students, get their records
    if role == "student":
        # Use the stored student name or fallback to username
        display_name = session.get('student_name', username)
        records = con.execute("SELECT * FROM records WHERE user=? ORDER BY id DESC", (display_name,)).fetchall()
        
        # If no records found with student name, try with username
        if not records:
            records = con.execute("SELECT * FROM records WHERE user=? ORDER BY id DESC", (username,)).fetchall()
        
        total_records = len(records)
        
        if total_records > 0:
            # Calculate student statistics
            stats = con.execute('''
                SELECT 
                    AVG(study) as avg_study,
                    AVG(attendance) as avg_attendance,
                    AVG(assignment) as avg_assignment,
                    AVG(previous) as avg_previous,
                    AVG(result) as avg_result,
                    MIN(result) as min_result,
                    MAX(result) as max_result
                FROM records WHERE user=? OR user=?
            ''', (display_name, username)).fetchone()
            
            avg_study = round(stats["avg_study"] or 0, 2)
            avg_attendance = round(stats["avg_attendance"] or 0, 2)
            avg_assignment = round(stats["avg_assignment"] or 0, 2)
            avg_previous = round(stats["avg_previous"] or 0, 2)
            avg_result = round(stats["avg_result"] or 0, 2)
            min_result = round(stats["min_result"] or 0, 2)
            max_result = round(stats["max_result"] or 0, 2)
            
            # Latest prediction
            latest = records[0] if records else None
            
            # Calculate trend
            if latest:
                trend = "up" if latest["result"] > avg_result else "down" if latest["result"] < avg_result else "stable"
            else:
                trend = "stable"
    
    con.close()
    
    # Convert records to serializable format
    serializable_records = []
    for record in records:
        record_dict = {
            'id': record['id'],
            'user': record['user'],
            'study': float(record['study']),
            'attendance': float(record['attendance']),
            'assignment': float(record['assignment']),
            'previous': float(record['previous']),
            'result': float(record['result'])
        }
        # Only add created_at if it exists in the record
        try:
            if 'created_at' in record.keys():
                record_dict['created_at'] = record['created_at']
            else:
                record_dict['created_at'] = 'N/A'
        except:
            record_dict['created_at'] = 'N/A'
        
        serializable_records.append(record_dict)
    
    # Prepare template variables
    template_vars = {
        'records': serializable_records,
        'prediction': prediction,
        'bulk_data_with_names': bulk_data_with_names,
        'avg_study': avg_study,
        'avg_attendance': avg_attendance,
        'avg_assignment': avg_assignment,
        'avg_previous': avg_previous,
        'avg_result': avg_result,
        'latest': dict(latest) if latest else None,
        'total_records': total_records,
        'role': role,
        'username': username,
        'student_name': session.get('student_name', username),
        'current_time': current_time,
        'total_predictions': total_predictions,
        'avg_study_class': avg_study_class,
        'avg_attendance_class': avg_attendance_class,
        'avg_assignment_class': avg_assignment_class,
        'avg_previous_class': avg_previous_class,
        'avg_result_class': avg_result_class,
        'excellent_count': excellent_count,
        'good_count': good_count,
        'average_count': average_count,
        'below_avg_count': below_avg_count,
        'at_risk_count': at_risk_count,
        'min_result': min_result,
        'max_result': max_result,
        'trend': trend
    }
    
    return render_template("dashboard.html", **template_vars)

# ---------------- PROFILE ---------------- #
@app.route("/profile")
@login_required
def profile():
    con = get_db_connection()
    user = con.execute("SELECT * FROM users WHERE username=?", (session["user"],)).fetchone()
    
    # Get user statistics based on role
    total_predictions = None
    avg_result = None
    student_name = session.get('student_name', session["user"])
    
    if user["role"] == "student":
        records = con.execute("SELECT * FROM records WHERE user=? OR user=?", (student_name, session["user"])).fetchall()
        total_predictions = len(records)
        if total_predictions > 0:
            avg_result = round(sum(r["result"] for r in records) / total_predictions, 2)
    
    con.close()
    return render_template("profile.html", 
                         user=user, 
                         total_predictions=total_predictions,
                         avg_result=avg_result,
                         student_name=student_name)

# ---------------- VERIFY ADMIN ---------------- #
@app.route("/verify_admin/<int:user_id>", methods=["POST"])
@admin_required
def verify_admin(user_id):
    con = get_db_connection()
    con.execute("UPDATE users SET verified=1 WHERE id=? AND role='admin'", (user_id,))
    con.commit()
    con.close()
    flash("Admin verified successfully", "success")
    return redirect(url_for("admin_dashboard"))

# ---------------- EDIT USER ---------------- #
@app.route("/edit_user/<int:user_id>", methods=["GET","POST"])
@admin_required
def edit_user(user_id):
    con = get_db_connection()
    user = con.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not user:
        con.close()
        return redirect(url_for("admin_dashboard"))

    if request.method == "POST":
        username = request.form.get("username")
        role = request.form.get("role")
        verified = int(request.form.get("verified", 0))
        name = request.form.get("name", "")
        con.execute("UPDATE users SET username=?, role=?, verified=?, name=? WHERE id=?",
                    (username, role, verified, name, user_id))
        con.commit()
        con.close()
        flash("User updated successfully", "success")
        return redirect(url_for("admin_dashboard"))

    con.close()
    return render_template("edit_user.html", user=user)

# ---------------- DELETE USER ---------------- #
@app.route("/delete_user/<int:user_id>", methods=["POST"])
@admin_required
def delete_user(user_id):
    con = get_db_connection()
    con.execute("DELETE FROM users WHERE id=?", (user_id,))
    con.commit()
    con.close()
    flash("User deleted successfully", "success")
    return redirect(url_for("admin_dashboard"))

# ---------------- EDIT RECORD ---------------- #
@app.route("/edit_record/<int:record_id>", methods=["GET","POST"])
@admin_required
def edit_record(record_id):
    con = get_db_connection()
    record = con.execute("SELECT * FROM records WHERE id=?", (record_id,)).fetchone()
    if not record:
        con.close()
        return redirect(url_for("admin_dashboard"))

    if request.method == "POST":
        study = float(request.form.get("study"))
        attendance = float(request.form.get("attendance"))
        assignment = float(request.form.get("assignment"))
        previous = float(request.form.get("previous"))
        result = float(request.form.get("result"))
        con.execute("UPDATE records SET study=?, attendance=?, assignment=?, previous=?, result=? WHERE id=?",
                    (study, attendance, assignment, previous, result, record_id))
        con.commit()
        con.close()
        flash("Record updated successfully", "success")
        return redirect(url_for("admin_dashboard"))

    con.close()
    return render_template("edit_record.html", record=record)

# ---------------- DELETE RECORD ---------------- #
@app.route("/delete_record/<int:record_id>", methods=["POST"])
@admin_required
def delete_record(record_id):
    con = get_db_connection()
    con.execute("DELETE FROM records WHERE id=?", (record_id,))
    con.commit()
    con.close()
    flash("Record deleted successfully", "success")
    return redirect(url_for("admin_dashboard"))

# ---------------- REPORT ---------------- #
@app.route("/report")
@login_required
def report():
    if session.get("role") != "admin":
        return redirect(url_for("dashboard"))

    con = get_db_connection()
    records = con.execute("SELECT * FROM records ORDER BY id DESC").fetchall()

    total_records = len(records)

    if total_records > 0:
        stats = con.execute('''
            SELECT 
                AVG(study) as avg_study,
                AVG(attendance) as avg_attendance,
                AVG(assignment) as avg_assignment,
                AVG(previous) as avg_previous,
                AVG(result) as avg_result
            FROM records
        ''').fetchone()
        
        avg_study = round(stats["avg_study"] or 0, 2)
        avg_attendance = round(stats["avg_attendance"] or 0, 2)
        avg_assignment = round(stats["avg_assignment"] or 0, 2)
        avg_previous = round(stats["avg_previous"] or 0, 2)
        avg_result = round(stats["avg_result"] or 0, 2)
        
        # Get performance distribution
        excellent = con.execute("SELECT COUNT(*) as count FROM records WHERE result >= 75").fetchone()["count"]
        good = con.execute("SELECT COUNT(*) as count FROM records WHERE result >= 60 AND result < 75").fetchone()["count"]
        average = con.execute("SELECT COUNT(*) as count FROM records WHERE result >= 50 AND result < 60").fetchone()["count"]
        below = con.execute("SELECT COUNT(*) as count FROM records WHERE result >= 40 AND result < 50").fetchone()["count"]
        poor = con.execute("SELECT COUNT(*) as count FROM records WHERE result < 40").fetchone()["count"]
    else:
        avg_study = avg_attendance = avg_assignment = avg_previous = avg_result = 0
        excellent = good = average = below = poor = 0

    con.close()

    return render_template(
        "report.html",
        records=records,
        total_records=total_records,
        avg_study=avg_study,
        avg_attendance=avg_attendance,
        avg_assignment=avg_assignment,
        avg_previous=avg_previous,
        avg_result=avg_result,
        excellent=excellent,
        good=good,
        average=average,
        below=below,
        poor=poor
    )

# ---------------- LOGOUT ---------------- #
@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out", "info")
    return redirect("/")

if __name__ == "__main__":
    app.run(debug=True)