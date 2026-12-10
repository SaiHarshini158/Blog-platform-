from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required
from sqlalchemy import select

from app.extensions import db
from app.models import Bookmark, Post, PostLike
from app.utils import render_markdown

api_bp = Blueprint("api", __name__, url_prefix="/api")


@api_bp.route("/preview", methods=["POST"])
@login_required
def preview_markdown():
    data = request.get_json(silent=True) or {}
    content = data.get("content", "")
    return jsonify({"html": str(render_markdown(content))})


@api_bp.route("/posts/<slug>/like", methods=["POST"])
@login_required
def api_toggle_like(slug: str):
    post = db.session.scalar(select(Post).where(Post.slug == slug, Post.is_published.is_(True)))
    if post is None:
        return jsonify({"error": "Post not found"}), 404

    existing = db.session.scalar(
        select(PostLike).where(PostLike.post_id == post.id, PostLike.user_id == current_user.id)
    )
    if existing:
        db.session.delete(existing)
        liked = False
    else:
        db.session.add(PostLike(post_id=post.id, user_id=current_user.id))
        liked = True
    db.session.commit()

    return jsonify({"liked": liked, "like_count": post.like_count})


@api_bp.route("/posts/<slug>/bookmark", methods=["POST"])
@login_required
def api_toggle_bookmark(slug: str):
    post = db.session.scalar(select(Post).where(Post.slug == slug, Post.is_published.is_(True)))
    if post is None:
        return jsonify({"error": "Post not found"}), 404

    existing = db.session.scalar(
        select(Bookmark).where(Bookmark.post_id == post.id, Bookmark.user_id == current_user.id)
    )
    if existing:
        db.session.delete(existing)
        bookmarked = False
    else:
        db.session.add(Bookmark(post_id=post.id, user_id=current_user.id))
        bookmarked = True
    db.session.commit()

    return jsonify({"bookmarked": bookmarked})
