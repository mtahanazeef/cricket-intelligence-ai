from app.core.config import Settings

from .base import CricketProvider, ProviderError


def get_provider(s: Settings) -> CricketProvider:
    if s.cricket_provider.lower() == "cricapi":
        from .cricapi import CricApiProvider
        return CricApiProvider(s.cricket_api_key, s.cricket_api_base_url)
    raise ProviderError(f"unknown provider '{s.cricket_provider}' (add an adapter in app/providers)")
