"""Login via AWS Cognito - no browser needed.

Unlike Bayernwerk (Salesforce Aura behind a Cloudflare JS challenge - see
bayernwerk-client), the ESTW Installateurportal is an epilot Customer
Portal that authenticates directly against an AWS Cognito user pool with
the standard `USER_SRP_AUTH` flow (confirmed by inspecting the frontend
bundle: `Amplify.configure({authenticationFlowType: "USER_SRP_AUTH", ...})`).
That's a well-documented, plain-HTTPS protocol - `pycognito` implements the
SRP math on top of boto3's `cognito-idp` client, so no real browser is
needed at any point.

Tenant/organisation context (`org_id`, `portal_id`, `contact_entity_id`,
`portal_user_id`) is embedded directly in the **id_token**'s custom claims
(`custom:org_id`, `custom:portal_id`, ...) - confirmed by decoding the
frontend's cached token and comparing it against the `Authorization`
header it actually sends. That's why `client.py` sends the id_token (not
the access_token) as the bearer token, and why no separate tenant
header/param is needed on API calls.
"""

from __future__ import annotations

from vnbportal.operators.estw.exceptions import AuthenticationError
from vnbportal.operators.estw.tokens import TokenSet

REGION = "eu-central-1"
USER_POOL_ID = "eu-central-1_ItCjis7Ik"
CLIENT_ID = "697spcl121ab5boj7l488iq9lu"


def login(email: str, password: str) -> TokenSet:
    """Authenticate against Cognito (USER_SRP_AUTH) and return the resulting tokens."""
    from pycognito import Cognito
    from pycognito.exceptions import SMSMFAChallengeException, SoftwareTokenMFAChallengeException

    user = Cognito(USER_POOL_ID, CLIENT_ID, username=email, user_pool_region=REGION)
    try:
        user.authenticate(password=password)
    except (SMSMFAChallengeException, SoftwareTokenMFAChallengeException) as exc:
        raise AuthenticationError("Login erfordert MFA - wird von diesem Client (noch) nicht unterstuetzt.") from exc
    except Exception as exc:
        raise AuthenticationError(f"Login fehlgeschlagen: {exc}") from exc

    # `TokenSet.access_token` deliberately holds the **id_token** value (not
    # Cognito's own access_token, which we discard) - client.py sends
    # `access_token` as the bearer, and the API needs the id_token for its
    # custom claims. `id_token` is duplicated onto its own field too, purely
    # so callers inspecting a TokenSet don't have to know that quirk.
    return TokenSet.from_access_token(user.id_token, refresh_token=user.refresh_token, id_token=user.id_token)


def refresh(tokens: TokenSet, *, username: str) -> TokenSet:
    """Renew an expired id_token/access_token using the cached refresh_token.

    `username` is required by pycognito's `Cognito.__init__` even for a pure
    refresh (it's part of the SECRET_HASH/context, not sent to renew itself).
    """
    if tokens.refresh_token is None:
        raise AuthenticationError("No refresh_token available - call login() again")

    from pycognito import Cognito

    user = Cognito(
        USER_POOL_ID,
        CLIENT_ID,
        username=username,
        user_pool_region=REGION,
        id_token=tokens.access_token,
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
    )
    try:
        user.renew_access_token()
    except Exception as exc:
        raise AuthenticationError(f"Token-Erneuerung fehlgeschlagen: {exc}") from exc

    return TokenSet.from_access_token(user.id_token, refresh_token=user.refresh_token, id_token=user.id_token)
