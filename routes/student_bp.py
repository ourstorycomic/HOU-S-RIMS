from flask import Blueprint, render_template, session, redirect, url_for, request
from models import db, User, Batch, Group, Topic, GroupMember, Notification, Milestone, Progress, Skill, Achievement, Experience, Meeting, Submission, Council, CouncilMember
from datetime import datetime
from sqlalchemy import func
import re

student_bp = Blueprint('student', __name__, url_prefix='/student')

@student_bp.before_request
def require_student():
    if session.get('role') != 'student':
        return redirect(url_for('auth.login'))

from routes.web import student_page

@student_bp.route('/')
def index():
    return student_page(tab_name='explore')

@student_bp.route('/dashboard')
@student_bp.route('/explore')
def dashboard():
    return student_page(tab_name='explore')

@student_bp.route('/mentors')
def mentors():
    return student_page(tab_name='mentors')

@student_bp.route('/members')
def members():
    return student_page(tab_name='members')

@student_bp.route('/portfolio')
@student_bp.route('/profile')
def portfolio():
    return student_page(tab_name='profile')

@student_bp.route('/register')
def register():
    return student_page(tab_name='register')

@student_bp.route('/progress')
@student_bp.route('/group')
def progress():
    return student_page(tab_name='group')

@student_bp.route('/calendar')
def calendar():
    return student_page(tab_name='calendar')

@student_bp.route('/book-slot')
def book_slot():
    return render_template('student/book_slot.html')

@student_bp.route('/chat')
def chat():
    return student_page(tab_name='chat')

@student_bp.route('/result')
def result():
    return student_page(tab_name='register')

@student_bp.route('/templates')
def templates_page():
    return student_page(tab_name='templates')

@student_bp.route('/submit')
def submit():
    return student_page(tab_name='submit')
