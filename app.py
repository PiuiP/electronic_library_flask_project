import os
import hashlib
import markdown
import bleach
from flask import Flask, render_template, redirect, url_for, flash, request, abort
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from werkzeug.utils import secure_filename
from sqlalchemy.exc import SQLAlchemyError

from config import Config
from models import db, User, Book, Genre, Cover, Review, ReviewStatus, book_genres
from forms import LoginForm, BookAddForm, BookForm, ReviewForm

app = Flask(__name__)
app.config.from_object(Config)

db.init_app(app)

login_manager = LoginManager(app)
login_manager.login_view = 'login'
login_manager.login_message = 'Для выполнения данного действия необходимо пройти процедуру аутентификации'
login_manager.login_message_category = 'warning'


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# --------------------
ALLOWED_TAGS = ['p', 'br', 'strong', 'em', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
                'ul', 'ol', 'li', 'a', 'code', 'pre', 'blockquote', 'hr']
ALLOWED_ATTRS = {'a': ['href', 'title', 'target']}


def sanitize_md(text):
    html = markdown.markdown(text or '', extensions=['extra', 'codehilite'])
    return bleach.clean(html, tags=ALLOWED_TAGS, attributes=ALLOWED_ATTRS, strip=True)


def compute_md5(file_storage):
    h = hashlib.md5()
    file_storage.stream.seek(0)
    for chunk in iter(lambda: file_storage.stream.read(8192), b''):
        h.update(chunk)
    file_storage.stream.seek(0)
    return h.hexdigest()


def save_cover_file(file_storage, cover_id, mime_type):
    ext = file_storage.filename.rsplit('.', 1)[-1].lower()
    filename = f"{cover_id}.{ext}"
    path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    file_storage.stream.seek(0)
    file_storage.save(path)
    return filename


def delete_cover_file(filename):
    if not filename:
        return
    path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    if os.path.exists(path):
        os.remove(path)


# ---------- Главная ----------
@app.route('/')
def index():
    page = request.args.get('page', 1, type=int)
    per_page = 10
    pagination = Book.query.order_by(Book.year.desc()).paginate(page=page, per_page=per_page, error_out=False)
    return render_template('index.html', pagination=pagination, books=pagination.items)


# ---------- Вход / Выход ----------
@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('index'))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(login=form.login.data).first()
        if user and user.check_password(form.password.data):
            login_user(user, remember=form.remember.data)
            next_page = request.args.get('next')
            return redirect(next_page or url_for('index'))
        flash('Невозможно аутентифицироваться с указанными логином и паролем', 'danger')
    return render_template('login.html', form=form)


@app.route('/logout')
def logout():
    logout_user()
    return redirect(request.referrer or url_for('index'))


# ---------- Просмотр книги ----------
@app.route('/book/<int:book_id>')
def book_view(book_id):
    book = db.session.get(Book, book_id)
    if not book:
        abort(404)
    user_review = None
    if current_user.is_authenticated:
        user_review = Review.query.filter_by(book_id=book_id, user_id=current_user.id).first()
    return render_template('book_view.html', book=book, user_review=user_review,
                           sanitize_md=sanitize_md)


# ---------- Добавление книги ----------
@app.route('/book/add', methods=['GET', 'POST'])
@login_required
def book_add():
    if not current_user.is_admin:
        flash('У вас недостаточно прав для выполнения данного действия', 'warning')
        return redirect(url_for('index'))

    form = BookAddForm()
    form.genres.choices = [(g.id, g.name) for g in Genre.query.order_by(Genre.name).all()]

    if form.validate_on_submit():
        try:
            book = Book(
                title=form.title.data,
                description=form.description.data,
                year=form.year.data,
                publisher=form.publisher.data,
                author=form.author.data,
                pages=form.pages.data
            )
            db.session.add(book)
            db.session.flush()  # получаем book.id

            # Жанры
            book.genres = [db.session.get(Genre, gid) for gid in form.genres.data]

            # Обложка
            file = form.cover_file.data
            md5 = compute_md5(file)
            mime = file.mimetype

            existing = Cover.query.filter_by(md5_hash=md5).first()
            if existing:
                cover = Cover(
                    filename=existing.filename,
                    mime_type=mime,
                    md5_hash=md5,
                    book_id=book.id
                )
                db.session.add(cover)
            else:
                cover = Cover(mime_type=mime, md5_hash=md5, book_id=book.id, filename='')
                db.session.add(cover)
                db.session.flush()
                filename = save_cover_file(file, cover.id, mime)
                cover.filename = filename

            db.session.commit()
            return redirect(url_for('book_view', book_id=book.id))
        except SQLAlchemyError as e:
            db.session.rollback()
            flash('При сохранении данных возникла ошибка. Проверьте корректность введённых данных.', 'danger')
            app.logger.error(e)

    return render_template('book_add.html', form=form)


