from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import desc, func, or_, select

from app.extensions import db
from app.models import Bookmark, Comment, Post, PostLike, Tag, User, post_tags
from app.utils import (
    estimate_reading_time,
    generate_unique_slug,
    is_safe_href,
    save_uploaded_image,
    slugify,
)

blog_bp = Blueprint("blog", __name__)


def _parse_tags(raw_tags: str) -> list[Tag]:
    names = []
    seen_slugs = set()
    for part in (raw_tags or "").split(","):
        cleaned = " ".join(part.strip().split())
        if not cleaned or len(cleaned) > 40:
            continue
        tag_slug = slugify(cleaned, max_length=45)
        if tag_slug in seen_slugs:
            continue
        seen_slugs.add(tag_slug)
        names.append((cleaned, tag_slug))

    tags: list[Tag] = []
    for name, tag_slug in names[:6]:
        tag = db.session.scalar(select(Tag).where(Tag.slug == tag_slug))
        if tag is None:
            tag = Tag(name=name, slug=tag_slug)
            db.session.add(tag)
        tags.append(tag)
    return tags


def _get_popular_tags(limit: int = 12) -> list[tuple[Tag, int]]:
    stmt = (
        select(Tag, func.count(Post.id).label("post_count"))
        .join(post_tags, Tag.id == post_tags.c.tag_id)
        .join(Post, Post.id == post_tags.c.post_id)
        .where(Post.is_published.is_(True))
        .group_by(Tag.id)
        .order_by(desc("post_count"), Tag.name.asc())
        .limit(limit)
    )
    return list(db.session.execute(stmt).all())


@blog_bp.route("/")
def index():
    page = max(1, request.args.get("page", 1, type=int))
    query_text = request.args.get("q", "").strip()
    tag_slug = request.args.get("tag", "").strip()
    sort = request.args.get("sort", "latest").strip()

    stmt = select(Post).where(Post.is_published.is_(True))
    active_tag = None

    if tag_slug:
        active_tag = db.session.scalar(select(Tag).where(Tag.slug == tag_slug))
        if active_tag:
            stmt = stmt.where(Post.tags.any(Tag.id == active_tag.id))
        else:
            stmt = stmt.where(Post.id == -1)

    if query_text:
        pattern = f"%{query_text}%"
        stmt = stmt.where(
            or_(
                Post.title.ilike(pattern),
                Post.summary.ilike(pattern),
                Post.content.ilike(pattern),
            )
        )

    if sort == "popular":
        stmt = stmt.order_by(Post.views.desc(), Post.created_at.desc())
    else:
        sort = "latest"
        stmt = stmt.order_by(Post.created_at.desc())

    per_page = current_app.config.get("POSTS_PER_PAGE", 6)
    pagination = db.paginate(stmt, page=page, per_page=per_page, error_out=False)

    popular_tags = _get_popular_tags()
    return render_template(
        "blog/index.html",
        posts=pagination.items,
        pagination=pagination,
        popular_tags=popular_tags,
        active_tag=active_tag,
        query_text=query_text,
        sort=sort,
    )


@blog_bp.route("/post/<slug>")
def post_detail(slug: str):
    post = db.session.scalar(select(Post).where(Post.slug == slug))
    if post is None:
        abort(404)

    if not post.is_published:
        if not current_user.is_authenticated or current_user.id != post.author_id:
            abort(404)

    if post.is_published:
        post.views += 1
        db.session.commit()

    related_posts = []
    if post.tags:
        tag_ids = [t.id for t in post.tags]
        rel_stmt = (
            select(Post)
            .where(Post.is_published.is_(True), Post.id != post.id, Post.tags.any(Tag.id.in_(tag_ids)))
            .order_by(Post.created_at.desc())
            .limit(3)
        )
        related_posts = list(db.session.scalars(rel_stmt).all())

    return render_template(
        "blog/post_detail.html",
        post=post,
        reading_time=estimate_reading_time(post.content),
        liked=post.is_liked_by(current_user),
        bookmarked=post.is_bookmarked_by(current_user),
        related_posts=related_posts,
    )


