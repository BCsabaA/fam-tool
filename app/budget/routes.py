import os
import time
from werkzeug.utils import secure_filename
from flask import current_app, send_from_directory # Hogy elérjük a configban megadott UPLOAD_FOLDER-t

from flask import render_template, request, redirect, url_for, flash
from datetime import datetime
from sqlalchemy import func, extract

from werkzeug.utils import secure_filename

from app.extensions import db
from app.budget import budget_bp
from app.budget.models import (
    Transaction, TransactionItem, Category, Location, 
    Wallet, Project, Tag, Attachment
)
from app.utils.debug import smart_debug

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'pdf'}

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@budget_bp.route('/')
def index():
    # Később itt a current_user tranzakcióit kérjük le
    transactions = Transaction.query.order_by(Transaction.date.desc()).limit(15).all()
    return render_template('budget/index.html', transactions=transactions)

@budget_bp.route('/add', methods=['GET', 'POST'])
def add_transaction():
    if request.method == 'POST':
        tx_type = request.form.get('type', 'expense')
        to_wallet_id = request.form.get('to_wallet_id')
        amount = float(request.form.get('amount'))
        loc_id_raw = request.form.get('location_id')
        loc_id = int(loc_id_raw) if loc_id_raw and loc_id_raw != "" else None
        
        date_str = request.form.get('date')
        tx_date = datetime.strptime(date_str, '%Y-%m-%d') if date_str else datetime.utcnow()
        
        # 1. Tranzakció (Fejléc) létrehozása
        new_tx = Transaction(
            total_amount=amount,
            date=tx_date,
            location_id=loc_id,
            user_id=1, 
            wallet_id=int(request.form.get('wallet_id')),
            type=tx_type,
            to_wallet_id=int(to_wallet_id) if to_wallet_id else None
        )
        db.session.add(new_tx)
        db.session.flush() # Flusholunk, hogy meglegyen a new_tx.id

        # 2. Fájlfeltöltés kezelése az ÚJ táblával
        if 'attachment' in request.files:
            file = request.files['attachment']
            if file and file.filename != '':
                # Itt is érdemes lenne használni az allowed_file függvényt, ha bemásoltad!
                original_filename = secure_filename(file.filename)
                unique_filename = f"{int(time.time())}_{original_filename}"
                
                save_path = os.path.join(current_app.config['UPLOAD_FOLDER'], unique_filename)
                file.save(save_path)
                
                # Létrehozzuk az új csatolmány rekordot és hozzákötjük a tranzakcióhoz
                new_att = Attachment(
                    transaction_id=new_tx.id, 
                    file_path=unique_filename, 
                    display_name=original_filename
                )
                db.session.add(new_att)

        # 3. Tétel (Item) létrehozása (ide már NEM kell az attachment_path)
        if tx_type == "transfer":
            new_item = TransactionItem(
                transaction_id=new_tx.id, 
                amount=amount, 
                category_id=None
            )
        else:
            new_item = TransactionItem(
                transaction_id=new_tx.id,
                amount=amount,
                category_id=request.form.get('category_id') or None
            )
            
        db.session.add(new_item)
        db.session.commit()
        
        # ... (flash és return) ...
        
        flash('Transaction successfully recorded!', 'success')
        return redirect(url_for('budget.index'))

    # GET kérés kiszolgálása (űrlap megjelenítése)
    today = datetime.now().strftime('%Y-%m-%d')
    locations = Location.query.order_by(Location.name).all()
    categories = Category.query.order_by(Category.name).all()
    wallets = Wallet.query.all()
    
    default_wallet_id = 1
    
    return render_template('budget/add_transaction.html',
                           today=today,
                           locations=locations, 
                           wallets=wallets,
                           categories=categories,
                           default_wallet_id=default_wallet_id)

