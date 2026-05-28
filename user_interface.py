import streamlit as st
import graphviz as gv
import random
import database as db

if 'user_id' not in st.session_state: st.session_state.user_id = None
if 'username' not in st.session_state: st.session_state.username = None
if 'current_question' not in st.session_state: st.session_state.current_question = None
if 'feedback' not in st.session_state: st.session_state.feedback = None

def generate_options(correct_word, all_words):
    """Генерация списка из 4 вариантов"""
    options = {correct_word}
    pool = [w['english_word'] for w in all_words if w['english_word'] != correct_word]
    random_distractors = random.sample(pool, 3)
    options.update(random_distractors)
    list_options = list(options)
    random.shuffle(list_options)
    return list_options

def render_sidebar():
    """Отображение боковой панели"""
    with st.sidebar:
        st.title("👤 Профиль")
        if st.session_state.user_id is not None:
            st.success(f"Вы вошли как: **{st.session_state.username}**")
            if st.button("Выйти из аккаунта", use_container_width=True):
                st.session_state.user_id, st.session_state.username = None, None
                st.session_state.current_question, st.session_state.feedback = None, None
                st.rerun()

def render_study_tab(words):
    """Отображение вкладки обучения"""
    st.subheader("🎯 Проверь свои знания")
    if len(words) < 4:
        st.warning("⚠️ **Недостаточно слов для запуска викторины!**")
        st.info(
            f"Сейчас в вашем распоряжении всего **{len(words)}** из 4 необходимых слов. "
            f"Пожалуйста, перейдите на вкладку **«➕ Добавить слово»** и внесите еще **{4 - len(words)}** шт."
        )
        return

    if st.session_state.current_question is None:
        target = random.choice(words)
        options = generate_options(target['english_word'], words)
        st.session_state.current_question = {
            'id': target['id'], 'word_type': target['word_type'],
            'russian_word': target['russian_word'], 'english_word': target['english_word'], 'options': options
        }
        st.session_state.feedback = None

    q = st.session_state.current_question
    st.markdown(f"### Как переводится слово: **`{q['russian_word'].upper()}`**?")

    col1, col2 = st.columns(2)
    for i, option in enumerate(q['options']):
        target_col = col1 if i % 2 == 0 else col2
        if target_col.button(option.capitalize(), key=f"btn_{option}", use_container_width=True):
            if option.lower() == q['english_word'].lower():
                st.session_state.feedback = ("success", "🎉 Абсолютно верно!")
                db.update_stats(st.session_state.user_id, q['id'], q['word_type'], is_correct=True)
            else:
                st.session_state.feedback = ("error", "❌ Неправильно. Попробуйте снова!")
                db.update_stats(st.session_state.user_id, q['id'], q['word_type'], is_correct=False)

    if st.session_state.feedback:
        status, message = st.session_state.feedback
        st.success(message) if status == "success" else st.error(message)

    st.write("---")
    if st.button("▶ Следующее слово", type="primary"):
        st.session_state.current_question, st.session_state.feedback = None, None
        st.rerun()

def render_add_word_tab():
    """Отображение пополнения словаря"""
    st.subheader("➕ Пополнение персонального словаря")
    col1, col2 = st.columns(2)
    with col1: ru_word = st.text_input("Слово на русском:", key="add_ru")
    with col2: eng_word = st.text_input("Перевод на английском:", key="add_eng")

    if st.button("Сохранить в базу", use_container_width=True):
         if ru_word.strip() and eng_word.strip():
            if db.add_personal_word(st.session_state.user_id, ru_word, eng_word):
                # Извлекаем обновленное количество слов пользователя
                total_count = db.get_user_words_count(st.session_state.user_id)
                st.success(f"Слово **{ru_word}** успешно сохранено!")
                st.info(f"📊 Всего слов в вашей программе обучения теперь: **{total_count}**")
            else:
                st.warning("Такое слово уже есть в вашем словаре.")
         else:
            st.error("Заполните оба поля.")

def render_delete_word_tab(words):
    """Отображение удаления слов"""
    st.subheader("🗑 Персональное удаление слов")
    if not words:
        st.info("У вас нет доступных слов для удаления.")
        return

    options_df = [{'label': f"{w['russian_word']} — {w['english_word']} ({'Базовое' if w['word_type'] == 'common' else 'Личное'})", 'id': w['id'], 'word_type': w['word_type']} for w in words]
    selected = st.selectbox("Выберите слово для удаления:", options=options_df, format_func=lambda x: x['label'])

    if st.button("Удалить выбранное слово", type="primary", use_container_width=True):
        db.delete_personal_word(st.session_state.user_id, selected['id'], selected['word_type'])
        st.success("Слово успешно удалено из вашего профиля!")
        st.session_state.current_question = None
        st.rerun()

