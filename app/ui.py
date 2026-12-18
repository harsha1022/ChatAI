"""Streamlit user interface for authentication, sidebar chat history, and Gemini chat."""

from __future__ import annotations

import html
from typing import Optional

import streamlit as st

from app.auth import (
    AuthError,
    AuthService,
    get_current_user,
    login_session,
    logout_session,
)
from app.chat_service import (
    DEFAULT_CHAT_TITLE,
    ChatError,
    ChatNotFoundError,
    ChatService,
    Conversation,
)
from app.config import Settings
from app.gemini_service import GeminiService, GeminiServiceError


STARTER_PROMPTS = [
    "Explain how HTTPS works in simple terms.",
    "Write a Python function to parse and validate JSON safely.",
    "Help me plan a productive 3-step study schedule for algorithms.",
    "Summarize the pros and cons of SQL vs NoSQL databases.",
]


def _get_theme_tokens(theme: str) -> dict[str, str]:
    if theme == "light":
        return {
            "bg": "#ffffff",
            "sidebar_bg": "#f7f7f8",
            "surface": "#f3f4f6",
            "surface_hover": "#e5e7eb",
            "text": "#111827",
            "muted": "#6b7280",
            "border": "#e5e7eb",
            "accent": "#10a37f",
            "accent_hover": "#0d8a6b",
            "user_bubble": "#f3f4f6",
            "assistant_bubble": "#ffffff",
            "input_bg": "#ffffff",
        }
    return {
        "bg": "#0f1117",
        "sidebar_bg": "#171923",
        "surface": "#1e222d",
        "surface_hover": "#2a3040",
        "text": "#ececf1",
        "muted": "#9ca3af",
        "border": "#2e3440",
        "accent": "#10a37f",
        "accent_hover": "#15b890",
        "user_bubble": "#1e222d",
        "assistant_bubble": "#141720",
        "input_bg": "#1e222d",
    }


