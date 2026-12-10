import re

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import or_, select

from app.extensions import db
from app.models import User
from app.utils import AVATAR_PALETTE, is_safe_url

auth_bp = Blueprint("auth", __name__)

USERNAME_RE = re.compile(r"^[a-zA-Z0-9_-]{3,40}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("blog.index"))

    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        email = request.form.get("email", "").strip().lower()
        display_name = request.form.get("display_name", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        errors: list[str] = []
        if not USERNAME_RE.match(username):
            errors.append("Username must be 3-40 characters using letters, numbers, '-' or '_'.")
        if not EMAIL_RE.match(email):
            errors.append("Please enter a valid email address.")
        if not display_name or len(display_name) > 80:
            errors.append("Display name is required (max 80 characters).")
        if len(password) < 8:
            errors.append("Password must be at least 8 characters long.")
        if password != confirm_password:
            errors.append("Passwords do not match.")

        if not errors:
            existing = db.session.scalar(
                select(User).where(or_(User.username == username, User.email == email))
            )
            if existing:
                if existing.username == username:
                    errors.append("That username is already taken.")
                else:
                    errors.append("An account with that email already exists.")

        if errors:
            for err in errors:
                flash(err, "error")
            return render_template(
                "auth/register.html",
                form_data={"username": username, "email": email, "display_name": display_name},
            ), 400

        color = AVATAR_PALETTE[sum(ord(c) for c in username) % len(AVATAR_PALETTE)]
        user = User(
            username=username,
            email=email,
            display_name=display_name,
            avatar_color=color,
        )
        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        login_user(user)
        flash(f"Welcome aboard, {user.display_name}!", "success")
        return redirect(url_for("blog.index"))

    return render_template("auth/register.html", form_data={})


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("blog.index"))

    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip().lower()
        password = request.form.get("password", "")
        remember = request.form.get("remember") == "on"

        user = db.session.scalar(
            select(User).where(or_(User.username == identifier, User.email == identifier))
        )
        if user is None or not user.check_password(password):
            flash("Invalid username/email or password.", "error")
            return render_template("auth/login.html", identifier=identifier), 401

        login_user(user, remember=remember)
        flash(f"Welcome back, {user.display_name}.", "success")

        next_url = request.args.get("next")
        if next_url and is_safe_url(next_url):
            return redirect(next_url)
        return redirect(url_for("blog.index"))

    return render_template("auth/login.html", identifier="")


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    flash("You have been signed out.", "info")
    return redirect(url_for("blog.index"))


@auth_bp.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    if request.method == "POST":
        action = request.form.get("action", "profile")

        if action == "profile":
            display_name = request.form.get("display_name", "").strip()
            bio = request.form.get("bio", "").strip()
            avatar_color = request.form.get("avatar_color", "").strip()

            if not display_name or len(display_name) > 80:
                flash("Display name is required (max 80 characters).", "error")
                return render_template("auth/settings.html", palette=AVATAR_PALETTE), 400
            if len(bio) > 500:
                flash("Bio cannot exceed 500 characters.", "error")
                return render_template("auth/settings.html", palette=AVATAR_PALETTE), 400

            current_user.display_name = display_name
            current_user.bio = bio
            if avatar_color in AVATAR_PALETTE:
                current_user.avatar_color = avatar_color
            db.session.commit()
            flash("Profile updated.", "success")
            return redirect(url_for("auth.settings"))

        if action == "password":
            current_pw = request.form.get("current_password", "")
            new_pw = request.form.get("new_password", "")
            confirm_pw = request.form.get("confirm_password", "")

            if not current_user.check_password(current_pw):
                flash("Current password is incorrect.", "error")
                return render_template("auth/settings.html", palette=AVATAR_PALETTE), 400
            if len(new_pw) < 8:
                flash("New password must be at least 8 characters long.", "error")
                return render_template("auth/settings.html", palette=AVATAR_PALETTE), 400
            if new_pw != confirm_pw:
                flash("New passwords do not match.", "error")
                return render_template("auth/settings.html", palette=AVATAR_PALETTE), 400

            current_user.set_password(new_pw)
            db.session.commit()
            flash("Password updated successfully.", "success")
            return redirect(url_for("auth.settings"))

    return render_template("auth/settings.html", palette=AVATAR_PALETTE)
