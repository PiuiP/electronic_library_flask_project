from app import app
from models import db, Role, Genre, User, ReviewStatus

def init():
    with app.app_context():
        db.create_all()

        if Role.query.count() == 0:
            db.session.add_all([
                Role(name='администратор', description='Полный доступ к системе'),
                Role(name='модератор', description='Редактирование книг и модерация рецензий'),
                Role(name='пользователь', description='Может оставлять рецензии'),
            ])
            db.session.commit()

        if ReviewStatus.query.count() == 0:
            db.session.add_all([
                ReviewStatus(name='на рассмотрении'),
                ReviewStatus(name='одобрена'),
                ReviewStatus(name='отклонена'),
            ])
            db.session.commit()

        if Genre.query.count() == 0:
            genres_list = ['Фантастика', 'Детектив', 'Роман', 'Научная литература', 'Фэнтези', 'Ужасы']
            for g in genres_list:
                db.session.add(Genre(name=g))
            db.session.commit()

        test_users = [
            # Администратор
            {'login': 'admin', 'password': 'admin', 'last': 'Админов', 'first': 'Админ', 'mid': 'Админович', 'role': 'администратор'},
            # Модераторы
            {'login': 'mod1', 'password': 'mod', 'last': 'Модеров', 'first': 'Модер', 'mid': 'Модерович', 'role': 'модератор'},
            {'login': 'mod2', 'password': 'mod', 'last': 'Проверкин', 'first': 'Проверка', 'mid': 'Проверкович', 'role': 'модератор'},
            # Обычные пользователи
            {'login': 'user1', 'password': 'user', 'last': 'Иванов', 'first': 'Иван', 'mid': 'Иванович', 'role': 'пользователь'},
            {'login': 'user2', 'password': 'user', 'last': 'Петрова', 'first': 'Мария', 'mid': 'Сергеевна', 'role': 'пользователь'},
            {'login': 'user3', 'password': 'user', 'last': 'Сидоров', 'first': 'Петр', 'mid': 'Петрович', 'role': 'пользователь'},
        ]

        created_count = 0
        for u_data in test_users:
            if not User.query.filter_by(login=u_data['login']).first():
                role = Role.query.filter_by(name=u_data['role']).first()
                new_user = User(
                    login=u_data['login'],
                    last_name=u_data['last'],
                    first_name=u_data['first'],
                    middle_name=u_data['mid'],
                    role_id=role.id
                )
                new_user.set_password(u_data['password'])
                db.session.add(new_user)
                created_count += 1

        db.session.commit()
        
        print('='*50)
        print('База данных успешно инициализирована!')
        print(f'Создано новых пользователей: {created_count}')
        print('='*50)
        print('АДМИНИСТРАТОР:  логин = admin  | пароль = admin')
        print('МОДЕРАТОР 1:     логин = mod1   | пароль = mod')
        print('МОДЕРАТОР 2:     логин = mod2   | пароль = mod')
        print('ПОЛЬЗОВАТЕЛЬ 1:  логин = user1  | пароль = user')
        print('ПОЛЬЗОВАТЕЛЬ 2:  логин = user2  | пароль = user')
        print('ПОЛЬЗОВАТЕЛЬ 3:  логин = user3  | пароль = user')
        print('='*50)

if __name__ == '__main__':
    init()