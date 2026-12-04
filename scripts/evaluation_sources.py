"""Render observation citations while retaining the original URLs in the dataset."""
from html import escape
import re


def evidence_source_html(source, availability, label="Evidence"):
    url = escape(source, quote=True)
    if availability.get(source) == "unavailable":
        return f'<span data-evaluation-source-unavailable title="{url}">Original source unavailable</span>'
    return f'<a href="{url}" target="_blank" rel="noopener noreferrer">{escape(label)} ↗</a>'


def refresh_evaluation_source_links(page, availability):
    """Update old model evidence cards that already exist in a static page."""
    for source, status in availability.items():
        if status != "unavailable":
            continue
        url = re.escape(escape(source, quote=True))
        anchor = rf'<a href="{url}" target="_blank" rel="noopener noreferrer">(?:Evidence|Independent source) ↗</a>'
        page = re.sub(anchor, lambda _: evidence_source_html(source, availability), page)
    return page
