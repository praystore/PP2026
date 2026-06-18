from flask import Flask, render_template, request, redirect, url_for, flash
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
import psycopg2
import bcrypt
import re

app = Flask(__name__)
app.secret_key = 'fhds8f7dshf8sdhf8sd7f8sd7f8sd7f98sdf7s9d8f'

# ==================== НАСТРОЙКА LOGIN ====================
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Пожалуйста, войдите в систему!'


# ==================== ПОДКЛЮЧЕНИЕ К БД ====================
def get_db_connection():
    return psycopg2.connect(
        host="localhost",
        database="school_db",
        user="postgres",
        password="251007"  # ЗАМЕНИ НА СВОЙ ПАРОЛЬ!
    )


# ==================== КЛАСС ПОЛЬЗОВАТЕЛЯ ====================
class User(UserMixin):
    def __init__(self, id, username, role, full_name):
        self.id = id
        self.username = username
        self.role = role
        self.full_name = full_name

    def is_admin(self):
        return self.role == 'admin'


# ==================== ЗАГРУЗКА ПОЛЬЗОВАТЕЛЯ ====================
@login_manager.user_loader
def load_user(user_id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT id, username, role, full_name FROM users WHERE id = %s", (user_id,))
    user_data = cur.fetchone()
    cur.close()
    conn.close()
    if user_data:
        return User(user_data[0], user_data[1], user_data[2], user_data[3])
    return None


# ==================== АВТОРИЗАЦИЯ ====================

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT id, username, password_hash, role, full_name FROM users WHERE username = %s", (username,))
        user_data = cur.fetchone()
        cur.close()
        conn.close()

        if user_data and bcrypt.checkpw(password.encode('utf-8'), user_data[2].encode('utf-8')):
            user = User(user_data[0], user_data[1], user_data[3], user_data[4])
            login_user(user)
            flash('✅ Успешный вход!', 'success')
            return redirect(url_for('index'))
        else:
            flash('❌ Неверный логин или пароль!', 'danger')

    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('✅ Вы вышли из системы', 'info')
    return redirect(url_for('index'))


# ==================== ГЛАВНАЯ СТРАНИЦА (С НОВОСТЯМИ) ====================
@app.route('/')
def index():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT e.id, e.event_name, e.event_date, e.description, 
               t.first_name || ' ' || t.last_name AS teacher_name
        FROM school_events e
        LEFT JOIN teachers t ON e.responsible_teacher_id = t.id
        ORDER BY e.event_date DESC
        LIMIT 5
    """)
    events = cur.fetchall()
    cur.close()
    conn.close()

    # Статистика
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM students")
    students_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM teachers")
    teachers_count = cur.fetchone()[0]
    cur.close()
    conn.close()

    return render_template('index.html',
                           events=events,
                           students_count=students_count,
                           teachers_count=teachers_count)


# ==================== ДЕКОРАТОР ДЛЯ АДМИНА ====================
def admin_required(func):
    from functools import wraps
    @wraps(func)
    def decorated_view(*args, **kwargs):
        if not current_user.is_authenticated or not current_user.is_admin():
            flash('⛔ Доступ запрещен! Только для администраторов.', 'danger')
            return redirect(url_for('index'))
        return func(*args, **kwargs)

    return decorated_view


# ==================== УЧЕНИКИ (CRUD) ====================

# 1. ПРОСМОТР (ДЛЯ ВСЕХ АВТОРИЗОВАННЫХ)
@app.route('/students')
@login_required
def students():
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("""
        SELECT s.id, s.first_name, s.last_name, s.birth_date, 
               s.phone, s.address,
               c.parallel || c.letter AS class_name
        FROM students s
        LEFT JOIN classes c ON s.class_id = c.id
        ORDER BY s.id
    """)
    students_list = cur.fetchall()
    cur.close()
    conn.close()
    return render_template('students.html', students=students_list, is_admin=current_user.is_admin())


# 2. ДОБАВЛЕНИЕ (ТОЛЬКО АДМИН)
@app.route('/students/add', methods=['GET', 'POST'])
@login_required
@admin_required
def add_student():
    conn = get_db_connection()
    cur = conn.cursor()

    if request.method == 'POST':
        first_name = request.form['first_name']
        last_name = request.form['last_name']
        birth_date = request.form.get('birth_date') or None
        class_id = request.form.get('class_id') or None
        if class_id == '':
            class_id = None
        phone = request.form.get('phone', '')
        address = request.form.get('address', '')

        cur.execute("""
            INSERT INTO students (first_name, last_name, birth_date, class_id, phone, address)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (first_name, last_name, birth_date, class_id, phone, address))
        conn.commit()
        flash('✅ Ученик успешно добавлен!', 'success')
        cur.close()
        conn.close()
        return redirect(url_for('students'))

    cur.execute("SELECT id, parallel || letter AS name FROM classes ORDER BY id")
    classes = cur.fetchall()
    cur.close()
    conn.close()
    return render_template('student_add.html', classes=classes)


