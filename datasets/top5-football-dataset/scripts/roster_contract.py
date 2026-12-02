"""Interpret the club and contract cell in the EA FC shortlist export."""
import re


def parse_team_contract(value):
    """Return the club and permanent contract years, when the roster gives them."""
    if not isinstance(value, str) or not value.strip():
        return None, None, None
    text = ' '.join(value.strip().split())
    match = re.fullmatch(r'(.+?)\s+(20\d{2})\s*~\s*(20\d{2})', text)
    if match:
        club, start, end = match.groups()
        return club, int(start), int(end)
    if 'on loan' in text.lower() and '\n' in value:
        return value.splitlines()[0].strip(), None, None
    return text, None, None
