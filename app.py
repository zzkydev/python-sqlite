from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text
import sqlite3
from functools import wraps
import html
import os
import time                                  # HYDRA-PROTECTION: delay brute force
from datetime import datetime, timedelta      # HYDRA-PROTECTION: lockout brute force
from werkzeug.security import check_password_hash, generate_password_hash


# HYDRA-PROTECTION: tracking gagal login per IP
failed_attempts = {}
lock_until = {}

# HYDRA-PROTECTION: rate limiter untuk memblokir brute force
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///students.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['SECRET_KEY'] = 'your-secret-key-change-this-in-production'
db = SQLAlchemy(app)

# HYDRA-PROTECTION: setup limiter
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[]
)

# Login credentials (hardcoded sederhana)
# ADMIN_USERNAME = 'admin'
# ADMIN_PASSWORD = 'admin123'
# >>> HYDRA-PROTECTION: password sekarang disimpan sebagai hash
ADMIN_USERNAME = 'admin'
ADMIN_PASSWORD_HASH = generate_password_hash("admin123")

# Decorator untuk memproteksi route
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'logged_in' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

class Student(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    age = db.Column(db.Integer, nullable=False)
    grade = db.Column(db.String(10), nullable=False)

    def __repr__(self):
        return f'<Student {self.name}>'
#Login
# @app.route('/login', methods=['GET', 'POST'])
# def login():
#     if request.method == 'POST':
#         username = request.form['username']
#         password = request.form['password']

#         if username == ADMIN_USERNAME and password == ADMIN_PASSWORD:
#             session['logged_in'] = True
#             session['username'] = username
#             return redirect(url_for('index'))
#         else:
#             return render_template('login.html', error='Username atau password salah')

#     return render_template('login.html')
@app.route('/login', methods=['GET', 'POST'])
@limiter.limit("5 per minute")     # HYDRA-PROTECTION: limit request
def login():
    ip = request.remote_addr       # HYDRA-PROTECTION: identifikasi IP penyerang

    # HYDRA-PROTECTION: IP lockout sementara
    if ip in lock_until and datetime.now() < lock_until[ip]:
        return "Terlalu banyak percobaan gagal. Coba lagi nanti.", 403

    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        # HYDRA-PROTECTION: verifikasi password hash
        if username == ADMIN_USERNAME and check_password_hash(ADMIN_PASSWORD_HASH, password):
            failed_attempts[ip] = 0      # >>> HYDRA-PROTECTION: reset attempt
            session['logged_in'] = True
            session['username'] = username
            return redirect(url_for('index'))

        # HYDRA-PROTECTION: tambah hitungan gagal
        failed_attempts[ip] = failed_attempts.get(ip, 0) + 1

        # HYDRA-PROTECTION: delay 1.5 detik agar Hydra lambat
        time.sleep(1.5)

        # HYDRA-PROTECTION: lock IP selama 5 menit jika gagal 5x
        if failed_attempts[ip] >= 5:
            lock_until[ip] = datetime.now() + timedelta(minutes=5)
            return "Terlalu banyak percobaan. IP dikunci 5 menit.", 403

        return render_template('login.html', error="Username atau password salah")

    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/')
@login_required
def index():
    # RAW Query
    students = db.session.execute(text('SELECT * FROM student')).fetchall()
    return render_template('index.html', students=students)

@app.route('/add', methods=['POST'])
@login_required
def add_student():
    name = html.escape(request.form['name'])
    age = request.form['age']               # tetap sama
    grade = html.escape(request.form['grade'])
    

    connection = sqlite3.connect('instance/students.db')
    cursor = connection.cursor()

    # RAW Query
    # db.session.execute(
    #     text("INSERT INTO student (name, age, grade) VALUES (:name, :age, :grade)"),
    #     {'name': name, 'age': age, 'grade': grade}
    # )
    # db.session.commit()
    query = f"INSERT INTO student (name, age, grade) VALUES ('{name}', {age}, '{grade}')"
    cursor.execute(query)
    connection.commit()
    connection.close()
    return redirect(url_for('index'))
 
# code sebelumnya (bisa di sqli via url)
# @app.route('/delete/<string:id>')
# @login_required
# def delete_student(id):
#     # RAW Query
#     db.session.execute(text(f"DELETE FROM student WHERE id={id}"))
#     db.session.commit()
#     return redirect(url_for('index'))


# Code setlah (tidak bisa di sqli via url)
@app.route('/delete/<string:id>', methods=['POST'])
@login_required
def delete_student(id):
    query = text("DELETE FROM student WHERE id = :id_param")
    params = {"id_param": id}
    db.session.execute(query, params)

    db.session.commit()
    return redirect(url_for('index'))


@app.route('/edit/<int:id>', methods=['GET', 'POST'])
@login_required
def edit_student(id):
    if request.method == 'POST':
        name = html.escape(request.form['name'])
        age = request.form['age']
        grade = html.escape(request.form['grade'])
        
        # RAW Query
        db.session.execute(text(f"UPDATE student SET name='{name}', age={age}, grade='{grade}' WHERE id={id}"))
        db.session.commit()
        return redirect(url_for('index'))
    else:
        # RAW Query
        student = db.session.execute(text(f"SELECT * FROM student WHERE id={id}")).fetchone()
        return render_template('edit.html', student=student)
#Route untuk CSRF
@app.route('/csrf-attack')
def csrf_attack():
    # Serve halaman CSRF attack untuk demonstrasi
    file_path = os.path.join(os.getcwd(), 'jahatkali.html')
    return send_file(file_path)

# if __name__ == '__main__':
#     with app.app_context():
#         db.create_all()
#     app.run(debug=True)
if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(host='0.0.0.0', port=5000, debug=False)