@blog_bp.route("/write", methods=["GET", "POST"])
@login_required
def create_post():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        summary = request.form.get("summary", "").strip()
        content = request.form.get("content", "").strip()
        cover_image_url = request.form.get("cover_image", "").strip()
        raw_tags = request.form.get("tags", "")
        is_published = request.form.get("action") != "draft"

        errors: list[str] = []
        if not title or len(title) > 180:
            errors.append("Title is required (max 180 characters).")
        if len(summary) > 320:
            errors.append("Summary cannot exceed 320 characters.")
        if not content:
            errors.append("Article content cannot be empty.")

        final_cover = ""
        uploaded_file = request.files.get("cover_file")
        if uploaded_file and uploaded_file.filename:
            try:
                final_cover = save_uploaded_image(uploaded_file) or ""
            except ValueError as exc:
                errors.append(str(exc))
        elif cover_image_url:
            if is_safe_href(cover_image_url, allow_relative=True):
                final_cover = cover_image_url
            else:
                errors.append("Cover image URL must start with http://, https://, or /.")

        if errors:
            for err in errors:
                flash(err, "error")
            return render_template(
                "blog/editor.html",
                mode="create",
                post=None,
                form_data={
                    "title": title,
                    "summary": summary,
                    "content": content,
                    "cover_image": cover_image_url,
                    "tags": raw_tags,
                },
            ), 400

        if not summary:
            plain = " ".join(content.replace("#", "").replace("`", "").split())
            summary = (plain[:177] + "...") if len(plain) > 180 else plain

        post = Post(
            title=title,
            slug=generate_unique_slug(Post, title),
            summary=summary,
            content=content,
            cover_image=final_cover,
            is_published=is_published,
            author_id=current_user.id,
        )
        post.tags = _parse_tags(raw_tags)
        db.session.add(post)
        db.session.commit()

        flash("Article published!" if is_published else "Draft saved.", "success")
        return redirect(url_for("blog.post_detail", slug=post.slug))

    return render_template("blog/editor.html", mode="create", post=None, form_data={})


@blog_bp.route("/post/<slug>/edit", methods=["GET", "POST"])
@login_required
def edit_post(slug: str):
    post = db.session.scalar(select(Post).where(Post.slug == slug))
    if post is None:
        abort(404)
    if post.author_id != current_user.id:
        abort(403)

    if request.method == "POST":
        title = request.form.get("title", "").strip()
        summary = request.form.get("summary", "").strip()
        content = request.form.get("content", "").strip()
        cover_image_url = request.form.get("cover_image", "").strip()
        raw_tags = request.form.get("tags", "")
        action = request.form.get("action", "publish")
        is_published = action != "draft"

        errors: list[str] = []
        if not title or len(title) > 180:
            errors.append("Title is required (max 180 characters).")
        if len(summary) > 320:
            errors.append("Summary cannot exceed 320 characters.")
        if not content:
            errors.append("Article content cannot be empty.")

        final_cover = post.cover_image
        uploaded_file = request.files.get("cover_file")
        if uploaded_file and uploaded_file.filename:
            try:
                final_cover = save_uploaded_image(uploaded_file) or post.cover_image
            except ValueError as exc:
                errors.append(str(exc))
        elif cover_image_url != post.cover_image:
            if not cover_image_url:
                final_cover = ""
            elif is_safe_href(cover_image_url, allow_relative=True):
                final_cover = cover_image_url
            else:
                errors.append("Cover image URL must start with http://, https://, or /.")

        if errors:
            for err in errors:
                flash(err, "error")
            return render_template(
                "blog/editor.html",
                mode="edit",
                post=post,
                form_data={
                    "title": title,
                    "summary": summary,
                    "content": content,
                    "cover_image": cover_image_url,
                    "tags": raw_tags,
                },
            ), 400

        if title != post.title:
            post.slug = generate_unique_slug(Post, title, exclude_id=post.id)

        post.title = title
        post.summary = summary or post.summary
        post.content = content
        post.cover_image = final_cover
        post.is_published = is_published
        post.tags = _parse_tags(raw_tags)
        db.session.commit()

        flash("Article updated.", "success")
        return redirect(url_for("blog.post_detail", slug=post.slug))

    form_data = {
        "title": post.title,
        "summary": post.summary,
        "content": post.content,
        "cover_image": post.cover_image,
        "tags": ", ".join(t.name for t in post.tags),
    }
    return render_template("blog/editor.html", mode="edit", post=post, form_data=form_data)


@blog_bp.route("/post/<slug>/delete", methods=["POST"])
@login_required
def delete_post(slug: str):
    post = db.session.scalar(select(Post).where(Post.slug == slug))
    if post is None:
        abort(404)
    if post.author_id != current_user.id:
        abort(403)

    db.session.delete(post)
    db.session.commit()
    flash("Article deleted.", "info")
    return redirect(url_for("blog.dashboard"))


