"""Conservative matching of authority member titles to staff catalog records."""
import re
import unicodedata

def normalized(value):
    if not isinstance(value,str): return ""
    return " ".join(re.findall(r"[\w]+",unicodedata.normalize("NFKC",value).casefold()))

def normalized_author(value):
    if not isinstance(value,str): return ""
    # Koha often puts the surname first, separated by a comma.
    if value.count(",")==1:
        family,given=value.split(",")
        value=given+" "+family
    return normalized(value)

def isbn(value):
    if not isinstance(value,str): return ""
    compact=re.sub(r"[-\s]","",value).upper()
    return compact if re.fullmatch(r"(?:\d{9}[\dX]|\d{13})",compact) else ""

def record_match(member,record):
    wanted_title=normalized(member.get("title"))
    title_match=bool(wanted_title and normalized(record.get("title"))==wanted_title)
    wanted_authors=member.get("authors") or [member.get("author")]
    wanted_authors=[normalized_author(a) for a in wanted_authors if normalized_author(a)]
    authors_match=bool(wanted_authors and normalized_author(record.get("author")) in wanted_authors)
    ids=member.get("isbns") or [member.get("isbn")]
    ids={isbn(x) for x in ids if isbn(x)}
    catalog_isbn=isbn(record.get("isbn"))
    # A verified ISBN is edition-specific. Require title agreement to avoid accepting mismatched records.
    # Exact title+author can also match an alternate edition; conflicting authors remain ambiguous.
    if title_match and authors_match: return True
    return bool(title_match and catalog_isbn and catalog_isbn in ids and
                (not record.get("author") or not wanted_authors or authors_match))

def authority_member(member):
    return {"title":member.get("title"),"author":member.get("author"),"authors":member.get("authors"),
            "isbns":member.get("isbns"),"isbn":member.get("isbn")}

async def match_series_member(client,member,query_params,like,biblio):
    title=member.get("title")
    if not isinstance(title,str) or not title.strip() or len(title)>200: 
        return {"match_status":"invalid_authority_member","catalog_records":[]}
    # Search by literal title substring, then verify title and author (or verified ISBN).
    # Two pages of 20 is deliberately bounded; incomplete searches never claim absence.
    q={"title":like(title)}
    records=[]
    candidates=[]
    incomplete=False
    for p in (1,2):
        page=await client.get("biblios",query_params(q,p,20)|{"_order_by":"biblio_id"})
        records.extend(page[:20])
        if len(page)<20: break
    else: incomplete=True
    for record in records:
        if record_match(member,record):
            candidates.append(biblio(record))
    if incomplete: status="incomplete_catalog_search"
    elif len(candidates)==1: status="matched"
    elif len(candidates)>1: status="multiple_matching_editions"
    elif records: status="ambiguous_unverified"
    else: status="not_found"
    return {"match_status":status,"catalog_records":candidates[:5],
            "matches_truncated":len(candidates)>5 or incomplete}
