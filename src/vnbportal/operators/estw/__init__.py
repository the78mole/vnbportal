"""ESTW (Erlanger Stadtwerke) – Installateurportal auf epilot-Basis.

Übernommen aus `estw-client`: Login per Cognito-SRP (kein Browser), lesende Befehle über die
epilot Customer-Portal-API. Das Absenden von Journeys (E.2, E.3, E.8, Zählermeldung, …) ist
konzipiert (`docs/operators/estw/http-journeys.md`), aber noch nicht implementiert.
"""

from vnbportal.operators.estw.exceptions import ApiError, AuthenticationError, EstwClientError
from vnbportal.operators.estw.operator import EstwOperator

__all__ = ["ApiError", "AuthenticationError", "EstwClientError", "EstwOperator"]
