"""Lune: GST billing. Run with `python app.py`, then open http://127.0.0.1:5000"""
import logging
from pathlib import Path

from flask import Flask, jsonify, request
from flask_cors import CORS
from pymongo.errors import PyMongoError
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from config import settings
from config.db import db, ensure_indexes
from routes import auth_routes, bill_routes, master_routes, report_routes
from utils.http import ApiError

FRONTEND = Path(__file__).resolve().parent.parent / 'frontend'
log = logging.getLogger('lune')

CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
       "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")


def create_app():
    app = Flask(__name__, static_folder=str(FRONTEND), static_url_path='')
    app.config['MAX_CONTENT_LENGTH'] = 2 * 1024 * 1024
    if settings.TRUSTED_PROXIES:
        n = settings.TRUSTED_PROXIES
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=n, x_proto=n, x_host=n)
    if settings.ALLOWED_ORIGINS:
        CORS(app, resources={r'/api/*': {'origins': settings.ALLOWED_ORIGINS}})
    for module in (auth_routes, master_routes, bill_routes, report_routes):
        app.register_blueprint(module.bp)

    @app.get('/')
    def home():
        return app.send_static_file('index.html')

    @app.get('/api/health')
    def health():
        db.command('ping')
        return {'status': 'healthy'}

    @app.errorhandler(ApiError)
    def api_error(e):
        return jsonify(error=e.message, errors=e.errors or []), e.status

    @app.errorhandler(HTTPException)
    def http_error(e):
        if request.path.startswith('/api/'):
            return jsonify(error='Not found.' if e.code == 404 else e.description), e.code
        return e

    @app.errorhandler(PyMongoError)
    def database_error(e):
        log.exception('Database error')
        return jsonify(error='The database is not reachable. Check that MongoDB is running.'), 503

    @app.errorhandler(Exception)
    def unexpected(e):
        # Details go to the server log, never to the browser.
        log.exception('Unexpected error')
        return jsonify(error='Something went wrong on the server. The details are in its log.'), 500

    @app.after_request
    def headers(r):
        r.headers['Content-Security-Policy'] = CSP
        r.headers['X-Content-Type-Options'] = 'nosniff'
        r.headers['Referrer-Policy'] = 'no-referrer'
        if settings.APP_URL.startswith('https://'):
            r.headers['Strict-Transport-Security'] = 'max-age=31536000'
        if request.path.startswith('/api/'):
            r.headers['Cache-Control'] = 'no-store'
        else:
            r.headers['Cache-Control'] = 'no-cache'
        return r

    ensure_indexes()
    return app


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    try:
        application = create_app()
    except PyMongoError as e:
        raise SystemExit(f'Cannot reach MongoDB at the address in MONGO_URI. Is it running?\n{type(e).__name__}')
    print(f'Lune is running at http://{settings.HOST}:{settings.PORT}')
    if settings.DEBUG:
        application.run(host='127.0.0.1', port=settings.PORT, debug=True)
    else:
        from waitress import serve
        serve(application, host=settings.HOST, port=settings.PORT)
