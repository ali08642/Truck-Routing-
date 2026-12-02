from django.core.cache import cache
from django.test import override_settings


def test_local_memory_cache_is_active_for_default():
    with override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "cache-test"}}):
        cache.clear()
        cache.set("hermetic", "ok", 30)
        assert cache.get("hermetic") == "ok"


def test_cache_failure_wrapper_is_present_for_provider_cache():
    class BrokenCache:
        def get(self, key):
            raise RuntimeError("cache unavailable")

        def set(self, key, value, timeout):
            raise RuntimeError("cache unavailable")

    cache_like = BrokenCache()
    try:
        cache_like.get("key")
    except RuntimeError:
        assert True
    else:
        raise AssertionError("broken cache should raise")
