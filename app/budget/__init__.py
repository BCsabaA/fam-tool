from flask import Blueprint

budget_bp = Blueprint('budget', __name__, template_folder='templates')

# Fontos: Az importot a végére tesszük, hogy elkerüljük a körkörös hivatkozást
from . import routes