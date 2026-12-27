import os
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash
from app import app
from faculty_scope import FACULTY_NAME
from models import db, User, Batch, Group, Topic, GroupMember, Notification, Message

def setup_database():
    with app.app_context():
        if os.getenv('ALLOW_DESTRUCTIVE_DEMO_RESET') != 'yes' or os.getenv('APP_ENV') == 'production':
            raise RuntimeError('Use init_db.py for schema setup. Demo reset requires ALLOW_DESTRUCTIVE_DEMO_RESET=yes outside production.')
        db.drop_all()
        db.create_all()
        print("Database recreated.")

        u_admin = User(username="admin", password_hash=generate_password_hash("admin123"), full_name="Quản trị CNTT", email="admin@hou.edu.vn", role="admin", faculty=FACULTY_NAME)
        u_faculty = User(username="faculty1", password_hash=generate_password_hash("faculty123"), full_name="PGS.TS Khoa CNTT", email="faculty@hou.edu.vn", role="faculty", faculty=FACULTY_NAME)

        # Synthetic CNTT demo fixtures; never run this reset against production.
        lecturers = [
            User(username="lecturer1", password_hash=generate_password_hash("lecturer123"), full_name="Giảng viên mẫu AI", email="ai@example.invalid", role="lecturer", faculty=FACULTY_NAME, bio="Trí tuệ nhân tạo, Học máy, Thị giác máy tính"),
            User(username="lecturer2", password_hash=generate_password_hash("lecturer123"), full_name="Giảng viên mẫu Phần mềm", email="software@example.invalid", role="lecturer", faculty=FACULTY_NAME, bio="Công nghệ phần mềm, Ứng dụng web, Kiểm thử phần mềm"),
            User(username="lecturer3", password_hash=generate_password_hash("lecturer123"), full_name="Giảng viên mẫu Mạng", email="network@example.invalid", role="lecturer", faculty=FACULTY_NAME, bio="Mạng máy tính, An toàn thông tin, IoT"),
            User(username="lecturer4", password_hash=generate_password_hash("lecturer123"), full_name="Giảng viên mẫu Hệ thống thông tin", email="information@example.invalid", role="lecturer", faculty=FACULTY_NAME, bio="Hệ thống thông tin, Cơ sở dữ liệu, Kho dữ liệu"),
        ]

        u_sv1   = User(username="student1", password_hash=generate_password_hash("student123"), full_name="Tran Minh Tuan", email="tmt@hou.edu.vn", role="student", student_id="21010001", faculty=FACULTY_NAME)
        u_sv2   = User(username="student2", password_hash=generate_password_hash("student123"), full_name="Nguyen Van Hoc", email="nvh@hou.edu.vn", role="student", student_id="21010042", faculty=FACULTY_NAME)
        u_sv3   = User(username="student3", password_hash=generate_password_hash("student123"), full_name="Le Thi Lan", email="ltlan@hou.edu.vn", role="student", student_id="21010043", faculty=FACULTY_NAME)
        
        db.session.add_all([u_admin, u_faculty] + lecturers + [u_sv1, u_sv2, u_sv3])
        db.session.commit()

if __name__ == "__main__":
    setup_database()
