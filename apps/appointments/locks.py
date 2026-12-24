'''Redis lock helper for appointment booking.

Locks are acquired with ``SET key token NX EX 10``. Release uses an atomic
Lua compare-and-delete script when the Redis client supports Lua (real
Redis). When Lua is not available (for example fakeredis without lupa),
release falls back to GET, compare and DELETE.

One lazy Redis client is reused per lock URL.
'''

import datetime
import logging
import threading
import uuid

import redis
from django.conf import settings

TTL_SECONDS = 10

logger = logging.getLogger(__name__)

_COMPARE_AND_DELETE_SCRIPT = """
if redis.call('get', KEYS[1]) == ARGV[1] then
    return redis.call('del', KEYS[1])
end
return 0
"""

_clients = {}
_clients_lock = threading.Lock()


def _lock_key(service_id, start_time_utc):
    if getattr(start_time_utc, "tzinfo", None) is None:
        aware = start_time_utc.replace(tzinfo=datetime.timezone.utc)
    else:
        aware = start_time_utc.astimezone(datetime.timezone.utc)
    return "lock:appointment:{}:{}".format(service_id, aware.isoformat())


def _client(redis_client=None):
    if redis_client is not None:
        return redis_client
    url = settings.REDIS_LOCK_URL
    with _clients_lock:
        client = _clients.get(url)
        if client is None:
            client = redis.from_url(url)
            _clients[url] = client
    return client


def acquire_lock(service_id, start_time_utc, redis_client=None):
    '''Acquire the appointment lock.

    Returns ``(client, key, token)`` on success, or ``(None, None, None)``
    when the lock could not be acquired.
    '''
    client = _client(redis_client)
    key = _lock_key(service_id, start_time_utc)
    token = str(uuid.uuid4())
    acquired = client.set(key, token, nx=True, ex=TTL_SECONDS)
    if not acquired:
        return None, None, None
    return client, key, token


def release_lock(client, key, token):
    '''Release the lock only if the stored value still equals ``token``.'''
    if client is None or key is None or token is None:
        return
    try:
        try:
            client.eval(_COMPARE_AND_DELETE_SCRIPT, 1, key, token)
            return
        except Exception as exc:  # noqa: BLE001
            # Lua is unavailable for this client (for example fakeredis
            # without lupa); use the fallback below.
            logger.debug("Lua eval unavailable, falling back: %s", exc)
            pass
        current = client.get(key)
        if isinstance(current, bytes):
            try:
                current = current.decode("utf-8")
            except UnicodeDecodeError:
                pass
        if current == token:
            client.delete(key)
    except Exception:
        # Lock release must never raise and break the caller.
        pass


class AppointmentLock:
    '''Context manager wrapping :func:`acquire_lock`.'''

    def __init__(self, service_id, start_time_utc, redis_client=None):
        self.service_id = service_id
        self.start_time_utc = start_time_utc
        self._injected_client = redis_client
        self.client = None
        self.key = None
        self.token = None
        self.acquired = False

    def __enter__(self):
        self.client = _client(self._injected_client)
        self.key = _lock_key(self.service_id, self.start_time_utc)
        self.token = str(uuid.uuid4())
        acquired = self.client.set(self.key, self.token, nx=True, ex=TTL_SECONDS)
        if acquired:
            self.acquired = True
        else:
            self.acquired = False
            self.token = None
        return self

    def __exit__(self, exc_type, exc, tb):
        if self.acquired:
            release_lock(self.client, self.key, self.token)
        return False


# Convenience alias matching the prompt's usage.
appointment_lock = AppointmentLock
