from app.extensions import db
from datetime import datetime

class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    monthly_limit = db.Column(db.Float, default=0.0)

class Project(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    budget = db.Column(db.Float, default=0.0)

class Tag(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)

# Association table for TransactionItem and Tag (Many-to-Many)
item_tags = db.Table('item_tags',
    db.Column('item_id', db.Integer, db.ForeignKey('transaction_item.id'), primary_key=True),
    db.Column('tag_id', db.Integer, db.ForeignKey('tag.id'), primary_key=True)
)

class Currency(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(3), unique=True, nullable=False)
    symbol = db.Column(db.String(5))

class Wallet(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), nullable=False)
    currency_id = db.Column(db.Integer, db.ForeignKey('currency.id'))

class Location(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    default_category_id = db.Column(db.Integer, db.ForeignKey('category.id'))

class Transaction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer)  # Később bekötjük a User modellhez
    wallet_id = db.Column(db.Integer, db.ForeignKey('wallet.id'))
    location_id = db.Column(db.Integer, db.ForeignKey('location.id'))
    total_amount = db.Column(db.Float, nullable=False)
    type = db.Column(db.String(20), default='expense') # 'expense', 'income', 'transfer'
    to_wallet_id = db.Column(db.Integer, db.ForeignKey('wallet.id'), nullable=True)
    
    # Relationships
    attachments = db.relationship('Attachment', backref='transaction', cascade="all, delete-orphan")
    items = db.relationship('TransactionItem', backref='transaction', cascade="all, delete-orphan")
    wallet = db.relationship('Wallet', foreign_keys=[wallet_id], backref='transactions_out')
    to_wallet = db.relationship('Wallet', foreign_keys=[to_wallet_id], backref='transactions_in')    
    location = db.relationship('Location', backref='transactions')

class TransactionItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    transaction_id = db.Column(db.Integer, db.ForeignKey('transaction.id'))
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'))
    project_id = db.Column(db.Integer, db.ForeignKey('project.id'), nullable=True)
    amount = db.Column(db.Float, nullable=False)
    description = db.Column(db.String(200))
    
    # JAVÍTÁS: A csatolmány ide került, a tételhez!
    attachment_path = db.Column(db.String(255), nullable=True)

    # Relationships
    category = db.relationship('Category', backref='items')
    project = db.relationship('Project', backref='items')
    tags = db.relationship('Tag', secondary=item_tags, backref=db.backref('items', lazy='dynamic'))

class Attachment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    transaction_id = db.Column(db.Integer, db.ForeignKey('transaction.id'), nullable=False)
    
    file_path = db.Column(db.String(255), nullable=False)    # A fizikai fájlnév a szerveren (pl. 16345678_blokk.pdf)
    display_name = db.Column(db.String(255), nullable=False) # A felhasználó által látható és szerkeszthető név
    upload_date = db.Column(db.DateTime, default=datetime.utcnow)