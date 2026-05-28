import os
import psycopg2
from psycopg2.extras import RealDictCursor
from dotenv import load_dotenv

# Загружаем переменные из .env
load_dotenv()

def get_db_connection():
    """Подключение к PostgreSQL на основе данных из .env"""
    return psycopg2.connect(
        host=os.getenv("DB_HOST"),
        port=os.getenv("DB_PORT"),
        database=os.getenv("DB_NAME"),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        cursor_factory=RealDictCursor
    )

def init_database():
    """Создание таблиц и первичное наполнение базовыми словами"""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id SERIAL PRIMARY KEY,
            username VARCHAR(50) UNIQUE NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        
        CREATE TABLE IF NOT EXISTS common_words (
            id SERIAL PRIMARY KEY,
            russian_word VARCHAR(100) NOT NULL,
            english_word VARCHAR(100) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        
        CREATE TABLE IF NOT EXISTS user_words (
            id SERIAL PRIMARY KEY,
            user_id INT REFERENCES users(id) ON DELETE CASCADE,
            russian_word VARCHAR(100) NOT NULL,
            english_word VARCHAR(100) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        
        CREATE TABLE IF NOT EXISTS learning_stats (
            id SERIAL PRIMARY KEY,
            user_id INT REFERENCES users(id) ON DELETE CASCADE,
            word_id INT NOT NULL,
            word_type VARCHAR(10) NOT NULL CHECK (word_type IN ('common', 'personal')),
            correct_answers INT DEFAULT 0,
            total_attempts INT DEFAULT 0,
            is_deleted BOOLEAN DEFAULT FALSE,
            last_reviewed TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            CONSTRAINT unique_user_word_type UNIQUE (user_id, word_id, word_type)
        );
    """)

    cursor.execute("SELECT COUNT(*) FROM common_words;")
    if cursor.fetchone()['count'] == 0:
        base_words = [
            ('красный', 'red'), ('синий', 'blue'), ('зеленый', 'green'),
            ('желтый', 'yellow'), ('белый', 'white'), ('я', 'i'),
            ('ты / вы', 'you'), ('он', 'he'), ('она', 'she'), ('мы', 'we')
        ]
        for ru, eng in base_words:
            cursor.execute(
                "INSERT INTO common_words (russian_word, english_word) VALUES (%s, %s);",
                (ru, eng)
            )

    conn.commit()
    cursor.close()
    conn.close()

def login_user(username):
    """Авторизация/регистрация пользователя"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM users WHERE username = %s;", (username,))
    user = cursor.fetchone()

    if user:
        user_id = user['id']
    else:
        cursor.execute("INSERT INTO users (username) VALUES (%s) RETURNING id;", (username,))
        user_id = cursor.fetchone()['id']
        conn.commit()

    cursor.close()
    conn.close()
    return user_id

def get_user_words(user_id):
    """Получает список неудаленных слов для пользователя из общего словаря"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT cw.id, cw.russian_word, cw.english_word, 'common' AS word_type
        FROM common_words cw
        LEFT JOIN learning_stats ls 
          ON cw.id = ls.word_id AND ls.word_type = 'common' AND ls.user_id = %s
        WHERE ls.is_deleted IS NULL OR ls.is_deleted = FALSE;
    """, (user_id,))
    common = cursor.fetchall()

    cursor.execute("""
        SELECT uw.id, uw.russian_word, uw.english_word, 'personal' AS word_type
        FROM user_words uw
        WHERE uw.user_id = %s;
    """, (user_id,))
    personal = cursor.fetchall()

    cursor.close()
    conn.close()
    return list(common) + list(personal)

def add_personal_word(user_id, russian_word, english_word):
    """Добовляет слова пользователя"""
    conn = get_db_connection()
    cursor = conn.cursor()
    ru_clean = russian_word.strip().lower()
    eng_clean = english_word.strip().lower()

    cursor.execute("""
        SELECT id FROM user_words 
        WHERE user_id = %s AND LOWER(russian_word) = %s AND LOWER(english_word) = %s;
    """, (user_id, ru_clean, eng_clean))

    if cursor.fetchone():
        cursor.close()
        conn.close()
        return False

    cursor.execute("""
        INSERT INTO user_words (user_id, russian_word, english_word) 
        VALUES (%s, %s, %s);
    """, (user_id, russian_word.strip(), english_word.strip()))

    conn.commit()
    cursor.close()
    conn.close()
    return True

def delete_personal_word(user_id, word_id, word_type):
    """Удаляет слова пользователя"""
    conn = get_db_connection()
    cursor = conn.cursor()
    if word_type == 'personal':
        cursor.execute("DELETE FROM user_words WHERE id = %s AND user_id = %s;", (word_id, user_id))
    else:
        cursor.execute("""
            INSERT INTO learning_stats (user_id, word_id, word_type, is_deleted)
            VALUES (%s, %s, 'common', TRUE)
            ON CONFLICT (user_id, word_id, word_type) DO UPDATE SET is_deleted = TRUE;
        """, (user_id, word_id))
    conn.commit()
    cursor.close()
    conn.close()

