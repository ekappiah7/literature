"""Entry point for the web server (PythonAnywhere, gunicorn) and for local runs.

Local run:  python wsgi.py   then open http://127.0.0.1:5000
"""
from booking_app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