# ---------- Редактирование книги ----------
@app.route('/book/<int:book_id>/edit', methods=['GET', 'POST'])
@login_required
def book_edit(book_id):
    if not current_user.can_edit():
        flash('У вас недостаточно прав для выполнения данного действия', 'warning')
        return redirect(url_for('index'))

    book = db.session.get(Book, book_id)
    if not book:
        abort(404)

    form = BookForm(obj=book)
    form.genres.choices = [(g.id, g.name) for g in Genre.query.order_by(Genre.name).all()]

    if request.method == 'GET':
        form.genres.data = [g.id for g in book.genres]

    if form.validate_on_submit():
        try:
            book.title = form.title.data
            book.description = form.description.data
            book.year = form.year.data
            book.publisher = form.publisher.data
            book.author = form.author.data
            book.pages = form.pages.data
            book.genres = [db.session.get(Genre, gid) for gid in form.genres.data]
            db.session.commit()
            return redirect(url_for('book_view', book_id=book.id))
        except SQLAlchemyError as e:
            db.session.rollback()
            flash('При сохранении данных возникла ошибка. Проверьте корректность введённых данных.', 'danger')
            app.logger.error(e)

    return render_template('book_edit.html', form=form, book=book)


# ---------- Удаление книги ----------
@app.route('/book/<int:book_id>/delete', methods=['POST'])
@login_required
def book_delete(book_id):
    if not current_user.is_admin:
        flash('У вас недостаточно прав для выполнения данного действия', 'warning')
        return redirect(url_for('index'))

    book = db.session.get(Book, book_id)
    if not book:
        abort(404)

    try:
        title = book.title
        if book.cover:
            delete_cover_file(book.cover.filename)
        db.session.delete(book)
        db.session.commit()
        flash(f'Книга «{title}» успешно удалена.', 'success')
    except SQLAlchemyError as e:
        db.session.rollback()
        flash('Ошибка при удалении книги.', 'danger')
        app.logger.error(e)

    return redirect(url_for('index'))


# ---------- Написание рецензии ----------
@app.route('/book/<int:book_id>/review/add', methods=['GET', 'POST'])
@login_required
def review_add(book_id):
    book = db.session.get(Book, book_id)
    if not book:
        abort(404)

    existing = Review.query.filter_by(book_id=book_id, user_id=current_user.id).first()
    if existing:
        flash('Вы уже оставляли рецензию на эту книгу.', 'info')
        return redirect(url_for('book_view', book_id=book_id))

    form = ReviewForm()
    if form.validate_on_submit():
        try:
            pending = ReviewStatus.query.filter_by(name='на рассмотрении').first()
            review = Review(
                book_id=book_id,
                user_id=current_user.id,
                rating=form.rating.data,
                text=form.text.data,
                status_id=pending.id
            )
            db.session.add(review)
            db.session.commit()
            flash('Рецензия отправлена на модерацию.', 'success')
            return redirect(url_for('book_view', book_id=book_id))
        except SQLAlchemyError as e:
            db.session.rollback()
            flash('При сохранении рецензии возникла ошибка.', 'danger')
            app.logger.error(e)

    return render_template('review_add.html', form=form, book=book)


# ---------- Мои рецензии ----------
@app.route('/my-reviews')
@login_required
def my_reviews():
    reviews = Review.query.filter_by(user_id=current_user.id).order_by(Review.created_at.desc()).all()
    return render_template('my_reviews.html', reviews=reviews)


# ---------- Модерация ----------
@app.route('/moderation')
@login_required
def moderation():
    if not current_user.is_moderator and not current_user.is_admin:
        flash('У вас недостаточно прав для выполнения данного действия', 'warning')
        return redirect(url_for('index'))

    page = request.args.get('page', 1, type=int)
    pending = ReviewStatus.query.filter_by(name='на рассмотрении').first()
    pagination = Review.query.filter_by(status_id=pending.id).order_by(Review.created_at.desc())\
        .paginate(page=page, per_page=10, error_out=False)
    return render_template('moderation.html', pagination=pagination, reviews=pagination.items)


@app.route('/moderation/<int:review_id>')
@login_required
def review_moderate(review_id):
    if not current_user.is_moderator and not current_user.is_admin:
        flash('У вас недостаточно прав для выполнения данного действия', 'warning')
        return redirect(url_for('index'))

    review = db.session.get(Review, review_id)
    if not review:
        abort(404)
    return render_template('review_moderate.html', review=review, sanitize_md=sanitize_md)


@app.route('/moderation/<int:review_id>/approve', methods=['POST'])
@login_required
def review_approve(review_id):
    if not current_user.is_moderator and not current_user.is_admin:
        abort(403)
    review = db.session.get(Review, review_id)
    if not review:
        abort(404)
    review.status_id = ReviewStatus.query.filter_by(name='одобрена').first().id
    db.session.commit()
    flash('Рецензия одобрена.', 'success')
    return redirect(url_for('moderation'))


@app.route('/moderation/<int:review_id>/reject', methods=['POST'])
@login_required
def review_reject(review_id):
    if not current_user.is_moderator and not current_user.is_admin:
        abort(403)
    review = db.session.get(Review, review_id)
    if not review:
        abort(404)
    review.status_id = ReviewStatus.query.filter_by(name='отклонена').first().id
    db.session.commit()
    flash('Рецензия отклонена.', 'info')
    return redirect(url_for('moderation'))


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)