"""Safe text for CSV files opened in Excel.

A cell starting with = + - @ (or a tab / carriage return) is run by Excel as a formula. A name
typed as '=HYPERLINK(...)' could then do harm on the admin's computer. Such text gets a ' in
front, so Excel shows it as plain text."""

_DANGEROUS_START = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value: str | None) -> str:
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(_DANGEROUS_START) else text
