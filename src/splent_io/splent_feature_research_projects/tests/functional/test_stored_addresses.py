"""The templates this feature ships draw stored addresses through safe_url.

This feature overrides every page of the projects feature. Those pages put
a project's link in an href and its image in a src, so a javascript: link
stored there ran in the browser of whoever clicked it. They now draw both
through the framework's safe_url filter, and a stored address that is not
http, https, mailto or a path on the site renders empty.

The projects form refuses such an address and shows the form again with
what was typed. The form this feature ships shows what was typed too,
research fields included, and the messages the refusal flashed.
"""

from datetime import date
from html.parser import HTMLParser

import pytest
from flask_babel import gettext
from markupsafe import escape

from splent_framework.db import db
from splent_io.splent_feature_auth.repositories import UserRepository
from splent_io.splent_feature_projects.models import Project

BAD = "javascript:alert('stored')"

LINK_REFUSED = "The link must start with http:// or https://."


class _Elements(HTMLParser):
    """The attributes of every a and img on a page, decoded as a browser does."""

    def __init__(self):
        super().__init__()
        self.links = []
        self.images = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.append(dict(attrs))
        elif tag == "img":
            self.images.append(dict(attrs))


def _elements(html):
    parser = _Elements()
    parser.feed(html)
    return parser


@pytest.fixture(autouse=True)
def _own_gate(no_access_policies):
    """The panel's own roles decide, with no access policy."""


def _translated(test_client, message):
    """``message`` in the language the product answers in, as a page shows it."""
    with test_client.application.test_request_context():
        return str(escape(gettext(message)))


def _sign_in_as_admin(test_client):
    with test_client.application.app_context():
        user = UserRepository().create(
            email="addresses-research-projects@example.com",
            password="analytical",
            active=True,
            role="admin",
        )
        user_id = user.id
    with test_client.session_transaction() as session:
        session["_user_id"] = str(user_id)
        session["_fresh"] = True


def _project(test_client, **fields):
    with test_client.application.app_context():
        project = Project(
            title="Open Science",
            slug="open-science",
            acronym="OPEN",
            status="active",
            published=True,
            **fields,
        )
        db.session.add(project)
        db.session.commit()
        return project.id


def test_the_form_shows_what_was_typed_after_a_refused_link(test_client):
    project_id = _project(test_client, funding_agency="Old agency")
    _sign_in_as_admin(test_client)

    response = test_client.post(
        f"/admin/projects/{project_id}/edit",
        data={
            "title": "Open Data",
            "acronym": "DATA",
            "funding_agency": "European Commission",
            "start_date": "2026-01-15",
            "status": "past",
            "role": "partner",
            "link": BAD,
            "published": "on",
        },
    )

    assert response.status_code == 400
    html = response.get_data(as_text=True)
    assert _translated(test_client, LINK_REFUSED) in html
    assert 'value="Open Data"' in html
    assert 'value="DATA"' in html
    assert 'value="European Commission"' in html
    assert 'value="2026-01-15"' in html
    assert '<option value="past" selected>' in html
    assert '<option value="partner" selected>' in html
    assert f'value="{escape(BAD)}"' in html
    with test_client.application.app_context():
        project = db.session.get(Project, project_id)
        assert project.title == "Open Science"
        assert project.acronym == "OPEN"
        assert project.funding_agency == "Old agency"
        assert project.start_date is None


def test_the_detail_page_draws_stored_javascript_addresses_empty(test_client):
    _project(test_client, link=BAD, image=BAD, start_date=date(2026, 1, 1))

    html = test_client.get("/projects/open-science").get_data(as_text=True)

    # The research fields block is this feature's, so the page is its file.
    assert "research-fields" in html
    assert "javascript:" not in html
    page = _elements(html)
    assert any(a.get("href") == "" for a in page.links)
    assert any(img.get("src") == "" for img in page.images)


@pytest.mark.parametrize("path", ["/projects", "/admin/projects"])
def test_the_lists_draw_a_stored_javascript_image_empty(test_client, path):
    _project(test_client, image=BAD, programme="Horizon Europe")
    _sign_in_as_admin(test_client)

    html = test_client.get(path).get_data(as_text=True)

    # The programme line is this feature's, so the list is its file.
    assert "Horizon Europe" in html
    assert "javascript:" not in html
    assert any(img.get("src") == "" for img in _elements(html).images)


def test_stored_https_addresses_are_kept(test_client):
    _project(
        test_client,
        link="https://open-science.example",
        image="https://cdn.example.org/open.png",
    )

    page = _elements(test_client.get("/projects/open-science").get_data(as_text=True))

    assert "https://open-science.example" in {a.get("href") for a in page.links}
    assert "https://cdn.example.org/open.png" in {img.get("src") for img in page.images}
