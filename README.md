# Inkwell — Flask Blog Platform

A full-featured editorial blog platform built with **Flask**, **SQLAlchemy**, **Flask-Login**, and **SQLite**.

## Features

- **Editorial Feed**: Paginated story feed with search (`?q=`), topic/tag filtering (`?tag=`), and Latest / Most Read sorting.
- **Markdown Publishing**: Write and edit stories with live server-rendered Markdown preview, automatic reading-time calculation, unique URL slugs, topic tags, cover images (URL or local upload), and Draft / Publish workflow.
- **Reader Engagement**: Like articles, save bookmarks to a personal reading list, view related stories, and post/delete comments.
- **Author Profiles & Dashboard**: Public author pages (`/u/<username>`) and a writer dashboard (`/dashboard`) with view/like analytics and draft management.
- **Security**: Session-based CSRF protection on all forms and JSON endpoints, password hashing via Werkzeug, ownership checks on edits/deletes, and XSS-safe Markdown rendering.
- **Light & Dark Theme**: Editorial typography with persistent light/dark mode toggle.

## Quick Start

1. **Install dependencies** (if not already installed):
   ```bash
   pip install -r requirements.txt
   ```

2. **Run the development server**:
   ```bash
   python run.py
   ```
   Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser.

   On first launch, the SQLite database (`instance/blog.db`) is automatically created and seeded with sample stories and demo accounts:
   - Username: `elena` | Password: `password123`
   - Username: `marcus` | Password: `password123`

3. **Run the test suite**:
   ```bash
   python -m unittest discover -s tests -v
   ```

## Project Structure

```text
├── app/
│   ├── __init__.py        # App factory, CSRF guard, error handlers
│   ├── extensions.py      # SQLAlchemy & LoginManager instances
│   ├── models.py          # User, Post, Tag, Comment, PostLike, Bookmark
│   ├── seed.py            # Demo seed data & `flask seed` CLI command
│   ├── utils.py           # Safe Markdown renderer, slugs, CSRF, uploads
│   ├── routes/
│   │   ├── api.py         # JSON preview, like, and bookmark endpoints
│   │   ├── auth.py        # Register, login, logout, settings
│   │   └── blog.py        # Feed, post CRUD, comments, dashboard, profiles
│   ├── static/
│   │   ├── css/style.css  # Light/dark editorial styles
│   │   └── js/main.js     # Theme toggle, live preview, AJAX likes/bookmarks
│   └── templates/         # Jinja2 templates
├── tests/
│   └── test_blog.py       # Unit & integration tests
├── config.py              # App & test configurations
├── requirements.txt
└── run.py
```
