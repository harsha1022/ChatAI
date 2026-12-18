# Gemini AI Chat

A lightweight, full-featured personal AI chatbot inspired by ChatGPT, built with **Python**, **Streamlit**, the **Google Gemini API** (`google-genai`), and **MongoDB**.

## Features

- **User Authentication**: Registration, login (by username or email), logout, input validation, and `bcrypt` password hashing.
- **User Data Isolation**: Each user has their own isolated conversations and message history enforced at the database query level.
- **Conversational AI (Google Gemini)**: Multi-turn context awareness backed by the official `google-genai` SDK with streaming responses, loading indicator, and graceful error handling.
- **Chat History Management**: Persistent MongoDB storage, sidebar conversation list, New Chat creation, auto-generated titles from first message, conversation renaming, deletion, and full history restoration.
- **Responsive UI with Theme Toggle**: Clean ChatGPT-inspired Streamlit interface with Dark and Light theme support.

## Project Structure

```text
AI Chat Bot/
├── app.py                   # Streamlit application entry point
├── app/
│   ├── __init__.py
│   ├── config.py            # Environment configuration & validation
│   ├── database.py          # MongoDB connection & index initialization
│   ├── auth.py              # Registration, login, bcrypt hashing, session helpers
│   ├── chat_service.py      # Conversation CRUD & message persistence
│   ├── gemini_service.py    # Google Gemini API client & context builder
│   └── ui.py                # Streamlit UI components & theme styling
├── tests/
│   ├── __init__.py
│   ├── test_auth.py           # Authentication & session tests
│   ├── test_chat_service.py   # Persistence, history, & isolation tests
│   ├── test_gemini_service.py # Gemini SDK integration & error handling tests
│   └── test_ui_smoke.py       # End-to-end Streamlit UI smoke tests
├── .env.example             # Environment variable template
├── .gitignore
├── requirements.txt
└── README.md
```

## Prerequisites

- **Python 3.10+** (tested on Python 3.12)
- **Google Gemini API Key** from [Google AI Studio](https://aistudio.google.com/)
- **MongoDB Atlas** cluster (or a local MongoDB instance)

## Setup & Installation

1. **Create and activate a virtual environment**

   On Windows (PowerShell):
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

   On macOS / Linux:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. **Install dependencies**

   ```bash
   pip install -r requirements.txt
   ```

3. **Configure environment variables**

   Copy `.env.example` to `.env` and fill in your credentials:

   ```powershell
   Copy-Item .env.example .env
   ```

   Edit `.env`:
   ```env
   GEMINI_API_KEY=your_actual_gemini_api_key
   GEMINI_MODEL=gemini-3.5-flash-lite
   MONGODB_URI=mongodb+srv://<username>:<password>@<cluster>.mongodb.net/?retryWrites=true&w=majority
   MONGODB_DB_NAME=ai_chatbot
   APP_TITLE=Gemini AI Chat
   MAX_CONTEXT_MESSAGES=40
   ```

   > **Security note:** Never commit `.env` to version control. `.gitignore` already excludes `.env`.

## Running the Application

Start the Streamlit server:

```bash
streamlit run app.py
```

Then open the local URL printed in the terminal (by default `http://localhost:8501`).

## Running Tests

To run the automated test suite (requires `pytest` and `mongomock`):

```bash
pip install pytest mongomock
pytest -v
```