# 3. РЕДАКТИРОВАНИЕ (ТОЛЬКО АДМИН)
@app.route('/students/edit/<int:id>', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_student(id):
    conn = get_db_connection()
    cur = conn.cursor()

    if request.method == 'POST':
        first_name = request.form['first_name']
        last_name = request.form['last_name']
        birth_date = request.form.get('birth_date') or None
        class_id = request.form.get('class_id') or None
        if class_id == '':
            class_id = None
        phone = request.form.get('phone', '')
        address = request.form.get('address', '')

        cur.execute("""
            UPDATE students 
            SET first_name=%s, last_name=%s, birth_date=%s, 
                class_id=%s, phone=%s, address=%s
            WHERE id=%s
        """, (first_name, last_name, birth_date, class_id, phone, address, id))
        conn.commit()
        flash('✅ Данные ученика обновлены!', 'success')
        cur.close()
        conn.close()
        return redirect(url_for('students'))

    cur.execute("SELECT * FROM students WHERE id=%s", (id,))
    student = cur.fetchone()

    cur.execute("SELECT id, parallel || letter AS name FROM classes ORDER BY id")
    classes = cur.fetchall()

    cur.close()
    conn.close()
    return render_template('student_edit.html', student=student, classes=classes)


# 4. УДАЛЕНИЕ (ТОЛЬКО АДМИН)
@app.route('/students/delete/<int:id>', methods=['POST'])
@login_required
@admin_required
def delete_student(id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM students WHERE id=%s", (id,))
    conn.commit()
    flash('🗑️ Ученик удален!', 'success')
    cur.close()
    conn.close()
    return redirect(url_for('students'))


# ==================== УЧИТЕЛЯ (CRUD - ТОЛЬКО АДМИН) ====================

@app.route('/teachers')
@login_required
def teachers():
    if not current_user.is_admin():
        flash('⛔ Только для администраторов!', 'danger')
        return redirect(url_for('index'))

    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM teachers ORDER BY id")
    teachers_list = cur.fetchall()
    cur.close()
    conn.close()
    return render_template('teachers.html', teachers=teachers_list)


@app.route('/teachers/add', methods=['GET', 'POST'])
@login_required
@admin_required
def add_teacher():
    if request.method == 'POST':
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("""
            INSERT INTO teachers (first_name, last_name, specialization, phone, email)
            VALUES (%s, %s, %s, %s, %s)
        """, (request.form['first_name'], request.form['last_name'],
              request.form.get('specialization', ''), request.form.get('phone', ''),
              request.form.get('email', '')))
        conn.commit()
        flash('✅ Учитель добавлен!', 'success')
        cur.close()
        conn.close()
        return redirect(url_for('teachers'))
    return render_template('teacher_add.html')


@app.route('/teachers/edit/<int:id>', methods=['GET', 'POST'])
@login_required
@admin_required
def edit_teacher(id):
    conn = get_db_connection()
    cur = conn.cursor()

    if request.method == 'POST':
        cur.execute("""
            UPDATE teachers 
            SET first_name=%s, last_name=%s, specialization=%s, phone=%s, email=%s
            WHERE id=%s
        """, (request.form['first_name'], request.form['last_name'],
              request.form.get('specialization', ''), request.form.get('phone', ''),
              request.form.get('email', ''), id))
        conn.commit()
        flash('✅ Данные учителя обновлены!', 'success')
        cur.close()
        conn.close()
        return redirect(url_for('teachers'))

    cur.execute("SELECT * FROM teachers WHERE id=%s", (id,))
    teacher = cur.fetchone()
    cur.close()
    conn.close()
    return render_template('teacher_edit.html', teacher=teacher)


@app.route('/teachers/delete/<int:id>', methods=['POST'])
@login_required
@admin_required
def delete_teacher(id):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM teachers WHERE id=%s", (id,))
    conn.commit()
    flash('🗑️ Учитель удален!', 'success')
    cur.close()
    conn.close()
    return redirect(url_for('teachers'))


# ==================== ЗАПУСК ====================
if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)