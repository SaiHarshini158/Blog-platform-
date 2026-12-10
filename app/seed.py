from datetime import datetime, timedelta, timezone

import click
from sqlalchemy import func, select

from app.extensions import db
from app.models import Comment, Post, PostLike, Tag, User
from app.utils import slugify


def seed_database_if_empty() -> bool:
    existing_users = db.session.scalar(select(func.count(User.id)))
    if existing_users and existing_users > 0:
        return False
    seed_database()
    return True


def seed_database() -> None:
    now = datetime.now(timezone.utc)

    elena = User(
        username="elena",
        email="elena@inkwell.dev",
        display_name="Elena Rostova",
        bio="Systems engineer writing about Flask architecture, SQLite performance, and calm software.",
        avatar_color="#2b59c3",
    )
    elena.set_password("password123")

    marcus = User(
        username="marcus",
        email="marcus@inkwell.dev",
        display_name="Marcus Vance",
        bio="Designer and frontend tinkerer exploring typography, CSS grids, and accessible web interfaces.",
        avatar_color="#0f766e",
    )
    marcus.set_password("password123")

    db.session.add_all([elena, marcus])
    db.session.flush()

    tag_map: dict[str, Tag] = {}
    for name in ["Python", "Flask", "Architecture", "Design", "Typography", "Web", "SQLite"]:
        tag = Tag(name=name, slug=slugify(name))
        db.session.add(tag)
        tag_map[name] = tag
    db.session.flush()

    posts_data = [
        {
            "title": "Why Small, Readable Flask Apps Age Better",
            "slug": "why-small-readable-flask-apps-age-better",
            "summary": "A practical guide to organizing blueprints, models, and templates without over-engineering your backend.",
            "author": elena,
            "tags": ["Python", "Flask", "Architecture"],
            "views": 412,
            "created_at": now - timedelta(days=5),
            "content": """# Simplicity as a Feature

When starting a new web project, it is tempting to reach for layers of abstractions before you even have ten routes. **Flask** shines because it lets your codebase stay proportionate to your actual problem.

## Three Rules That Keep Codebases Calm

1. **Use an application factory** (`create_app`) so testing and production configs never collide.
2. **Group routes by domain** into focused blueprints (`auth`, `blog`, `api`).
3. **Keep templates dumb** by preparing view models or clean query helpers in Python.

> "Perfection is achieved, not when there is nothing more to add, but when there is nothing left to take away." — Antoine de Saint-Exupéry

Here is how a clean blueprint registration looks:

```python
def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)
    db.init_app(app)
    app.register_blueprint(blog_bp)
    return app
```

When every file has a clear job, onboarding new contributors—or returning to your own code six months later—takes minutes instead of days.""",
        },
        {
            "title": "Editorial Typography on the Modern Web",
            "slug": "editorial-typography-on-the-modern-web",
            "summary": "How line length, contrast, and intentional serif pairings turn ordinary blog posts into a pleasure to read.",
            "author": marcus,
            "tags": ["Design", "Typography", "Web"],
            "views": 289,
            "created_at": now - timedelta(days=3),
            "content": """# Designing for Long-Form Reading

Most blogs fail readers before the first paragraph ends—not because of bad writing, but because of cramped margins and harsh contrast.

## Measures That Matter

- **Optimal line measure**: Aim for `60ch` to `72ch` per line so the eye tracks effortlessly.
- **Generous line height**: Body copy breathes at `1.65` to `1.75`.
- **Warm paper tones**: Off-white surfaces (`#faf9f6`) reduce glare compared to pure `#ffffff`.

### Pairing Display and Body Faces

A crisp serif headline anchors the page with editorial authority, while a neutral sans-serif UI keeps navigation buttons, timestamps, and metadata scannable.

---

Try toggling the **Dark / Light** theme in the top bar to see how contrast adapts without losing warmth.""",
        },
        {
            "title": "Shipping Fast with SQLite in Production",
            "slug": "shipping-fast-with-sqlite-in-production",
            "summary": "Before provisioning a managed database cluster, see how far a tuned SQLite setup and clean indexes can carry your blog.",
            "author": elena,
            "tags": ["SQLite", "Python", "Architecture"],
            "views": 195,
            "created_at": now - timedelta(days=1),
            "content": """# The Unreasonable Effectiveness of SQLite

For read-heavy applications like blogs, portfolios, and documentation hubs, SQLite eliminates network round-trips completely—your database lives right beside your application process.

## Practical Tips

- Index columns you filter or sort by (`slug`, `is_published`, `created_at`).
- Use `SQLAlchemy` 2.0 `select()` queries so N+1 traps are obvious and easy to optimize.
- Back up the single `.db` file on a schedule.

```sql
CREATE INDEX ix_posts_published_created
ON posts (is_published, created_at DESC);
```

Start simple, measure real bottlenecks, and scale only when actual traffic asks for it.""",
        },
        {
            "title": "Drafting Great Technical Stories (Unpublished Notes)",
            "slug": "drafting-great-technical-stories",
            "summary": "Private checklist for turning rough engineering notes into clear narratives.",
            "author": elena,
            "tags": ["Architecture"],
            "views": 0,
            "is_published": False,
            "created_at": now - timedelta(hours=6),
            "content": """# Story Outline

- Start with the concrete failure or tension.
- Show the before and after code snippet.
- Summarize the trade-offs honestly.""",
        },
    ]

    created_posts: list[Post] = []
    for item in posts_data:
        post = Post(
            title=item["title"],
            slug=item["slug"],
            summary=item["summary"],
            content=item["content"],
            author_id=item["author"].id,
            views=item["views"],
            is_published=item.get("is_published", True),
            created_at=item["created_at"],
            updated_at=item["created_at"],
        )
        post.tags = [tag_map[t] for t in item["tags"]]
        db.session.add(post)
        created_posts.append(post)

    db.session.flush()

    db.session.add_all(
        [
            Comment(
                body="Completely agree with rule #1. An app factory saves so much pain once you start writing tests.",
                author_id=marcus.id,
                post_id=created_posts[0].id,
                created_at=now - timedelta(days=4),
            ),
            Comment(
                body="The 65ch line-width tip made an immediate difference on my personal site.",
                author_id=elena.id,
                post_id=created_posts[1].id,
                created_at=now - timedelta(days=2),
            ),
            PostLike(user_id=marcus.id, post_id=created_posts[0].id),
            PostLike(user_id=elena.id, post_id=created_posts[1].id),
        ]
    )
    db.session.commit()


def register_cli(app) -> None:
    @app.cli.command("seed")
    def seed_command():
        """Populate the database with sample authors, posts, tags, and comments."""
        if seed_database_if_empty():
            click.echo("Seeded database with sample content (demo login: elena / password123).")
        else:
            click.echo("Database already contains users; skipping seed.")
