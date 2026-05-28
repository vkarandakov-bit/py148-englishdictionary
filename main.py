import streamlit as st
import database as db
import user_interface as ui

def main():
    if 'user_id' not in st.session_state:
        st.session_state.user_id = None
    if 'username' not in st.session_state:
        st.session_state.username = None
    if 'current_question' not in st.session_state:
        st.session_state.current_question = None
    if 'feedback' not in st.session_state:
        st.session_state.feedback = None

    # 2. Настройка конфигурации страницы
    st.set_page_config(
        page_title="EnglishCard - Изучение английского",
        page_icon="📚",
        layout="wide"
    )

    # 3. Инициализация базы данных
    try:
        db.init_database()
    except Exception as e:
        st.error(f"Ошибка подключения к БД: {e}")
        return

    # 4. Отрисовка интерфейса
    ui.render_app()

if __name__ == "__main__":
    main()