def update_stats(user_id, word_id, word_type, is_correct):
    """Обновляет статистику пользователя"""
    conn = get_db_connection()
    cursor = conn.cursor()
    inc_correct = 1 if is_correct else 0
    cursor.execute("""
        INSERT INTO learning_stats (user_id, word_id, word_type, correct_answers, total_attempts)
        VALUES (%s, %s, %s, %s, 1)
        ON CONFLICT (user_id, word_id, word_type) 
        DO UPDATE SET 
            correct_answers = learning_stats.correct_answers + %s,
            total_attempts = learning_stats.total_attempts + 1,
            last_reviewed = CURRENT_TIMESTAMP;
    """, (user_id, word_id, word_type, inc_correct, inc_correct))
    conn.commit()
    cursor.close()
    conn.close()

def get_statistics(user_id):
    """Получает статистику пользователя"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT COUNT(*) as total_words, SUM(total_attempts) as attempts, SUM(correct_answers) as correct
        FROM learning_stats WHERE user_id = %s AND is_deleted = FALSE;
    """, (user_id,))
    stats = cursor.fetchone()
    cursor.close()
    conn.close()
    return {
        'total_words': stats['total_words'] if stats['total_words'] else 0,
        'attempts': stats['attempts'] if stats['attempts'] else 0,
        'correct': stats['correct'] if stats['correct'] else 0
    }

def get_user_words_count(user_id):
    """Возвращает общее количество доступных слов для пользователя (общие + его личные)"""
    conn = get_db_connection()
    cursor = conn.cursor()

    # Считаем активные общие слова
    cursor.execute("""
        SELECT COUNT(*) as cnt FROM common_words cw
        LEFT JOIN learning_stats ls 
          ON cw.id = ls.word_id AND ls.word_type = 'common' AND ls.user_id = %s
        WHERE ls.is_deleted IS NULL OR ls.is_deleted = FALSE;
    """, (user_id,))
    common_cnt = cursor.fetchone()['cnt']

    # Считаем личные слова
    cursor.execute("SELECT COUNT(*) as cnt FROM user_words WHERE user_id = %s;", (user_id,))
    personal_cnt = cursor.fetchone()['cnt']

    cursor.close()
    conn.close()
    return common_cnt + personal_cnt

def get_db_schema():
    conn = get_db_connection()
    if not conn:
        return [], {}, []
    cur = conn.cursor()

    # Все таблицы в public
    cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'")
    tables = [row['table_name'] for row in cur.fetchall()]
    if not tables:
        cur.close()
        conn.close()
        return [], {}, []

    # Колонки для каждой таблицы
    columns = {}
    for table in tables:
        cur.execute("""
            SELECT column_name, data_type
            FROM information_schema.columns
            WHERE table_schema = 'public' AND table_name = %s
            ORDER BY ordinal_position
        """, (table,))
        cols = [(row['column_name'], row['data_type'], False) for row in cur.fetchall()]
        columns[table] = cols

    # Первичные ключи
    for table in tables:
        cur.execute("""
            SELECT kcu.column_name
            FROM information_schema.key_column_usage kcu
            WHERE kcu.table_schema = 'public'
              AND kcu.table_name = %s
              AND kcu.constraint_name LIKE '%%_pkey'
        """, (table,))
        pk_cols = [row['column_name'] for row in cur.fetchall()]
        new_cols = []
        for col_name, data_type, _ in columns[table]:
            new_cols.append((col_name, data_type, col_name in pk_cols))
        columns[table] = new_cols

    # Внешние ключи из БД
    cur.execute("""
        SELECT
            kcu.table_name AS from_table,
            kcu.column_name AS from_column,
            ccu.table_name AS to_table,
            ccu.column_name AS to_column
        FROM information_schema.key_column_usage kcu
        JOIN information_schema.constraint_column_usage ccu
            ON kcu.constraint_name = ccu.constraint_name
        WHERE kcu.constraint_name LIKE '%%_fkey'
          AND kcu.table_schema = 'public'
    """)
    foreign_keys = [(row['from_table'], row['from_column'], row['to_table'], row['to_column']) for row in cur.fetchall()]

    #  Логические связи
    expected_relations = [
        ('user_words', 'user_id', 'users', 'id'),
        ('learning_stats', 'user_id', 'users', 'id'),
        ('learning_stats', 'word_id', 'common_words', 'id'),
    ]
    existing = {(from_table, to_table) for from_table, _, to_table, _ in foreign_keys}

    for from_table, from_column, to_table, to_column in expected_relations:
        if (from_table, to_table) not in existing and from_table in tables and to_table in tables:
            foreign_keys.append((from_table, from_column, to_table, to_column))

    cur.close()
    conn.close()
    return tables, columns, foreign_keys