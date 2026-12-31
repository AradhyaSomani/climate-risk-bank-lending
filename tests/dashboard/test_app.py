"""The dashboard opens on the contract samples (a clean checkout), every page renders
without an exception, and results that are not built are shown as pending, never filled in
from the toy samples."""

import pytest

pytest.importorskip("streamlit")
pytest.importorskip("plotly")

from streamlit.testing.v1 import AppTest  # noqa: E402

from cri import config  # noqa: E402

APP = str(config.REPO_ROOT / "app" / "streamlit_app.py")
PAGES = ["views/overview.py", "views/hazard.py", "views/exposure.py", "views/events.py",
         "views/stress.py", "views/method.py"]


@pytest.fixture(autouse=True)
def sample_mode(monkeypatch):
    monkeypatch.setenv("CRI_DASHBOARD_SOURCE", "sample")
    from cri.dashboard import ui

    ui.tables.clear()
    ui.layer.clear()
    ui.tier_shares.clear()
    ui.provenance.clear()


def text_of(at: AppTest) -> str:
    """Everything the page wrote: markdown, captions and st.html bodies."""
    parts = [m.value for m in at.markdown] + [c.value for c in at.caption]
    parts += [str(getattr(e, "proto", "")) for e in at.get("html")]
    return "\n".join(parts)


def run(page: str) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=60)
    if page != PAGES[0]:
        at.switch_page(page)
    at.run()
    return at


@pytest.mark.parametrize("page", PAGES)
def test_page_renders(page):
    at = run(page)
    assert not at.exception, [e.value for e in at.exception]
    assert "Data version" in text_of(at)  # the footer is on every page


def test_results_pending_not_sampled():
    for page, phrase in [("views/events.py", "Estimates are not published yet"),
                         ("views/stress.py", "Stress results are not published yet")]:
        at = run(page)
        txt = text_of(at)
        assert phrase in txt
        assert "Illustration, not a result" not in txt  # the preview is opt-in


def test_preview_is_labelled():
    at = run("views/stress.py")
    at.toggle(key="st_preview").set_value(True).run()
    assert not at.exception, [e.value for e in at.exception]
    assert "Illustration, not a result" in text_of(at)