@budget_bp.route('/split/<int:tx_id>', methods=['GET', 'POST'])
def split_transaction(tx_id):
    tx = Transaction.query.get_or_404(tx_id)
    categories = Category.query.order_by(Category.name).all()
    
    if request.method == 'POST':
        try:
            split_amount = float(request.form.get('split_amount'))
            new_category_id = int(request.form.get('category_id'))
            
            main_item = tx.items[0]
            
            if split_amount < main_item.amount:
                main_item.amount -= split_amount
                new_item = TransactionItem(
                    transaction_id=tx.id,
                    amount=split_amount,
                    category_id=new_category_id
                )
                db.session.add(new_item)
                db.session.commit()
                flash(f'Successfully split {split_amount}!', 'success')
            else:
                flash('Split amount must be less than the original item amount!', 'danger')
        except ValueError:
            flash('Invalid amount provided!', 'danger')
            
        return redirect(url_for('budget.index'))

    return render_template('budget/split.html', tx=tx, categories=categories)

@budget_bp.route('/stats')
@smart_debug(show_locals=True)
def stats():
    categories = Category.query.order_by(Category.name).all()
    total_monthly_limit = db.session.query(func.sum(Category.monthly_limit)).scalar() or 0

    stats_data = db.session.query(
        extract('month', Transaction.date).label('month'),
        Category.name,
        func.sum(TransactionItem.amount).label('total')
    ).join(TransactionItem, Transaction.id == TransactionItem.transaction_id)\
     .join(Category, TransactionItem.category_id == Category.id)\
     .group_by('month', Category.name)\
     .order_by('month').all()

    months = sorted(list(set([int(d[0]) for d in stats_data])))
    
    datasets = []
    for cat in categories:
        cat_values = []
        for m in months:
            amount = next((d[2] for d in stats_data if d[0] == m and d[1] == cat.name), 0)
            cat_values.append(amount)
        
        datasets.append({
            'label': cat.name,
            'data': cat_values,
            'backgroundColor': f'rgba({(cat.id*50)%255}, {(cat.id*80)%255}, 150, 0.7)'
        })

    month_names = ["January", "February", "March", "April", "May", "June", 
                   "July", "August", "September", "October", "November", "December"]
    month_labels = [month_names[m-1] for m in months]
    limit_data = [total_monthly_limit for _ in months]

    # JAVÍTÁS (5. hiba): Helyes bevétel/kiadás/áttárolás egyenleg számítás
    wallets = Wallet.query.all()
    balances = []
    for w in wallets:
        income = db.session.query(func.sum(Transaction.total_amount))\
            .filter(Transaction.wallet_id == w.id, Transaction.type == 'income').scalar() or 0
            
        expense = db.session.query(func.sum(Transaction.total_amount))\
            .filter(Transaction.wallet_id == w.id, Transaction.type == 'expense').scalar() or 0
            
        transfer_out = db.session.query(func.sum(Transaction.total_amount))\
            .filter(Transaction.wallet_id == w.id, Transaction.type == 'transfer').scalar() or 0
            
        transfer_in = db.session.query(func.sum(Transaction.total_amount))\
            .filter(Transaction.to_wallet_id == w.id, Transaction.type == 'transfer').scalar() or 0
            
        # Egyenleg = Bevétel + Bejövő áttárolás - Kiadás - Kimenő áttárolás
        current_balance = income + transfer_in - expense - transfer_out
        
        balances.append({
            'name': w.name, 
            'amount': current_balance
        })

    return render_template('budget/stats.html', 
                            months=month_labels, 
                            datasets=datasets,
                            limit_value=total_monthly_limit,
                            limit_data=limit_data,
                            balances=balances)

