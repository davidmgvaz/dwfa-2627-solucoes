"""Desenvolvimento local · local development."""

from .base import *  # noqa: F403
from .base import env

DEBUG = env("DEBUG", default=True)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])

# Email para a consola em dev · email to the console in dev
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

# Aula 09 — em desenvolvimento os logs leem-se melhor como texto (LOG_JSON=true para ver o JSON)
# Aula 09 — in development logs read better as text (LOG_JSON=true to see the JSON)
if not env.bool("LOG_JSON", default=False):
    LOGGING["handlers"]["console"]["formatter"] = "text"  # noqa: F405

# Aula 09 — django-silk: grava cada pedido e as suas queries; ver em /silk/
# Só em desenvolvimento e só a pedido (SILK=true): gravar tudo tem custo.
# Aula 09 — django-silk: records every request and its queries; browse at /silk/
# Development only and opt-in (SILK=true): recording everything has a cost.
SILK = env.bool("SILK", default=False)
if SILK:
    INSTALLED_APPS.append("silk")  # noqa: F405
    MIDDLEWARE.insert(  # noqa: F405
        MIDDLEWARE.index("django.contrib.auth.middleware.AuthenticationMiddleware") + 1,  # noqa: F405
        "silk.middleware.SilkyMiddleware",
    )
