"""The only REST network gateway. Fixed origins, routes, methods and response limit."""
import asyncio
import json
import logging
import math
import re
import time
from urllib.parse import urlsplit

import httpx

class KohaError(Exception):
    """Safe, user-facing error."""

# Route-specific parameters and embeddings, with no historical or writable routes.
RULES = [
    (r"libraries", {"_page", "_per_page"}, set()),
    (r"biblios", {"q", "_page", "_per_page", "_order_by"}, set()),
    (r"biblios/[1-9][0-9]*/items", {"q", "_page", "_per_page"}, {"checkout", "transfer", "first_hold", "recall", "in_bundle", "effective_bookable"}),
    (r"items", {"q", "_page", "_per_page"}, set()),
    (r"patrons", {"q", "_page", "_per_page"}, set()),
    (r"checkouts", {"q", "_page", "_per_page", "_order_by"}, {"item.biblio", "library"}),
    (r"holds", {"q", "_page", "_per_page"}, {"biblio", "pickup_library"}),
    (r"patrons/[1-9][0-9]*/account", set(), set()),
    (r"checkouts/[1-9][0-9]*/allows_renewal", set(), set()),
]
ERR = {400:"Koha rejected the request. Check server version and filters.", 401:"Koha authentication failed.",
       403:"Your API account lacks permission for this operation.", 404:"The requested Koha record was not found.",
       429:"Koha is busy. Try again later.", 503:"Koha is temporarily unavailable."}

def https_origin(value):
    try:
        u=urlsplit(value)
        if (u.scheme != "https" or not u.hostname or not u.netloc or u.username is not None
            or u.password is not None or u.path not in ("","/") or u.query or u.fragment
            or any(c.isspace() or ord(c)<32 for c in value) or any(c in value for c in "\\?#")
            or u.port==0):
            raise ValueError
        return str(httpx.URL(value)).rstrip("/")
    except (ValueError, httpx.InvalidURL):
        raise KohaError("Configure a valid HTTPS Koha staff origin without a path.") from None

def safe_payload(value, expected):
    if not isinstance(value,expected):
        raise KohaError("Koha returned an unexpected response.")
    if expected is list and not all(isinstance(x,dict) for x in value):
        raise KohaError("Koha returned an unexpected list response.")
    return value

def route(method,path,params,embeds):
    if method=="POST" and path=="oauth/token" and not params and not embeds:
        return
    if method!="GET":
        raise KohaError("Blocked: only read-only Koha requests are allowed.")
    for pattern, allowed, allowed_embeds in RULES:
        if re.fullmatch(pattern,path):
            if set(params)-allowed or set(embeds)-allowed_embeds:
                raise KohaError("Blocked: unsupported Koha request parameters.")
            return
    raise KohaError("Blocked: unsupported Koha endpoint.")

class KohaClient:
    def __init__(self,origin,client_id,secret,transport=None):
        self.origin=https_origin(origin)
        if not client_id or not secret: raise KohaError("Configure OAuth credentials in environment variables.")
        self._client_id,self._secret=client_id,secret
        self._http=httpx.AsyncClient(base_url=self.origin+"/api/v1/",transport=transport,timeout=20,
                                    trust_env=False,follow_redirects=False)
        self._token=None
        self._expires=0
        self._lock=asyncio.Lock()

    async def _request(self,method,path,params=None,embeds=(),token=None):
        params=params or {}
        route(method,path,params,embeds)
        headers={"Accept":"application/json"}
        data=None
        if method=="POST":
            data={"grant_type":"client_credentials","client_id":self._client_id,"client_secret":self._secret}
        else:
            headers["Authorization"]="Bearer "+token
            if embeds: headers["x-koha-embed"]=",".join(embeds)
        try:
            async with self._http.stream(method,path,params=params,headers=headers,data=data) as reply:
                self._http.cookies.clear()
                status=reply.status_code
                if status!=200: return status,None
                body=bytearray()
                async for chunk in reply.aiter_bytes():
                    body.extend(chunk)
                    if len(body)>2_000_000: raise KohaError("Koha response is too large. Reduce your query.")
                try: return status,json.loads(body)
                except (ValueError,UnicodeError): raise KohaError("Koha returned invalid JSON.") from None
        except httpx.HTTPError:
            raise KohaError("Could not reach Koha securely.") from None

    async def _authorize(self, rejected=None):
        async with self._lock:
            if self._token and self._token!=rejected and time.monotonic()<self._expires: return self._token
            self._token=None
            status,body=await self._request("POST","oauth/token")
            if status!=200: raise KohaError("Koha OAuth login failed. Check credentials and OAuth preference.")
            safe_payload(body,dict)
            token=body.get("access_token")
            try:
                seconds=float(body.get("expires_in",3600))
                if (not isinstance(token,str) or not re.fullmatch(r"[A-Za-z0-9._~+/-]+=*",token)
                    or not math.isfinite(seconds) or seconds<=0 or str(body.get("token_type","Bearer")).lower()!="bearer"):
                    raise ValueError
            except (TypeError,ValueError,AssertionError,OverflowError):
                raise KohaError("Koha returned an invalid OAuth response.") from None
            self._token=token
            self._expires=time.monotonic()+seconds-min(60,seconds*.1)
            return token

    async def get(self,path,params=None,embeds=(),expected=list):
        route("GET",path,params or {},embeds)
        token=await self._authorize()
        status,body=await self._request("GET",path,params,embeds,token)
        if status==401:
            token=await self._authorize(token)
            status,body=await self._request("GET",path,params,embeds,token)
        if status!=200: raise KohaError(ERR.get(status,"Koha could not complete the request."))
        return safe_payload(body,expected)

    async def close(self):
        self._token=None
        await self._http.aclose()
