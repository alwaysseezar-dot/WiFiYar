from wifiyar.web import create_app
app = create_app()   # gunicorn -w 3 -b 127.0.0.1:8000 wsgi:app