def apply_theme_styles(theme: str) -> None:
    """Inject responsive ChatGPT-inspired CSS for light or dark mode."""
    t = _get_theme_tokens(theme)
    st.markdown(
        f"""
        <style>
        .stApp {{
            background-color: {t["bg"]};
            color: {t["text"]};
        }}
        [data-testid="stHeader"] {{
            background-color: transparent;
        }}
        [data-testid="stSidebar"] {{
            background-color: {t["sidebar_bg"]};
            border-right: 1px solid {t["border"]};
        }}
        [data-testid="stSidebar"] * {{
            color: {t["text"]};
        }}
        .stTextInput input, .stTextArea textarea {{
            background-color: {t["input_bg"]} !important;
            color: {t["text"]} !important;
            border: 1px solid {t["border"]} !important;
            border-radius: 0.6rem !important;
        }}
        [data-testid="stChatInput"] textarea {{
            background-color: {t["input_bg"]} !important;
            color: {t["text"]} !important;
        }}
        [data-testid="stChatMessage"] {{
            border-radius: 0.85rem;
            padding: 0.85rem 1rem;
            margin-bottom: 0.5rem;
            border: 1px solid {t["border"]};
            background-color: {t["assistant_bubble"]};
        }}
        div.stButton > button[kind="primary"],
        div.stButton > button[data-testid="stBaseButton-primary"],
        div.stFormSubmitButton > button[kind="primaryFormSubmit"],
        div.stFormSubmitButton > button[data-testid="stBaseButton-primaryFormSubmit"] {{
            background-color: {t["accent"]};
            border-color: {t["accent"]};
            color: #ffffff;
            border-radius: 0.6rem;
            font-weight: 500;
        }}
        div.stButton > button[kind="primary"]:hover,
        div.stButton > button[data-testid="stBaseButton-primary"]:hover,
        div.stFormSubmitButton > button[kind="primaryFormSubmit"]:hover,
        div.stFormSubmitButton > button[data-testid="stBaseButton-primaryFormSubmit"]:hover {{
            background-color: {t["accent_hover"]};
            border-color: {t["accent_hover"]};
        }}
        div.stButton > button[kind="secondary"],
        div.stButton > button[data-testid="stBaseButton-secondary"] {{
            background-color: {t["surface"]};
            border: 1px solid {t["border"]};
            color: {t["text"]};
            border-radius: 0.6rem;
        }}
        div.stButton > button[kind="secondary"]:hover,
        div.stButton > button[data-testid="stBaseButton-secondary"]:hover {{
            background-color: {t["surface_hover"]};
        }}
        .chat-header-bar {{
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding-bottom: 0.75rem;
            margin-bottom: 1rem;
            border-bottom: 1px solid {t["border"]};
        }}
        .chat-title-text {{
            font-size: 1.2rem;
            font-weight: 600;
            color: {t["text"]};
            margin: 0;
        }}
        .model-badge {{
            font-size: 0.78rem;
            color: {t["muted"]};
            background-color: {t["surface"]};
            border: 1px solid {t["border"]};
            padding: 0.25rem 0.65rem;
            border-radius: 999px;
        }}
        .auth-hero {{
            text-align: center;
            padding: 1.5rem 0 1rem 0;
        }}
        .auth-hero h1 {{
            margin-bottom: 0.25rem;
            font-size: 2rem;
            color: {t["text"]};
        }}
        .auth-hero p {{
            color: {t["muted"]};
            margin-top: 0;
        }}
        .welcome-box {{
            text-align: center;
            padding: 2.5rem 1rem 1.5rem 1rem;
        }}
        .welcome-box h2 {{
            color: {t["text"]};
            margin-bottom: 0.4rem;
        }}
        .welcome-box p {{
            color: {t["muted"]};
            margin-top: 0;
        }}
        .sidebar-user-card {{
            padding: 0.6rem 0.75rem;
            border-radius: 0.6rem;
            background-color: {t["surface"]};
            border: 1px solid {t["border"]};
            margin-bottom: 0.6rem;
        }}
        .sidebar-user-name {{
            font-weight: 600;
            font-size: 0.92rem;
            color: {t["text"]};
        }}
        .sidebar-user-email {{
            font-size: 0.78rem;
            color: {t["muted"]};
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_theme_toggle() -> None:
    """Render dark/light mode toggle inside the sidebar."""
    current = st.session_state.get("theme", "dark")
    is_dark = st.toggle("Dark theme", value=(current == "dark"), key="theme_toggle")
    desired = "dark" if is_dark else "light"
    if desired != current:
        st.session_state["theme"] = desired
        st.rerun()


def render_auth_view(auth_service: AuthService, settings: Settings) -> None:
    """Render login and registration tabs."""
    _, center_col, _ = st.columns([1, 1.5, 1])

    with center_col:
        st.markdown(
            f"""
            <div class="auth-hero">
                <h1>{html.escape(settings.app_title)}</h1>
                <p>Sign in or create an account to start chatting with Gemini.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        login_tab, register_tab = st.tabs(["Sign In", "Create Account"])

        with login_tab:
            with st.form("login_form", clear_on_submit=False):
                identifier = st.text_input("Username or Email", placeholder="alex or alex@example.com")
                password = st.text_input("Password", type="password", placeholder="Enter your password")
                submitted = st.form_submit_button("Sign In", type="primary", use_container_width=True)

            if submitted:
                try:
                    user = auth_service.authenticate_user(identifier, password)
                    login_session(st.session_state, user)
                    st.rerun()
                except AuthError as exc:
                    st.error(str(exc))

        with register_tab:
            with st.form("register_form", clear_on_submit=False):
                username = st.text_input("Username", placeholder="3-30 chars (letters, numbers, . _ -)")
                email = st.text_input("Email", placeholder="alex@example.com")
                password = st.text_input(
                    "Password",
                    type="password",
                    placeholder="At least 8 characters with letters & numbers",
                )
                confirm_password = st.text_input(
                    "Confirm Password",
                    type="password",
                    placeholder="Re-enter your password",
                )
                submitted = st.form_submit_button("Create Account", type="primary", use_container_width=True)

            if submitted:
                try:
                    user = auth_service.register_user(username, email, password, confirm_password)
                    login_session(st.session_state, user)
                    st.success("Account created! Signing you in...")
                    st.rerun()
                except AuthError as exc:
                    st.error(str(exc))

        st.divider()
        render_theme_toggle()


def _ensure_active_conversation(
    chat_service: ChatService,
    user_id: str,
    conversations: list[Conversation],
) -> Optional[Conversation]:
    """Ensure active_conversation_id points to a valid conversation if any exist."""
    active_id = st.session_state.get("active_conversation_id")
    if active_id:
        for conv in conversations:
            if conv.id == active_id:
                return conv

    if conversations:
        st.session_state["active_conversation_id"] = conversations[0].id
        return conversations[0]

    st.session_state["active_conversation_id"] = None
    return None


def _handle_new_chat(
    chat_service: ChatService,
    user_id: str,
    conversations: list[Conversation],
) -> None:
    """Create a new chat or reuse an existing empty New Chat at the top."""
    if conversations:
        top = conversations[0]
        if top.title == DEFAULT_CHAT_TITLE and len(chat_service.get_messages(top.id, user_id, limit=1)) == 0:
            st.session_state["active_conversation_id"] = top.id
            st.rerun()
            return

    new_conv = chat_service.create_conversation(user_id=user_id)
    st.session_state["active_conversation_id"] = new_conv.id
    st.rerun()


def render_sidebar(
    chat_service: ChatService,
    user: dict[str, str],
    conversations: list[Conversation],
    active_conv: Optional[Conversation],
    settings: Settings,
) -> None:
    """Render sidebar with New Chat button, conversation list, rename/delete controls, and logout."""
    user_id = user["id"]

    with st.sidebar:
        st.markdown(f"### {settings.app_title}")
        if st.button("+ New Chat", type="primary", use_container_width=True, key="new_chat_btn"):
            _handle_new_chat(chat_service, user_id, conversations)

        st.markdown("##### Conversations")
        if not conversations:
            st.caption("No conversations yet. Start chatting to create one.")
        else:
            for conv in conversations:
                is_active = active_conv is not None and conv.id == active_conv.id
                col_title, col_actions = st.columns([0.8, 0.2], gap="small")

                with col_title:
                    btn_type = "primary" if is_active else "secondary"
                    display_title = conv.title if len(conv.title) <= 28 else conv.title[:25] + "..."
                    if st.button(
                        display_title,
                        key=f"select_conv_{conv.id}",
                        type=btn_type,
                        use_container_width=True,
                        help=conv.title,
                    ):
                        st.session_state["active_conversation_id"] = conv.id
                        st.rerun()

                with col_actions:
                    with st.popover("⋯", use_container_width=True):
                        new_title = st.text_input(
                            "Rename chat",
                            value=conv.title,
                            max_chars=100,
                            key=f"rename_input_{conv.id}",
                        )
                        if st.button("Save name", key=f"save_rename_{conv.id}", use_container_width=True):
                            try:
                                chat_service.rename_conversation(conv.id, user_id, new_title)
                                st.rerun()
                            except ChatError as exc:
                                st.error(str(exc))

                        if st.button(
                            "Delete chat",
                            key=f"delete_conv_{conv.id}",
                            use_container_width=True,
                        ):
                            try:
                                chat_service.delete_conversation(conv.id, user_id)
                                if st.session_state.get("active_conversation_id") == conv.id:
                                    st.session_state["active_conversation_id"] = None
                                st.rerun()
                            except ChatError as exc:
                                st.error(str(exc))

        st.divider()
        render_theme_toggle()

        st.markdown(
            f"""
            <div class="sidebar-user-card">
                <div class="sidebar-user-name">{html.escape(user["username"])}</div>
                <div class="sidebar-user-email">{html.escape(user["email"])}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if st.button("Logout", key="logout_btn", use_container_width=True):
            logout_session(st.session_state)
            st.rerun()


def _process_user_prompt(
    prompt: str,
    user_id: str,
    active_conv: Optional[Conversation],
    chat_service: ChatService,
    gemini_service: GeminiService,
    settings: Settings,
) -> None:
    """Persist user message, stream Gemini response with context, and save assistant message."""
    clean_prompt = (prompt or "").strip()
    if not clean_prompt:
        return

    if active_conv is None:
        active_conv = chat_service.create_conversation(user_id=user_id)
        st.session_state["active_conversation_id"] = active_conv.id

    try:
        prior_history = chat_service.get_messages(
            active_conv.id,
            user_id,
            limit=settings.max_context_messages,
        )
        chat_service.add_message(
            conversation_id=active_conv.id,
            user_id=user_id,
            role="user",
            content=clean_prompt,
        )
    except ChatError as exc:
        st.error(str(exc))
        return

    with st.chat_message("user"):
        st.markdown(clean_prompt)

    with st.chat_message("assistant"):
        placeholder = st.empty()
        full_response = ""
        try:
            with st.spinner("Gemini is thinking..."):
                stream = gemini_service.stream_response(prior_history, clean_prompt)
                first_chunk = next(stream, None)
                if first_chunk:
                    full_response += first_chunk
                    placeholder.markdown(full_response + "▌")

            for chunk in stream:
                full_response += chunk
                placeholder.markdown(full_response + "▌")

            placeholder.markdown(full_response)
        except GeminiServiceError as exc:
            placeholder.empty()
            st.error(str(exc))
            return

    if full_response.strip():
        try:
            chat_service.add_message(
                conversation_id=active_conv.id,
                user_id=user_id,
                role="assistant",
                content=full_response,
            )
        except ChatError as exc:
            st.error(str(exc))
            return

    st.rerun()


def render_chat_view(
    chat_service: ChatService,
    gemini_service: GeminiService,
    settings: Settings,
) -> None:
    """Render the main authenticated ChatGPT-style interface."""
    user = get_current_user(st.session_state)
    if user is None:
        return

    user_id = user["id"]
    conversations = chat_service.list_conversations(user_id)
    active_conv = _ensure_active_conversation(chat_service, user_id, conversations)

    render_sidebar(chat_service, user, conversations, active_conv, settings)

    header_title = active_conv.title if active_conv else "New Chat"
    st.markdown(
        f"""
        <div class="chat-header-bar">
            <h2 class="chat-title-text">{html.escape(header_title)}</h2>
            <span class="model-badge">{html.escape(settings.gemini_model)}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    messages = []
    if active_conv is not None:
        try:
            messages = chat_service.get_messages(active_conv.id, user_id)
        except ChatNotFoundError:
            st.session_state["active_conversation_id"] = None
            active_conv = None

    if not messages:
        st.markdown(
            f"""
            <div class="welcome-box">
                <h2>How can I help you today, {html.escape(user["username"])}?</h2>
                <p>Start a conversation below or choose a starter prompt.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        col1, col2 = st.columns(2)
        for idx, starter in enumerate(STARTER_PROMPTS):
            target_col = col1 if idx % 2 == 0 else col2
            with target_col:
                if st.button(starter, key=f"starter_{idx}", use_container_width=True):
                    st.session_state["pending_prompt"] = starter
                    st.rerun()
    else:
        for msg in messages:
            with st.chat_message(msg.role):
                st.markdown(msg.content)

    pending_prompt = st.session_state.pop("pending_prompt", None)
    user_input = st.chat_input("Message Gemini...")
    prompt_to_send = user_input or pending_prompt

    if prompt_to_send:
        _process_user_prompt(
            prompt=prompt_to_send,
            user_id=user_id,
            active_conv=active_conv,
            chat_service=chat_service,
            gemini_service=gemini_service,
            settings=settings,
        )
