"""Home values pasted in from a real estate page (for areas where the county has no values online).

Someone opens a street's page on a site like Realtor.com or Zillow, selects all, copies, and pastes
the text into the tool. This finds each address and its dollar value in that text and matches them
to the homes in the table. Nothing is fetched from those sites: the person copies what they see.
"""
import re

from parcels import county_style

ADDRESS = re.compile(r'^\s*(\d+[A-Z]?\s+[A-Za-z0-9 .\'-]+?(?:\s+(?:APT|UNIT|#)\s*[\w-]+)?)\s*(?=(?:est\.?)?\s*\$|$)',
                     re.IGNORECASE)
PRICE = re.compile(r'\$\s?(\d{1,3}(?:,\d{3})+|\d{4,})(?![\d,])(?!\s*/\s*mo)', re.IGNORECASE)   # skip rents like $3,775/mo
UNIT = re.compile(r'\s+(?:APT|UNIT|STE|#)\s*[\w-]*$|\s+#[\w-]+$', re.IGNORECASE)


def normalize(address):
    """'4960 Cliff Drive Apt 1' -> '4960 CLIFF DR APT 1' (the county's way of writing streets)."""
    text = re.sub(r'[.,]', ' ', str(address)).upper()
    text = re.sub(r'\s*\bEST\s*$|(?<=DR)EST\s*$', '', text)   # 'est.' (estimate) stuck to the address
    text = re.sub(r'\s+#\s*', ' # ', text)
    return county_style(' '.join(text.split()))


def without_unit(address):
    return UNIT.sub('', normalize(address)).strip()


def parse(text):
    """Pasted page text -> {normalized address: value}. Uses the first price after each address."""
    found, current = {}, None
    for line in str(text).splitlines():
        line = line.strip()
        if not line:
            continue
        start = ADDRESS.match(line)
        if start and re.search(r'[A-Za-z]{2,}', start.group(1)):
            current = normalize(start.group(1))
        price = PRICE.search(line)
        if price and current and current not in found:
            found[current] = float(price.group(1).replace(',', ''))
    return found


def match(names, pasted):
    """{table name: value} for the homes in the table that appear in the pasted values.

    Exact address first (including apartment number). A home listed without a unit whose address
    has several units in the paste (a condo or apartment building) gets the units' total."""
    exact = pasted
    by_building = {}
    for address, value in pasted.items():
        by_building.setdefault(without_unit(address), []).append(value)
    out = {}
    for name in names:
        key = normalize(name)
        if key in exact:
            out[name] = exact[key]
        elif key == without_unit(key) and key in by_building:
            out[name] = sum(by_building[key])
    return out
