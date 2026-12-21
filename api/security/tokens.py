# Creates and verifies the init_token and the bs_token.

import secrets
import time

import jwt

from config import BS_TOKEN_TTL, INIT_TOKEN_TTL, JWT_ALGORITHM, JWT_SECRET

# THEORY:
# A JWT is 3 base64 chunks separated by dots:
# |   header     |       payload (claims)      |  signature
#   (alg: HS256)        (jti, iat, exp)            (JWT_SECRET)
# anyone can read the header and the payload, but only whoever holds JWT_SECRET (the API) can compute the signature
# if someone changes the payload -> the signature stops matching.


# by default PyJWT requires no claim, so a token without exp would never expire
REQUIRED_CLAIMS = ["exp", "iat", "jti", "typ"]

# 16 random bytes -> 2¹²⁸ possibilities -> two tokens sharing a jti is practically impossible
JTI_BYTES = 16

# token types: both are signed with the same secret, so they must not be interchangeable
INIT_TOKEN_TYPE = "init"

BS_TOKEN_TYPE = "bs"
# the bs_token also carries the session and the decision
BS_REQUIRED_CLAIMS = REQUIRED_CLAIMS + ["sid", "decision"]

# --  Exceptions ----------------------------

class InvalidInitToken(Exception):
    """
    The init_token is invalid (bad signature, expired, missing claims or garbage).
        The router only knows this exception, not PyJWT's.
    """

class InvalidBsToken(Exception):
    """
    The bs_token is invalid (bad signature, expired, missing claims, wrong type...).
        The router only knows this exception, not PyJWT's.
    """

# -- INIT TOKEN for the SDK ----------------

def create_init_token() -> str:
    """
    Creates a new signed init_token.

    Returns:
        JWT with the claims jti (single-use nonce), iat and exp = iat + INIT_TOKEN_TTL
    """
    now = int(time.time())
    claims = {
        # secrets instead of random: random is predictable, secrets is cryptographically random
        "jti": secrets.token_urlsafe(JTI_BYTES),
        "iat": now,  # issued at: when it was created
        "exp": now + INIT_TOKEN_TTL,  # expiration: PyJWT only checks expiry if it is called "exp"
        "typ": INIT_TOKEN_TYPE,
    }
    # encode: builds header + payload and computes the signature with the secret
    return jwt.encode(claims, JWT_SECRET, algorithm=JWT_ALGORITHM)

def verify_init_token(token: str) -> dict:
    """
    Checks the signature and claims of an init_token.
        It does NOT check whether the jti has been used already (that is store.py).

    Params:
        token: JWT sent by the SDK
    Returns:
        the verified claims (jti, iat, exp)
    Raises:
        InvalidInitToken: for any problem with the token
    """
    try:
        # We fix the algorithms ourselves: never trust the token's "alg" header,
        # because an attacker may have changed it.

        # decode checks that
            # 1. the format is xxx.yyy.zzz
            # 2. the signature matches when recomputed with JWT_SECRET
            # 3. exp has not passed
            # 4. exp, iat and jti are present
        claims = jwt.decode(
            token,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
            options={"require": REQUIRED_CLAIMS},
        )
    except jwt.InvalidTokenError as error:
        # hide why it is invalid: the caller only needs to know it is not valid
        raise InvalidInitToken() from error

    # good signature but a different token type (e.g. a bs_token)
    if claims["typ"] != INIT_TOKEN_TYPE:
        raise InvalidInitToken()
    return claims


# --  BS_TOKEN for the login website -----------
def create_bs_token(sid: str, decision: str) -> str:
    """
    Creates the signed proof of the decision, which the backend redeems at /v1/verify

    Params:
        sid: SDK session identifier
        decision: allow, verify, block or abstain

    Returns:
        JWT with the claims jti, iat, exp = iat + BS_TOKEN_TTL, typ, sid and decision
    """
    now = int(time.time())
    claims = {
        "jti": secrets.token_urlsafe(JTI_BYTES),
        "iat": now,
        "exp": now + BS_TOKEN_TTL,
        "typ": BS_TOKEN_TYPE,
        "sid": sid,
        "decision": decision,
    }
    return jwt.encode(claims,JWT_SECRET,algorithm=JWT_ALGORITHM)

def verify_bs_token(token: str) -> dict:
    """
    Checks the signature and claims of a bs_token.
        It does NOT check whether the jti has been used already (that is store.py).

    Params:
        token: JWT sent by the client backend
    Returns:
        the verified claims (jti, iat, exp, typ, sid, decision)
    Raises:
        InvalidBsToken: for any problem with the token
    """
    try:
        claims = jwt.decode(
            token,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
            options={"require": BS_REQUIRED_CLAIMS},
        )
    except jwt.InvalidTokenError as error:
        raise InvalidBsToken() from error

    if claims["typ"] != BS_TOKEN_TYPE:
        raise InvalidBsToken()
    return claims


