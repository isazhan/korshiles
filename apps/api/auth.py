import logging
import re

import jwt
from django.conf import settings

logger = logging.getLogger(__name__)

_keys = jwt.PyJWKClient(
    'https://www.googleapis.com/service_accounts/v1/jwk/securetoken@system.gserviceaccount.com',
    lifespan=3600,
)


class AuthError(Exception):
    pass


def verify_firebase_token(token):
    """Проверяет токен Firebase и возвращает uid пользователя."""
    project = settings.FIREBASE_PROJECT_ID
    try:
        payload = jwt.decode(
            token,
            _keys.get_signing_key_from_jwt(token).key,
            algorithms=['RS256'],
            audience=project,
            issuer=f'https://securetoken.google.com/{project}',
            leeway=60,
            options={'require': ['exp', 'iat', 'aud', 'iss', 'sub']},
        )
    except jwt.PyJWKClientConnectionError as e:
        logger.error('Не удалось получить ключи Firebase: %s', e)
        raise AuthError(str(e))
    except jwt.PyJWTError as e:
        raise AuthError(str(e))
    if not payload['sub']:
        raise AuthError('empty uid')
    return payload['sub']


def get_uid(request, legacy_uid=None):
    """Возвращает (uid, verified).

    Приложение до версии 1.0.17 токен не присылает. Пока включён
    ALLOW_LEGACY_APP, верим uid из запроса, но только если он похож на
    Firebase uid: номера телефонов и пустые значения не принимаем.
    """
    header = request.headers.get('Authorization', '')
    if header.startswith('Bearer '):
        return verify_firebase_token(header[7:]), True
    if (
        settings.ALLOW_LEGACY_APP
        and isinstance(legacy_uid, str)
        and re.fullmatch(r'[A-Za-z0-9]{20,128}', legacy_uid)
        and not legacy_uid.isdigit()
    ):
        return legacy_uid, False
    raise AuthError('no token')
