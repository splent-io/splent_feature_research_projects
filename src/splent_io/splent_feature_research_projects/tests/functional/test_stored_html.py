"""The detail page this feature ships cleans a stored description.

This feature overrides the detail page and the admin list of projects. The
detail page printed the description with | safe, so anyone who could edit a
project could put a script on the public page, and on a draft the panel's
accounts open. It now goes through the framework's rich_text filter, which
keeps the formatting an editor writes and drops scripts, event handlers and
javascript: links.

The delete button of the admin list wrote the project's title inside its
inline confirm(), so a title with a quote ended the script's string and the
rest of the title ran as script. The title now travels in a data attribute
the confirm reads.
"""

from html.parser import HTMLParser

import pytest

from splent_framework.db import db
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_projects.models import Project

# Ordinary formatting, then the three ways a stored body could run a script.
# Each hostile part carries a marker the page must not show.
BODY = (
    "<p>Plain <strong>bold</strong> and <em>italic</em> text with "
    '<a href="https://example.org/docs">a link</a>.</p>'
    "<ul><li>One item</li></ul>"
    '<script>document.title = "stored-script"</script>'
    '<img src="/static/photo.png" alt="A photo" '
    "onerror=\"alert('stored-onerror')\">"
    "<a href=\"javascript:alert('stored-js-link')\">A bad link</a>"
)

# What the cleaned body keeps, as the page writes it.
KEPT = (
    "<strong>bold</strong>",
    "<em>italic</em>",
    'href="https://example.org/docs"',
    "<li>One item</li>",
    'src="/static/photo.png"',
    "A bad link",
)

DROPPED = ("stored-script", "stored-onerror", "stored-js-link")

# A title that would end a single or a double quoted string, and the form.
TITLE = "Open \"science\" and what's ours </form><script>alert('title')</script>"


class _Forms(HTMLParser):
    """The attributes of every form on a page, decoded as a browser does."""

    def __init__(self):
        super().__init__()
        self.forms = []

    def handle_starttag(self, tag, attrs):
        if tag == "form":
            self.forms.append(dict(attrs))


def _form(html, action):
    parser = _Forms()
    parser.feed(html)
    return next(form for form in parser.forms if form.get("action") == action)


def _assert_cleaned(html):
    # The research fields block is this feature's, so the page is its file.
    assert "research-fields" in html
    for kept in KEPT:
        assert kept in html
    for marker in DROPPED:
        assert marker not in html


@pytest.fixture(autouse=True)
def _own_gate(no_access_policies):
    """The panel's own roles decide, with no access policy."""


def _project(test_client, slug, published, title="Open Science", description=BODY):
    with test_client.application.app_context():
        project = Project(
            title=title,
            slug=slug,
            description=description,
            acronym="OPEN",
            published=published,
        )
        db.session.add(project)
        db.session.commit()
        return project.id


def _sign_in_as_admin(test_client):
    with test_client.application.app_context():
        user = UserRepository().create(
            email="stored-html-research-projects@example.com",
            password="analytical",
            active=True,
            role="admin",
        )
        user_id = user.id
    with test_client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


def test_the_public_page_cleans_the_stored_description(test_client):
    _project(test_client, "open-science", published=True)
    response = test_client.get("/projects/open-science")
    assert response.status_code == 200
    _assert_cleaned(response.get_data(as_text=True))


def test_a_draft_the_panel_opens_cleans_the_stored_description(test_client):
    _project(test_client, "unannounced", published=False)
    _sign_in_as_admin(test_client)
    response = test_client.get("/projects/unannounced")
    assert response.status_code == 200
    _assert_cleaned(response.get_data(as_text=True))


def test_the_delete_confirm_reads_a_quoted_title_as_data(test_client):
    project_id = _project(
        test_client, "quoted", published=True, title=TITLE, description="<p>x</p>"
    )
    _sign_in_as_admin(test_client)
    response = test_client.get("/admin/projects")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    form = _form(html, f"/admin/projects/{project_id}/delete")
    # The script is the same whatever the title, and the title is its text.
    assert "onsubmit" not in form  # the framework's data-confirm asks
    assert form["data-confirm"] == f"Remove {TITLE}?"