@budget_bp.route('/delete/<int:tx_id>')
def delete_transaction(tx_id):
    tx = Transaction.query.get_or_404(tx_id)
    try:
        db.session.delete(tx)
        db.session.commit()
        flash('Transaction deleted!', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Error deleting transaction: {str(e)}', 'danger')
        
    return redirect(url_for('budget.index'))

@budget_bp.route('/edit/<int:tx_id>', methods=['GET', 'POST'])
def edit_transaction(tx_id):
    tx = Transaction.query.get_or_404(tx_id)
    
    if request.method == 'POST':
        # Alapadatok frissítése
        tx.date = datetime.strptime(request.form.get('date'), '%Y-%m-%d')
        tx.total_amount = float(request.form.get('total_amount'))
        tx.wallet_id = int(request.form.get('wallet_id'))
        tx.location_id = int(request.form.get('location_id')) if request.form.get('location_id') else None
        
        # TÉTELEK FRISSÍTÉSE
        for item in tx.items:
            item.amount = float(request.form.get(f'item_amount_{item.id}'))
            
            cat_id = request.form.get(f'item_category_{item.id}')
            item.category_id = int(cat_id) if cat_id else None
            
            proj_id = request.form.get(f'item_project_{item.id}')
            item.project_id = int(proj_id) if proj_id else None
            
            # Címkék (Tags) frissítése
            tag_ids = request.form.getlist(f'item_tags_{item.id}')
            item.tags = [Tag.query.get(int(tid)) for tid in tag_ids]

        # ÚJ TÉTEL (BONTÁS) hozzáadása szerkesztés közben
        new_amt = request.form.get('new_item_amount')
        if new_amt and float(new_amt) > 0:
            val = float(new_amt)
            main_item = tx.items[0]
            if val < main_item.amount:
                main_item.amount -= val
                db.session.add(TransactionItem(
                    transaction_id=tx.id, 
                    amount=val, 
                    category_id=int(request.form.get('new_item_category'))
                ))

        db.session.commit()
        flash('Transaction updated successfully!', 'success')
        return redirect(url_for('budget.index'))

    # GET kérés: Adatok lekérése ABC sorrendben a formhoz
    locations = Location.query.order_by(Location.name).all()
    categories = Category.query.order_by(Category.name).all()
    wallets = Wallet.query.all()
    projects = Project.query.order_by(Project.name).all()
    tags = Tag.query.order_by(Tag.name).all()
    
    return render_template('budget/edit_transaction.html', 
                           tx=tx, 
                           locations=locations, 
                           categories=categories, 
                           wallets=wallets, 
                           projects=projects, 
                           tags=tags)

# --- BEÁLLÍTÁSOK (Settings) ---

@budget_bp.route('/settings/categories', methods=['GET', 'POST'])
def manage_categories():
    if request.method == 'POST':
        new_cat_name = request.form.get('new_category_name')
        new_cat_limit = request.form.get('new_category_limit')
        
        if new_cat_name:
            new_cat = Category(name=new_cat_name, monthly_limit=float(new_cat_limit or 0))
            db.session.add(new_cat)
        
        for cat in Category.query.all():
            name = request.form.get(f'name_{cat.id}')
            limit = request.form.get(f'limit_{cat.id}')
            if name:
                cat.name = name
                cat.monthly_limit = float(limit or 0)
        
        db.session.commit()
        flash('Categories updated!', 'success')
        return redirect(url_for('budget.manage_categories'))

    categories = Category.query.order_by(Category.name).all()
    return render_template('budget/categories.html', categories=categories)

@budget_bp.route('/settings/wallets', methods=['GET', 'POST'])
def manage_wallets():
    if request.method == 'POST':
        new_name = request.form.get('new_name')
        if new_name:
            db.session.add(Wallet(name=new_name, currency_id=1)) # Fix HUF for now
        
        for wallet in Wallet.query.all():
            name = request.form.get(f'name_{wallet.id}')
            if name: wallet.name = name
        db.session.commit()
        flash('Wallets updated!', 'success')
        return redirect(url_for('budget.manage_wallets'))
    
    wallets = Wallet.query.all()
    return render_template('budget/manage_items.html', items=wallets, title="Wallets", type="wallets")

@budget_bp.route('/settings/locations', methods=['GET', 'POST'])
def manage_locations():
    if request.method == 'POST':
        new_name = request.form.get('new_name')
        new_cat_id = request.form.get('new_category_id')
        if new_name:
            db.session.add(Location(
                name=new_name, 
                default_category_id=int(new_cat_id) if new_cat_id else None
            ))
        
        for loc in Location.query.all():
            name = request.form.get(f'name_{loc.id}')
            cat_id = request.form.get(f'category_{loc.id}')
            if name:
                loc.name = name
                loc.default_category_id = int(cat_id) if cat_id else None
            
        db.session.commit()
        flash('Locations updated!', 'success')
        return redirect(url_for('budget.manage_locations'))
    
    locations = Location.query.order_by(Location.name).all()
    categories = Category.query.order_by(Category.name).all()
    return render_template('budget/manage_locations.html', locations=locations, categories=categories)

@budget_bp.route('/settings/projects', methods=['GET', 'POST'])
def manage_projects():
    if request.method == 'POST':
        new_name = request.form.get('new_name')
        new_budget = request.form.get('new_budget')
        if new_name:
            db.session.add(Project(name=new_name, budget=float(new_budget or 0)))
        
        for proj in Project.query.all():
            name = request.form.get(f'name_{proj.id}')
            budget = request.form.get(f'budget_{proj.id}')
            if name:
                proj.name = name
                proj.budget = float(budget or 0)
        db.session.commit()
        flash('Projects updated!', 'success')
        return redirect(url_for('budget.manage_projects'))
    
    projects = Project.query.order_by(Project.name).all()
    return render_template('budget/manage_items.html', items=projects, title="Projects", type="projects")
    
@budget_bp.route('/settings/tags', methods=['GET', 'POST'])
def manage_tags():
    if request.method == 'POST':
        new_name = request.form.get('new_name')
        if new_name:
            db.session.add(Tag(name=new_name.strip()))
        
        for tag in Tag.query.all():
            name = request.form.get(f'name_{tag.id}')
            if name: tag.name = name.strip()
        db.session.commit()
        flash('Tags updated!', 'success')
        return redirect(url_for('budget.manage_tags'))
    
    tags = Tag.query.order_by(Tag.name).all()
    return render_template('budget/manage_items.html', items=tags, title="Tags", type="tags")

# --- FILE MANAGEMENT ROUTES ---

@budget_bp.route('/edit/<int:tx_id>/upload', methods=['POST'])
def upload_attachment(tx_id):
    tx = Transaction.query.get_or_404(tx_id)
    if 'attachment' in request.files:
        file = request.files['attachment']
        if file and file.filename != '':
            # Itt érdemes használni a korábban írt allowed_file() függvényt is!
            original_filename = secure_filename(file.filename)
            unique_filename = f"{int(time.time())}_{original_filename}"
            save_path = os.path.join(current_app.config['UPLOAD_FOLDER'], unique_filename)
            file.save(save_path)
            
            # Elmentjük az adatbázisba a fizikai és a megjelenített nevet is
            new_att = Attachment(transaction_id=tx.id, file_path=unique_filename, display_name=original_filename)
            db.session.add(new_att)
            db.session.commit()
            flash('Attachment uploaded successfully!', 'success')
            
    return redirect(url_for('budget.edit_transaction', tx_id=tx.id))

@budget_bp.route('/attachment/<int:att_id>/view')
def view_attachment(att_id):
    att = Attachment.query.get_or_404(att_id)
    return send_from_directory(current_app.config['UPLOAD_FOLDER'], att.file_path)

@budget_bp.route('/attachment/<int:att_id>/download')
def download_attachment(att_id):
    att = Attachment.query.get_or_404(att_id)
    # Az as_attachment=True kényszeríti a letöltést, a download_name pedig a szép nevet adja neki
    return send_from_directory(current_app.config['UPLOAD_FOLDER'], att.file_path, as_attachment=True, download_name=att.display_name)

@budget_bp.route('/attachment/<int:att_id>/rename', methods=['POST'])
def rename_attachment(att_id):
    att = Attachment.query.get_or_404(att_id)
    new_name = request.form.get('new_name')
    if new_name:
        att.display_name = new_name
        db.session.commit()
        flash('Attachment renamed!', 'success')
    return redirect(url_for('budget.edit_transaction', tx_id=att.transaction_id))

@budget_bp.route('/attachment/<int:att_id>/delete', methods=['POST'])
def delete_attachment(att_id):
    att = Attachment.query.get_or_404(att_id)
    tx_id = att.transaction_id
    
    # 1. Törlés a fizikai lemezről
    file_path = os.path.join(current_app.config['UPLOAD_FOLDER'], att.file_path)
    if os.path.exists(file_path):
        os.remove(file_path)
        
    # 2. Törlés az adatbázisból
    db.session.delete(att)
    db.session.commit()
    flash('Attachment deleted!', 'success')
    return redirect(url_for('budget.edit_transaction', tx_id=tx_id))