def render_statistics_tab(user_id):
    """Отображение статистики обучения"""
    st.subheader("📊 Ваша статистика изучения")
    stats = db.get_statistics(user_id)

    if stats['attempts'] == 0:
        st.info("Прогресс появится после первых ответов на карточки!")
        return

    accuracy = (stats['correct'] / stats['attempts']) * 100

    # Отображение метрик
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Слов в обороте", stats['total_words'])
    m2.metric("Всего попыток", stats['attempts'])
    m3.metric("Правильных ответов", stats['correct'])
    m4.metric("Точность (аккуратность)", f"{accuracy:.1f}%")

    # Визуальный индикатор точности
    st.write("### График успешности тренировок")
    st.progress(int(accuracy), text=f"Общая точность ответов: {accuracy:.1f}%")

def render_app():
    """Главная функция отрисовки приложения, вызываемая из main.py"""
    st.title("🚀 EnglishCard — Твой интерактивный словарь")
    render_sidebar()

    # Если пользователь не авторизован
    if st.session_state.user_id is None:
        st.markdown("""
        ### Привет 👋
        Давай попрактикуемся в английском языке. Тренировки можешь проходить в удобном для себя темпе.

        У тебя есть возможность использовать тренажёр, как конструктор, и собирать свою собственную базу для обучения. Для этого воспользуйся инструментами:
        * добавить слово ➕,
        * удалить слово 🗑️.

        Ну что, начнём ⬇️
        """)

        with st.form("login_form", clear_on_submit=False):
            username = st.text_input("Введи свой логин/имя для начала тренировки:", placeholder="поле для ввода имени")
            submitted = st.form_submit_button("Войти 🚀", use_container_width=True)

        if submitted:
            if username.strip():
                st.session_state.user_id = db.login_user(username.strip())
                st.session_state.username = username.strip()
                st.session_state.current_question = None
                st.session_state.feedback = None
                st.rerun()
            else:
                st.error("Имя не может быть пустым!")

    else:
        # Пользователь уже вошёл → запускаем интерфейс
        user_current_words = db.get_user_words(st.session_state.user_id)

        tab1, tab2, tab3, tab4, tab5 = st.tabs([
            " Карточки-Тренажер",
            "➕ Добавить слово",
            "🗑  Удалить слово",
            "📊 Статистика",
            "🗺 Схема БД"
        ])

        with tab1:
            render_study_tab(user_current_words)
        with tab2:
            render_add_word_tab()
        with tab3:
            render_delete_word_tab(user_current_words)
        with tab4:
            render_statistics_tab(st.session_state.user_id)
        with tab5:
            st.subheader("🗺 Реляционная схема базы данных PostgreSQL")
            st.markdown("""
                Ниже представлена архитектура хранения данных приложения **EnglishCard**. 
                Каждое личное слово и статистика строго изолированы для текущего пользователя.
            """)

            # Получаем актуальную схему из БД
            tables, columns, foreign_keys = db.get_db_schema()

            if not tables:
                st.warning("Не удалось загрузить структуру базы данных.")
            else:
                dot = gv.Digraph(comment='ER Diagram', format='svg')
                dot.attr(rankdir='LR', splines='ortho', nodesep='0.5', ranksep='0.8')
                dot.attr('node', shape='plain', fontname='Arial')

                # Цвета для разных типов таблиц (можно настроить по желанию)
                color_map = {
                    'users': 'lightblue',
                    'common_words': 'lightgreen',
                    'user_words': 'lightyellow',
                    'learning_stats': '#FFCCCC',
                }
                default_color = '#EEEEEE'

                for table in tables:
                    # Собираем HTML-таблицу для Graphviz
                    rows = [f'<TR><TD BGCOLOR="{color_map.get(table, default_color)}"><B>{table}</B></TD></TR>']
                    for col_name, data_type, is_pk in columns[table]:
                        pk_mark = " 🔑" if is_pk else ""
                        rows.append(f'<TR><TD ALIGN="LEFT">{col_name}{pk_mark}<BR/><FONT POINT-SIZE="9">{data_type}</FONT></TD></TR>')
                    html_table = f'<<TABLE BORDER="0" CELLBORDER="1" CELLSPACING="0" CELLPADDING="4">' + ''.join(rows) + '</TABLE>>'
                    dot.node(table, html_table)

                # Добавляем связи по внешним ключам
                for from_table, from_col, to_table, to_col in foreign_keys:
                    # Игнорируем связи, если таблицы не в нашем списке (на всякий случай)
                    if from_table in tables and to_table in tables:
                        dot.edge(from_table, to_table, label=f'{from_col} → {to_col}', fontsize='9')

                st.graphviz_chart(dot)