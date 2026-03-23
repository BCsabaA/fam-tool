import os
from flask import Flask
from app.extensions import db

def create_app():
    app = Flask(__name__)
    app.config['SECRET_KEY'] = 'dev-key-123' # Ezt majd env-ből olvassuk élesben!
    
    # Keresünk egy abszolút útvonalat az adatbázisnak a projekt gyökerében
    basedir = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(basedir, 'family_budget.db')
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['UPLOAD_FOLDER'] = os.path.join(basedir, 'app', 'static', 'uploads')

    # Fájlfeltöltési mappa létrehozása, ha nem létezik
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

    # Inicializáljuk az adatbázist ezzel az appal
    db.init_app(app)

    # Blueprintek (Modulok) regisztrálása
    from app.budget import budget_bp
    app.register_blueprint(budget_bp)
    
    # (Később ide jöhet a: app.register_blueprint(tasks_bp) stb.)

    with app.app_context():
        # Létrehozzuk a táblákat (fejlesztéshez)
        db.create_all()

    return app