@blog_bp.route("/post/<slug>/comment", methods=["POST"])
@login_required
def add_comment(slug: str):
    post = db.session.scalar(select(Post).where(Post.slug == slug))
    if post is None or (not post.is_published and post.author_id != current_user.id):
        abort(404)

    body = request.form.get("body", "").strip()
    if not body:
        flash("Comment cannot be empty.", "error")
        return redirect(url_for("blog.post_detail", slug=slug) + "#comments")
    if len(body) > 2000:
        flash("Comment cannot exceed 2000 characters.", "error")
        return redirect(url_for("blog.post_detail", slug=slug) + "#comments")

    comment = Comment(body=body, author_id=current_user.id, post_id=post.id)
    db.session.add(comment)
    db.session.commit()
    flash("Comment posted.", "success")
    return redirect(url_for("blog.post_detail", slug=slug) + f"#comment-{comment.id}")


@blog_bp.route("/comment/<int:comment_id>/delete", methods=["POST"])
@login_required
def delete_comment(comment_id: int):
    comment = db.session.get(Comment, comment_id)
    if comment is None:
        abort(404)
    if comment.author_id != current_user.id and comment.post.author_id != current_user.id:
        abort(403)

    slug = comment.post.slug
    db.session.delete(comment)
    db.session.commit()
    flash("Comment removed.", "info")
    return redirect(url_for("blog.post_detail", slug=slug) + "#comments")


@blog_bp.route("/post/<slug>/like", methods=["POST"])
@login_required
def toggle_like(slug: str):
    post = db.session.scalar(select(Post).where(Post.slug == slug, Post.is_published.is_(True)))
    if post is None:
        abort(404)

    existing = db.session.scalar(
        select(PostLike).where(PostLike.post_id == post.id, PostLike.user_id == current_user.id)
    )
    if existing:
        db.session.delete(existing)
    else:
        db.session.add(PostLike(post_id=post.id, user_id=current_user.id))
    db.session.commit()
    return redirect(url_for("blog.post_detail", slug=slug))


@blog_bp.route("/post/<slug>/bookmark", methods=["POST"])
@login_required
def toggle_bookmark(slug: str):
    post = db.session.scalar(select(Post).where(Post.slug == slug, Post.is_published.is_(True)))
    if post is None:
        abort(404)

    existing = db.session.scalar(
        select(Bookmark).where(Bookmark.post_id == post.id, Bookmark.user_id == current_user.id)
    )
    if existing:
        db.session.delete(existing)
        flash("Removed from bookmarks.", "info")
    else:
        db.session.add(Bookmark(post_id=post.id, user_id=current_user.id))
        flash("Saved to bookmarks.", "success")
    db.session.commit()
    return redirect(url_for("blog.post_detail", slug=slug))


@blog_bp.route("/u/<username>")
def author_profile(username: str):
    author = db.session.scalar(select(User).where(User.username == username.lower()))
    if author is None:
        abort(404)

    stmt = select(Post).where(Post.author_id == author.id, Post.is_published.is_(True)).order_by(
        Post.created_at.desc()
    )
    published_posts = list(db.session.scalars(stmt).all())
    total_views = sum(p.views for p in published_posts)
    total_likes = sum(p.like_count for p in published_posts)

    return render_template(
        "blog/profile.html",
        author=author,
        posts=published_posts,
        total_views=total_views,
        total_likes=total_likes,
    )


@blog_bp.route("/dashboard")
@login_required
def dashboard():
    stmt = (
        select(Post)
        .where(Post.author_id == current_user.id)
        .order_by(Post.updated_at.desc(), Post.created_at.desc())
    )
    all_posts = list(db.session.scalars(stmt).all())
    published_posts = [p for p in all_posts if p.is_published]
    draft_posts = [p for p in all_posts if not p.is_published]

    stats = {
        "published_count": len(published_posts),
        "draft_count": len(draft_posts),
        "total_views": sum(p.views for p in all_posts),
        "total_likes": sum(p.like_count for p in all_posts),
    }
    return render_template(
        "blog/dashboard.html",
        published_posts=published_posts,
        draft_posts=draft_posts,
        stats=stats,
    )


@blog_bp.route("/bookmarks")
@login_required
def bookmarks():
    stmt = (
        select(Post)
        .join(Bookmark, Bookmark.post_id == Post.id)
        .where(Bookmark.user_id == current_user.id, Post.is_published.is_(True))
        .order_by(Bookmark.created_at.desc())
    )
    saved_posts = list(db.session.scalars(stmt).all())
    return render_template("blog/bookmarks.html", posts=saved_posts)
