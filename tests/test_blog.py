import re
import unittest

from app import create_app
from app.extensions import db
from app.models import Comment, Post, User
from app.utils import render_markdown
from config import TestConfig


class BlogPlatformTestCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig, auto_seed=False)
        self.client = self.app.test_client()
        self.ctx = self.app.app_context()
        self.ctx.push()
        db.create_all()

        self.alice = User(username="alice", email="alice@example.com", display_name="Alice")
        self.alice.set_password("secretpass1")
        self.bob = User(username="bob", email="bob@example.com", display_name="Bob")
        self.bob.set_password("secretpass2")
        db.session.add_all([self.alice, self.bob])
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.ctx.pop()

    def _get_csrf(self, path: str = "/login") -> str:
        res = self.client.get(path)
        html = res.get_data(as_text=True)
        match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
        if not match:
            match = re.search(r'name="csrf-token"\s+content="([^"]+)"', html)
        self.assertIsNotNone(match, f"CSRF token not found on {path}")
        return match.group(1)

    def _login(self, identifier: str, password: str):
        token = self._get_csrf("/login")
        return self.client.post(
            "/login",
            data={"csrf_token": token, "identifier": identifier, "password": password},
            follow_redirects=True,
        )

    def test_register_login_and_logout(self):
        token = self._get_csrf("/register")
        res = self.client.post(
            "/register",
            data={
                "csrf_token": token,
                "display_name": "Charlie Day",
                "username": "charlie",
                "email": "charlie@example.com",
                "password": "password123",
                "confirm_password": "password123",
            },
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn("Welcome aboard, Charlie Day!", res.get_data(as_text=True))

        logout_token = self._get_csrf("/")
        res = self.client.post("/logout", data={"csrf_token": logout_token}, follow_redirects=True)
        self.assertEqual(res.status_code, 200)
        self.assertIn("You have been signed out.", res.get_data(as_text=True))

    def test_csrf_is_enforced(self):
        res = self.client.post("/login", data={"identifier": "alice", "password": "secretpass1"})
        self.assertEqual(res.status_code, 403)

    def test_create_edit_draft_and_delete_post(self):
        self._login("alice", "secretpass1")
        token = self._get_csrf("/write")

        # Save as draft first
        res = self.client.post(
            "/write",
            data={
                "csrf_token": token,
                "title": "My First Flask Post",
                "summary": "Learning Flask cleanly",
                "tags": "Python, Flask",
                "content": "# Hello World\n\nThis is **markdown**.",
                "action": "draft",
            },
            follow_redirects=True,
        )
        self.assertEqual(res.status_code, 200)
        body = res.get_data(as_text=True)
        self.assertIn("Draft Preview", body)
        self.assertIn("<strong>markdown</strong>", body)

        post = db.session.scalar(db.select(Post).where(Post.title == "My First Flask Post"))
        self.assertIsNotNone(post)
        self.assertFalse(post.is_published)

        # Logout and verify Bob cannot see Alice's draft
        self.client.post("/logout", data={"csrf_token": self._get_csrf("/")})
        self._login("bob", "secretpass2")
        res_hidden = self.client.get(f"/post/{post.slug}")
        self.assertEqual(res_hidden.status_code, 404)

        # Bob cannot edit or delete Alice's post
        res_edit_forbidden = self.client.get(f"/post/{post.slug}/edit")
        self.assertEqual(res_edit_forbidden.status_code, 403)
        res_del_forbidden = self.client.post(
            f"/post/{post.slug}/delete", data={"csrf_token": self._get_csrf("/")}
        )
        self.assertEqual(res_del_forbidden.status_code, 403)

        # Alice logs back in and publishes it
        self.client.post("/logout", data={"csrf_token": self._get_csrf("/")})
        self._login("alice", "secretpass1")
        edit_token = self._get_csrf(f"/post/{post.slug}/edit")
        res_pub = self.client.post(
            f"/post/{post.slug}/edit",
            data={
                "csrf_token": edit_token,
                "title": "My First Flask Post Updated",
                "summary": "Updated summary",
                "tags": "Python, Flask",
                "content": "# Updated\n\nNow published!",
                "action": "publish",
            },
            follow_redirects=True,
        )
        self.assertEqual(res_pub.status_code, 200)
        self.assertIn("Article updated.", res_pub.get_data(as_text=True))

        db.session.refresh(post)
        self.assertTrue(post.is_published)

        # Feed search and tag filter find the published post
        res_search = self.client.get("/?q=Updated")
        self.assertIn("My First Flask Post Updated", res_search.get_data(as_text=True))
        res_tag = self.client.get("/?tag=flask")
        self.assertIn("My First Flask Post Updated", res_tag.get_data(as_text=True))

        # Delete post
        del_token = self._get_csrf("/dashboard")
        res_del = self.client.post(
            f"/post/{post.slug}/delete", data={"csrf_token": del_token}, follow_redirects=True
        )
        self.assertEqual(res_del.status_code, 200)
        self.assertIsNone(db.session.get(Post, post.id))

    def test_likes_bookmarks_and_comments_api(self):
        post = Post(
            title="API Interaction Post",
            slug="api-interaction-post",
            summary="Summary",
            content="Body content",
            is_published=True,
            author_id=self.alice.id,
        )
        db.session.add(post)
        db.session.commit()

        self._login("bob", "secretpass2")
        csrf = self._get_csrf(f"/post/{post.slug}")

        # Toggle like via API
        like_res = self.client.post(
            f"/api/posts/{post.slug}/like", headers={"X-CSRFToken": csrf}
        )
        self.assertEqual(like_res.status_code, 200)
        self.assertEqual(like_res.get_json(), {"liked": True, "like_count": 1})

        # Toggle bookmark via API
        bm_res = self.client.post(
            f"/api/posts/{post.slug}/bookmark", headers={"X-CSRFToken": csrf}
        )
        self.assertEqual(bm_res.status_code, 200)
        self.assertEqual(bm_res.get_json(), {"bookmarked": True})

        bm_page = self.client.get("/bookmarks")
        self.assertIn("API Interaction Post", bm_page.get_data(as_text=True))

        # Add comment
        cmt_res = self.client.post(
            f"/post/{post.slug}/comment",
            data={"csrf_token": csrf, "body": "Great read!"},
            follow_redirects=True,
        )
        self.assertEqual(cmt_res.status_code, 200)
        self.assertIn("Great read!", cmt_res.get_data(as_text=True))

        comment = db.session.scalar(db.select(Comment).where(Comment.post_id == post.id))
        self.assertIsNotNone(comment)

        # Delete comment
        del_res = self.client.post(
            f"/comment/{comment.id}/delete",
            data={"csrf_token": csrf},
            follow_redirects=True,
        )
        self.assertEqual(del_res.status_code, 200)
        self.assertIsNone(db.session.get(Comment, comment.id))

    def test_markdown_xss_is_escaped(self):
        rendered = str(render_markdown('<script>alert("xss")</script>\n\n[bad](javascript:alert(1))'))
        self.assertNotIn("<script>", rendered)
        self.assertIn("&lt;script&gt;", rendered)
        self.assertNotIn("javascript:", rendered)


if __name__ == "__main__":
    unittest.main()
