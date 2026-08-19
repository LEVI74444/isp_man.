# Models are kept in app.py so Gunicorn imports a single Flask application cleanly.
# This compatibility module re-exports the models and database object.
from app import db, Provider, User, Client, Bill, Issue
